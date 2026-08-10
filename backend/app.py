import sys
import os
import uuid
import threading
import requests
from functools import wraps
from flask import Flask, request, jsonify, render_template, session

# Ajusta path do sistema para resolver imports locais corretos
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import init_db, seed_db, get_db_connection
from geofencing import verificar_geofencing, haversine
from ia_engine import ia_ante
from services.google_maps_service import geocodificar_endereco, obter_caminho_ruas
from routes.admin_routes import admin_bp
from routes.telegram_routes import telegram_bp
from routes.nlp_routes import nlp_bp

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "central_config.json")

def carregar_config():
    import json
    if not os.path.exists(CONFIG_PATH):
        config = {
            "geofencing_ativo": True,
            "telemetria_automatica": False,
            "integracao_externa": True,
            "ia_classificador_ativa": True
        }
        with open(CONFIG_PATH, "w") as f:
            json.dump(config, f, indent=2)
        return config
    try:
        with open(CONFIG_PATH, "r") as f:
            return json.load(f)
    except Exception as e:
        print(f"[CONFIG] Erro ao carregar config: {e}")
        return {
            "geofencing_ativo": True,
            "telemetria_automatica": False,
            "integracao_externa": True,
            "ia_classificador_ativa": True
        }

def salvar_config(config):
    import json
    try:
        with open(CONFIG_PATH, "w") as f:
            json.dump(config, f, indent=2)
        return True
    except Exception as e:
        print(f"[CONFIG] Erro ao salvar config: {e}")
        return False

# Pontos de controle da rota original da van
PONTOS_CONTROLE = [
    {"latitude": -23.399500, "longitude": -46.320200},  # Centro - Início
    {"latitude": -23.401800, "longitude": -46.321800},  # Av. Expedicionários
    {"latitude": -23.404500, "longitude": -46.324200},  # Expedicionários/Dutra
    {"latitude": -23.405000, "longitude": -46.327200},  # Av. João Manoel
    {"latitude": -23.405500, "longitude": -46.328500}   # Casa de Pedro (Chegou!)
]

def gerar_rota_interpolada(pontos, total_passos=36):
    rota_final = []
    num_segmentos = len(pontos) - 1
    passos_por_segmento = total_passos // num_segmentos
    restante = total_passos % num_segmentos
    
    for i in range(num_segmentos):
        start = pontos[i]
        end = pontos[i+1]
        passos = passos_por_segmento + (restante if i == num_segmentos - 1 else 0)
        for step in range(passos):
            t = step / passos
            lat = start["latitude"] + (end["latitude"] - start["latitude"]) * t
            lng = start["longitude"] + (end["longitude"] - start["longitude"]) * t
            rota_final.append({"latitude": round(lat, 6), "longitude": round(lng, 6)})
            
    rota_final.append({"latitude": pontos[-1]["latitude"], "longitude": pontos[-1]["longitude"]})
    return rota_final

MOCK_ENDERECOS_REAIS = [
    {"endereco": "Av. João Manoel, 600 - Centro, Arujá - SP", "lat": -23.405000, "lng": -46.327200},
    {"endereco": "Av. Expedicionários, 1250 - Arujá - SP", "lat": -23.401800, "lng": -46.321800},
    {"endereco": "Rua Major Benjamin Franco, 250 - Centro, Arujá - SP", "lat": -23.398500, "lng": -46.321200},
    {"endereco": "Av. Adhemar de Barros, 350 - Jordanópolis, Arujá - SP", "lat": -23.392000, "lng": -46.315000},
    {"endereco": "Rua Raposo Tavares, 120 - Jordanópolis, Arujá - SP", "lat": -23.391000, "lng": -46.313000},
    {"endereco": "Rua Piauí, 150 - Arujá - SP", "lat": -23.396000, "lng": -46.320000},
    {"endereco": "Rua Maranhão, 210 - Arujá - SP", "lat": -23.395500, "lng": -46.318500},
    {"endereco": "Rua das Flores, 80 - Arujá - SP", "lat": -23.398000, "lng": -46.325000},
    {"endereco": "Rua Arujá, 150 - Arujá - SP", "lat": -23.399000, "lng": -46.327000},
    {"endereco": "Rua Esperança, 55 - Arujá - SP", "lat": -23.395000, "lng": -46.319000},
]

def interpolar_rota_dinamica(nodes, total_passos=30):
    if len(nodes) < 2:
        if nodes:
            res = []
            for _ in range(total_passos):
                res.append({
                    "latitude": nodes[0]["latitude"],
                    "longitude": nodes[0]["longitude"],
                    "label": nodes[0].get("label", "Ponto de Controle")
                })
            return res
        return [{"latitude": -23.3995, "longitude": -46.3202, "label": "Garagem/Início"}] * total_passos
    
    segmentos = []
    distancia_total = 0.0
    for i in range(len(nodes) - 1):
        dist = haversine(nodes[i]["latitude"], nodes[i]["longitude"], nodes[i+1]["latitude"], nodes[i+1]["longitude"])
        segmentos.append(dist)
        distancia_total += dist
        
    if distancia_total == 0:
        res = []
        for _ in range(total_passos):
            res.append({
                "latitude": nodes[0]["latitude"],
                "longitude": nodes[0]["longitude"],
                "label": nodes[0].get("label", "Ponto de Controle")
            })
        return res
        
    passos_por_segmento = []
    passos_acumulados = 0
    for i, dist in enumerate(segmentos):
        proporcao = dist / distancia_total
        passos = int(round(proporcao * (total_passos - 1)))
        passos_por_segmento.append(passos)
        passos_acumulados += passos
        
    diferenca = (total_passos - 1) - passos_acumulados
    if diferenca != 0:
        idx_maior = segmentos.index(max(segmentos))
        passos_por_segmento[idx_maior] += diferenca
        
    rota_final = []
    for i in range(len(nodes) - 1):
        start = nodes[i]
        end = nodes[i+1]
        passos = passos_por_segmento[i]
        
        for step in range(passos):
            t = step / passos if passos > 0 else 0
            lat = start["latitude"] + (end["latitude"] - start["latitude"]) * t
            lng = start["longitude"] + (end["longitude"] - start["longitude"]) * t
            
            label = start.get("label", "Caminho da Rota")
            rota_final.append({
                "latitude": round(lat, 6), 
                "longitude": round(lng, 6),
                "label": label
            })
            
    last_node = nodes[-1]
    rota_final.append({
        "latitude": round(last_node["latitude"], 6), 
        "longitude": round(last_node["longitude"], 6),
        "label": last_node.get("label", "Destino Final")
    })
    return rota_final

def obter_rota_planejada(id_motorista):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT id, nome, lat_casa, lng_casa, escola FROM alunos WHERE id_motorista_atual = ?;",
            (id_motorista,)
        )
        alunos = [dict(row) for row in cursor.fetchall()]
        
        cursor.execute("SELECT nome, lat, lng FROM escolas;")
        escolas = {row["nome"]: {"latitude": row["lat"], "longitude": row["lng"]} for row in cursor.fetchall()}
    except Exception as e:
        print(f"[ROTA PLANNER ERRO] Erro ao ler tabelas para rota: {e}")
        alunos = []
        escolas = {}
    finally:
        conn.close()
        
    start_node = {"latitude": -23.399500, "longitude": -46.320200, "label": "Garagem/Início"}
    
    if not alunos:
        # Se não há alunos, retorna pontos originais interpolados
        return interpolar_rota_dinamica(PONTOS_CONTROLE, 30)
        
    nodes_casas = []
    for a in alunos:
        nodes_casas.append({
            "latitude": a["lat_casa"],
            "longitude": a["lng_casa"],
            "label": f"Casa de {a['nome']}"
        })
        
    casas_ordenadas = []
    current_pos = start_node
    while nodes_casas:
        maior_prox = None
        dist_min = float('inf')
        for idx, node in enumerate(nodes_casas):
            dist = haversine(current_pos["latitude"], current_pos["longitude"], node["latitude"], node["longitude"])
            if dist < dist_min:
                dist_min = dist
                maior_prox = idx
        closest = nodes_casas.pop(maior_prox)
        casas_ordenadas.append(closest)
        current_pos = closest
        
    escolas_nomes = set(a["escola"] for a in alunos)
    nodes_escolas = []
    for esc_name in escolas_nomes:
        if esc_name in escolas:
            nodes_escolas.append({
                "latitude": escolas[esc_name]["latitude"],
                "longitude": escolas[esc_name]["longitude"],
                "label": esc_name
            })
        else:
            nodes_escolas.append({
                "latitude": -23.462700,
                "longitude": -46.533900,
                "label": esc_name
            })
            
    escolas_ordenadas = []
    while nodes_escolas:
        maior_prox = None
        dist_min = float('inf')
        for idx, node in enumerate(nodes_escolas):
            dist = haversine(current_pos["latitude"], current_pos["longitude"], node["latitude"], node["longitude"])
            if dist < dist_min:
                dist_min = dist
                maior_prox = idx
        closest = nodes_escolas.pop(maior_prox)
        escolas_ordenadas.append(closest)
        current_pos = closest
        
    rota_nos = [start_node] + casas_ordenadas + escolas_ordenadas
    
    # Reconstrói a rota seguindo as ruas reais entre cada nó consecutivo
    pontos_ruas = []
    for i in range(len(rota_nos) - 1):
        pt_start = rota_nos[i]
        pt_end = rota_nos[i+1]
        
        # Busca o trajeto real das ruas
        caminho_segmento = obter_caminho_ruas(pt_start["latitude"], pt_start["longitude"], pt_end["latitude"], pt_end["longitude"])
        
        # Adiciona os pontos ao trajeto completo das ruas
        for idx, pt in enumerate(caminho_segmento):
            if idx == len(caminho_segmento) - 1:
                label_ponto = pt_end.get("label", "")
            elif idx == 0 and len(pontos_ruas) == 0:
                label_ponto = pt_start.get("label", "")
            else:
                label_ponto = f"Caminho entre {pt_start.get('label','') or 'Ponto'} e {pt_end.get('label','') or 'Ponto'}"
                
            ponto_com_label = {
                "latitude": pt["latitude"],
                "longitude": pt["longitude"],
                "label": label_ponto
            }
            
            # Evita duplicar o ponto de junção se ele já foi inserido
            if not pontos_ruas or (pontos_ruas[-1]["latitude"] != pt["latitude"] or pontos_ruas[-1]["longitude"] != pt["longitude"]):
                pontos_ruas.append(ponto_com_label)

    # Interpola a rota viária completa de ruas em exatamente 30 passos
    return interpolar_rota_dinamica(pontos_ruas, 30)

ROTA_VAN_INTERPOLADA = gerar_rota_interpolada(PONTOS_CONTROLE, 36)
SIMULADOR_INDICE = 0
SIMULADOR_LOCK = threading.Lock()

def atualizar_posicao_simulada(latitude, longitude, id_motorista):
    config = carregar_config()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT rastreamento_bloqueado FROM motoristas WHERE id = ?;", (id_motorista,))
        motorista = cursor.fetchone()
        if motorista and motorista['rastreamento_bloqueado'] == 1:
            print(f"[SIMULADOR AUTO] Bloqueado: Motorista ID {id_motorista} está com telemetria desabilitada.")
            return False
            
        cursor.execute(
            """
            INSERT INTO posicao_van (id, id_motorista, latitude, longitude, timestamp) 
            VALUES (1, ?, ?, ?, datetime('now', 'localtime'))
            ON CONFLICT(id) DO UPDATE SET 
                id_motorista=excluded.id_motorista,
                latitude=excluded.latitude,
                longitude=excluded.longitude,
                timestamp=excluded.timestamp;
            """,
            (id_motorista, latitude, longitude)
        )
        cursor.execute(
            "INSERT INTO historico_posicoes (id_motorista, latitude, longitude, timestamp) VALUES (?, ?, ?, datetime('now', 'localtime'));",
            (id_motorista, latitude, longitude)
        )
        conn.commit()
        print(f"[SIMULADOR AUTO] Van atualizada para ({latitude}, {longitude})")
        
        if config.get("geofencing_ativo", True):
            t = threading.Thread(target=verificar_geofencing, args=(id_motorista, latitude, longitude))
            t.start()
        return True
    except Exception as e:
        print(f"[SIMULADOR AUTO ERRO] Erro ao atualizar posicao: {e}")
        return False
    finally:
        conn.close()

def thread_simulador_background():
    global SIMULADOR_INDICE
    import time
    while True:
        try:
            config = carregar_config()
            if config.get("telemetria_automatica", False):
                rota = obter_rota_planejada(1)
                with SIMULADOR_LOCK:
                    ponto = rota[SIMULADOR_INDICE % len(rota)]
                    SIMULADOR_INDICE += 1
                atualizar_posicao_simulada(ponto["latitude"], ponto["longitude"], 1)
        except Exception as e:
            print(f"[SIMULADOR THREAD ERRO] {e}")
        time.sleep(3)


app = Flask(__name__, 
            template_folder='../frontend/templates', 
            static_folder='../frontend/static')

app.secret_key = "ante_system_secret_session_key_guarulhos_2026"

# Registrar os Blueprints
app.register_blueprint(admin_bp, url_prefix='/admin')
app.register_blueprint(telegram_bp)
app.register_blueprint(nlp_bp)

# URL do Webhook do n8n para notificações de vínculos
N8N_VINCULO_WEBHOOK_URL = "http://localhost:5678/webhook/solicitar_vinculo"

# ==================== ROTAS DE RENDERIZAÇÃO FRONTEND ====================

@app.route('/cadastro')
def cadastro_portal():
    """Renderiza a página de cadastro de novos alunos."""
    return render_template('cadastro.html')

@app.route('/mapa')
def mapa():
    """Renderiza a página de rastreamento no mapa em tempo real para os responsáveis."""
    return render_template('mapa_responsavel.html')

@app.route('/admin')
def admin_painel():
    """Renderiza o painel do super administrador."""
    return render_template('admin.html')

# ==================== ROTAS DE TELEMETRIA E RASTREAMENTO ====================

@app.route('/api/localizacao', methods=['POST'])
def localizacao():
    """Recebe a localização da van em tempo real e inicia o geofencing."""
    dados = request.json or {}
    latitude = dados.get('latitude')
    longitude = dados.get('longitude')
    id_motorista = dados.get('id_motorista')
    
    if latitude is None or longitude is None or id_motorista is None:
        return jsonify({"erro": "Campos latitude, longitude e id_motorista sao obrigatorios."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Verifica se o rastreamento está bloqueado (modo sleep por horário de trabalho)
    cursor.execute("SELECT rastreamento_bloqueado FROM motoristas WHERE id = ?;", (id_motorista,))
    motorista = cursor.fetchone()
    if motorista and motorista['rastreamento_bloqueado'] == 1:
        conn.close()
        print(f"[IOT] Bloqueado: Motorista ID {id_motorista} tentou enviar dados fora do horario. Respondendo HTTP 423 (Locked).")
        return jsonify({"erro": "Rastreamento desativado para este horario (Fora de Operacao)."}), 423
        
    # 2. Atualiza a tabela posicao_van (ID Fixo=1 conforme especificação)
    cursor.execute(
        """
        INSERT INTO posicao_van (id, id_motorista, latitude, longitude, timestamp) 
        VALUES (1, ?, ?, ?, datetime('now', 'localtime'))
        ON CONFLICT(id) DO UPDATE SET 
            id_motorista=excluded.id_motorista,
            latitude=excluded.latitude,
            longitude=excluded.longitude,
            timestamp=excluded.timestamp;
        """,
        (id_motorista, latitude, longitude)
    )
    
    # 3. Faz INSERT na tabela historico_posicoes
    cursor.execute(
        "INSERT INTO historico_posicoes (id_motorista, latitude, longitude, timestamp) VALUES (?, ?, ?, datetime('now', 'localtime'));",
        (id_motorista, latitude, longitude)
    )
    
    conn.commit()
    conn.close()
    
    # 4. Chama verificar_geofencing de forma assíncrona em uma thread separada se ativado
    config = carregar_config()
    if config.get("geofencing_ativo", True):
        t = threading.Thread(target=verificar_geofencing, args=(id_motorista, latitude, longitude))
        t.start()
        print(f"[IOT] Posicao atualizada e geofencing disparado para Motorista ID {id_motorista}: ({latitude}, {longitude})")
    else:
        print(f"[IOT] Posicao atualizada para Motorista ID {id_motorista}: ({latitude}, {longitude}) [GEOFENCING DESATIVADO]")
    
    return jsonify({"status": "sucesso"}), 200

@app.route('/api/posicao_van', methods=['GET'])
def obter_posicao_van():
    """Retorna as coordenadas atuais da van do motorista solicitado."""
    id_motorista = request.args.get('id_motorista', type=int)
    if not id_motorista:
        return jsonify({"erro": "id_motorista e obrigatorio."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM posicao_van WHERE id_motorista = ?;", (id_motorista,))
    posicao = cursor.fetchone()
    conn.close()
    
    if not posicao:
        return jsonify({"mensagem": "Van nao localizada ou inativa no momento."}), 404
        
    return jsonify({
        "latitude": posicao['latitude'],
        "longitude": posicao['longitude'],
        "timestamp": posicao['timestamp']
    }), 200

@app.route('/api/historico', methods=['GET'])
def obter_historico():
    """Retorna a lista completa de posições do histórico para renderização de trajeto."""
    id_motorista = request.args.get('id_motorista', type=int)
    if not id_motorista:
        return jsonify({"erro": "id_motorista e obrigatorio."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT latitude, longitude, timestamp FROM historico_posicoes WHERE id_motorista = ? ORDER BY id ASC;", (id_motorista,))
    historico = [dict(h) for h in cursor.fetchall()]
    conn.close()
    
    return jsonify(historico), 200

@app.route('/api/alunos', methods=['GET'])
def obter_alunos():
    """Retorna a lista de alunos daquela van com a distância em tempo real calculada pelo Haversine."""
    id_motorista = request.args.get('id_motorista', type=int)
    if not id_motorista:
        return jsonify({"erro": "id_motorista e obrigatorio."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Busca a posição da van deste motorista
    cursor.execute("SELECT latitude, longitude FROM posicao_van WHERE id_motorista = ?;", (id_motorista,))
    van = cursor.fetchone()
    
    # Busca alunos vinculados ao motorista
    cursor.execute(
        "SELECT id, nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, escola FROM alunos WHERE id_motorista_atual = ?;",
        (id_motorista,)
    )
    alunos = cursor.fetchall()
    conn.close()
    
    resultado = []
    for a in alunos:
        aluno_dict = dict(a)
        if van:
            # Calcula distância em tempo real
            dist = haversine(van['latitude'], van['longitude'], a['lat_casa'], a['lng_casa'])
            aluno_dict['distancia_km'] = round(dist, 3)
        else:
            aluno_dict['distancia_km'] = None
        resultado.append(aluno_dict)
        
    return jsonify(resultado), 200

@app.route('/api/resetar', methods=['POST'])
def resetar():
    """Recebe o id_motorista, limpa o histórico de posições dele e altera todos os seus alunos de volta para status_aviso = 0."""
    dados = request.json or {}
    id_motorista = dados.get('id_motorista')
    
    if not id_motorista:
        return jsonify({"erro": "id_motorista e obrigatorio."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Deleta histórico de posições
        cursor.execute("DELETE FROM historico_posicoes WHERE id_motorista = ?;", (id_motorista,))
        # Zera status_aviso dos alunos vinculados a esse motorista
        cursor.execute("UPDATE alunos SET status_aviso = 0 WHERE id_motorista_atual = ?;", (id_motorista,))
        # Zera posicao da van
        cursor.execute("DELETE FROM posicao_van WHERE id_motorista = ?;", (id_motorista,))
        conn.commit()
        print(f"[RESET] Historico e avisos limpos para Motorista ID {id_motorista}.")
        return jsonify({"status": "resetado"}), 200
    except Exception as e:
        return jsonify({"erro": f"Erro ao resetar dados: {e}"}), 500
    finally:
        conn.close()

# ==================== ROTAS DE CONFIGURAÇÃO / ADMIN IoT ====================

@app.route('/api/motoristas/bloquear', methods=['POST'])
def bloquear_motorista():
    """Endpoint chamado pelo n8n (regente de energia/horário) para bloquear/liberar telemetria."""
    dados = request.json or {}
    id_motorista = dados.get('id_motorista')
    bloqueado = dados.get('bloqueado')  # Esperado Boolean
    
    if id_motorista is None or bloqueado is None:
        return jsonify({"erro": "id_motorista e bloqueado sao obrigatorios."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE motoristas SET rastreamento_bloqueado = ? WHERE id = ?;",
        (1 if bloqueado else 0, id_motorista)
    )
    conn.commit()
    conn.close()
    
    status_str = "BLOQUEADO" if bloqueado else "LIBERADO"
    print(f"[ENERGY MANAGEMENT] Rastreamento do Motorista ID {id_motorista} foi {status_str}.")
    return jsonify({"status": "sucesso", "mensagem": f"Motorista {status_str.lower()} com sucesso."}), 200

# ==================== ROTAS DE GESTÃO DE VÍNCULOS ====================

@app.route('/api/vinculos/solicitar', methods=['POST'])
def solicitar_vinculo():
    """Cria uma solicitação de vínculo pendente e notifica o n8n."""
    dados = request.json or {}
    id_aluno = dados.get('id_aluno')
    id_motorista = dados.get('id_motorista')
    
    if not id_aluno or not id_motorista:
        return jsonify({"erro": "id_aluno e id_motorista sao obrigatorios."}), 400
        
    token = uuid.uuid4().hex
    
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO vinculos_transporte (id_aluno, id_motorista, status_vinculo, token_validacao)
            VALUES (?, ?, 'solicitado', ?);
            """,
            (id_aluno, id_motorista, token)
        )
        conn.commit()
        
        # Notifica o n8n via webhook para envio do email de autorização
        payload = {
            "id_aluno": id_aluno,
            "id_motorista": id_motorista,
            "token_validacao": token
        }
        
        config = carregar_config()
        if config.get("integracao_externa", True):
            try:
                requests.post(N8N_VINCULO_WEBHOOK_URL, json=payload, timeout=5)
                print(f"[Webhook n8n] Solicitacao de vinculo enviada ao n8n.")
            except Exception as e:
                print(f"[Webhook n8n Erro] Falha ao enviar solicitacao ao n8n: {e}")
        else:
            print(f"[Webhook n8n MOCK] Integracao externa desativada. Payload: {payload}")
            
        return jsonify({"status": "solicitado", "token": token}), 200
        
    except Exception as e:
        print(f"[ERROR VINCULO] Erro ao criar solicitacao: {e}")
        return jsonify({"erro": f"Erro ao criar solicitacao: {e}"}), 400
    finally:
        conn.close()

@app.route('/api/vinculos/confirmar', methods=['POST', 'GET'])
def confirmar_vinculo():
    """Valida o token e confirma o vínculo, associando o aluno ao motorista."""
    # Aceita tanto JSON quanto query parameter para facilitar testes automatizados e cliques
    token = None
    if request.method == 'POST':
        dados = request.json or {}
        token = dados.get('token')
    else:
        token = request.args.get('token')
    
    if not token:
        return jsonify({"erro": "Token e obrigatorio."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Busca se a solicitação existe e está pendente
    cursor.execute(
        "SELECT id, id_aluno, id_motorista FROM vinculos_transporte WHERE token_validacao = ? AND status_vinculo = 'solicitado';",
        (token,)
    )
    solicitacao = cursor.fetchone()
    
    if not solicitacao:
        conn.close()
        return jsonify({"erro": "Token invalido ou solicitacao ja processada."}), 404
        
    id_aluno = solicitacao['id_aluno']
    id_motorista = solicitacao['id_motorista']
    id_solicitacao = solicitacao['id']
    
    try:
        # 2. Atualiza a solicitação para confirmado
        cursor.execute(
            "UPDATE vinculos_transporte SET status_vinculo = 'confirmado' WHERE id = ?;",
            (id_solicitacao,)
        )
        
        # 3. Atualiza o motorista atual do aluno
        cursor.execute(
            "UPDATE alunos SET id_motorista_atual = ? WHERE id = ?;",
            (id_motorista, id_aluno)
        )
        
        conn.commit()
        print(f"[VINCULO] Aluno ID {id_aluno} agora esta vinculado ao Motorista ID {id_motorista}.")
        return jsonify({"status": "confirmado", "mensagem": "Vinculo realizado com sucesso."}), 200
        
    except Exception as e:
        print(f"[ERROR CONFIRMAR] Erro ao confirmar: {e}")
        return jsonify({"erro": f"Erro ao confirmar vinculo: {e}"}), 500
    finally:
        conn.close()

# ==================== CONTROLE DE ACESSO E ROTAS DO RESPONSÁVEL ====================

def responsavel_required(f):
    """Decorator para exigir autenticação de Responsável nas rotas."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('admin_logged_in'):
            return jsonify({"erro": "Acesso proibido. Administradores nao podem acessar recursos de responsavel."}), 403
            
        if not session.get('responsavel_logged_in'):
            return jsonify({"erro": "Nao autenticado. Faca login."}), 401
        if session.get('perfil') != 'RESPONSAVEL':
            return jsonify({"erro": "Acesso proibido. Perfil incorreto."}), 403
        return f(*args, **kwargs)
    return decorated_function

@app.route('/responsavel')
def responsavel_painel():
    """Redireciona/Renderiza o painel do pai/responsável (mantido para compatibilidade)."""
    return render_template('mapa_responsavel.html')

@app.route('/api/responsavel/login', methods=['POST'])
def responsavel_login():
    """Autentica o responsável através de seu e-mail cadastrado."""
    dados = request.json or {}
    email = dados.get('email')
    
    if not email:
        return jsonify({"erro": "O e-mail e obrigatorio."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM responsaveis WHERE email = ?;", (email.strip(),))
    resp = cursor.fetchone()
    conn.close()
    
    if resp:
        session.clear()  # Limpa qualquer sessão de administrador anterior para evitar conflito de RBAC
        session['responsavel_logged_in'] = True
        session['responsavel_id'] = resp['id']
        session['perfil'] = 'RESPONSAVEL'
        session['usuario'] = resp['nome']
        return jsonify({"status": "sucesso", "mensagem": "Autenticado com sucesso."}), 200
        
    return jsonify({"erro": "Responsavel nao cadastrado com este e-mail."}), 401

@app.route('/api/responsavel/logout', methods=['GET', 'POST'])
def responsavel_logout():
    """Realiza o logout do responsável."""
    session.pop('responsavel_logged_in', None)
    session.pop('responsavel_id', None)
    session.pop('perfil', None)
    session.pop('usuario', None)
    return jsonify({"status": "sucesso", "mensagem": "Logout efetuado com sucesso."}), 200

@app.route('/api/responsavel/perfil', methods=['GET'])
@responsavel_required
def responsavel_perfil():
    """Retorna os dados do perfil do responsável logado e seus filhos."""
    id_resp = session['responsavel_id']
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Busca dados do responsável
    cursor.execute("SELECT * FROM responsaveis WHERE id = ?;", (id_resp,))
    resp = cursor.fetchone()
    
    # Busca alunos vinculados
    cursor.execute(
        """
        SELECT a.id, a.nome, a.lat_casa, a.lng_casa, a.raio_aviso_km, a.status_aviso, a.escola 
        FROM alunos a
        JOIN responsavel_aluno ra ON a.id = ra.id_aluno
        WHERE ra.id_responsavel = ?;
        """,
        (id_resp,)
    )
    filhos = [dict(f) for f in cursor.fetchall()]
    conn.close()
    
    return jsonify({
        "id": resp['id'],
        "nome": resp['nome'],
        "email": resp['email'],
        "filhos": filhos
    }), 200

@app.route('/api/responsavel/dados', methods=['GET'])
@responsavel_required
def responsavel_dados():
    """Retorna o ID, Nome, E-mail do responsável logado e os canais de contato ativos."""
    id_resp = session['responsavel_id']
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Busca dados cadastrais
    cursor.execute("SELECT * FROM responsaveis WHERE id = ?;", (id_resp,))
    resp = cursor.fetchone()
    
    # Busca canais de contato
    cursor.execute("SELECT tipo_canal, identificador FROM canais_contato WHERE id_responsavel = ?;", (id_resp,))
    canais = cursor.fetchall()
    conn.close()
    
    telegram_id = ""
    whatsapp_num = ""
    for c in canais:
        if c['tipo_canal'] == 'telegram':
            telegram_id = c['identificador']
        elif c['tipo_canal'] == 'whatsapp':
            whatsapp_num = c['identificador']
            
    return jsonify({
        "id": resp['id'],
        "nome": resp['nome'],
        "email": resp['email'],
        "telegram": telegram_id,
        "whatsapp": whatsapp_num
    }), 200

@app.route('/api/responsavel/atualizar', methods=['PUT'])
@responsavel_required
def responsavel_atualizar():
    """Permite ao pai alterar o seu próprio nome, e-mail e canais de contato."""
    id_resp = session['responsavel_id']
    dados = request.json or {}
    nome = dados.get('nome')
    email = dados.get('email')
    telegram = dados.get('telegram')
    whatsapp = dados.get('whatsapp')
    
    if not nome or not email:
        return jsonify({"erro": "Nome e e-mail sao obrigatorios."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # 1. Atualiza dados do responsável
        cursor.execute(
            "UPDATE responsaveis SET nome = ?, email = ? WHERE id = ?;",
            (nome, email, id_resp)
        )
        
        # 2. Atualiza ou insere o contato Telegram
        if telegram is not None:
            cursor.execute("SELECT id FROM canais_contato WHERE id_responsavel = ? AND tipo_canal = 'telegram';", (id_resp,))
            existe_tel = cursor.fetchone()
            if existe_tel:
                cursor.execute(
                    "UPDATE canais_contato SET identificador = ? WHERE id_responsavel = ? AND tipo_canal = 'telegram';",
                    (telegram, id_resp)
                )
            else:
                cursor.execute(
                    "INSERT INTO canais_contato (id_responsavel, tipo_canal, identificador) VALUES (?, 'telegram', ?);",
                    (id_resp, telegram)
                )
                
        # 3. Atualiza ou insere o contato WhatsApp
        if whatsapp is not None:
            cursor.execute("SELECT id FROM canais_contato WHERE id_responsavel = ? AND tipo_canal = 'whatsapp';", (id_resp,))
            existe_wpp = cursor.fetchone()
            if existe_wpp:
                cursor.execute(
                    "UPDATE canais_contato SET identificador = ? WHERE id_responsavel = ? AND tipo_canal = 'whatsapp';",
                    (whatsapp, id_resp)
                )
            else:
                cursor.execute(
                    "INSERT INTO canais_contato (id_responsavel, tipo_canal, identificador) VALUES (?, 'whatsapp', ?);",
                    (id_resp, whatsapp)
                )
                
        conn.commit()
        print(f"[RELACOES] Responsavel ID {id_resp} atualizou seus dados cadastrais e canais de contato.")
        return jsonify({"status": "sucesso", "mensagem": "Dados salvos com sucesso."}), 200
        
    except Exception as e:
        return jsonify({"erro": f"Erro ao atualizar dados: {e}"}), 400
    finally:
        conn.close()

@app.route('/api/responsavel/alunos_vinculos', methods=['GET'])
@responsavel_required
def responsavel_alunos_vinculos():
    """Faz um JOIN para retornar ao pai o status exato do vínculo de cada filho e dados do motorista."""
    id_resp = session['responsavel_id']
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute(
        """
        SELECT 
            a.id as aluno_id, 
            a.nome as aluno_nome, 
            a.lat_casa, 
            a.lng_casa, 
            a.raio_aviso_km, 
            a.status_aviso,
            a.id_motorista_atual,
            m.nome as motorista_nome,
            m.telefone as motorista_telefone,
            vt.status_vinculo,
            vt.token_validacao,
            vt.id_motorista as vinculo_id_motorista,
            mv.nome as vinculo_motorista_nome
        FROM responsavel_aluno ra
        JOIN alunos a ON ra.id_aluno = a.id
        LEFT JOIN motoristas m ON a.id_motorista_atual = m.id
        LEFT JOIN vinculos_transporte vt ON a.id = vt.id_aluno AND vt.status_vinculo != 'rejeitado'
        LEFT JOIN motoristas mv ON vt.id_motorista = mv.id
        WHERE ra.id_responsavel = ?;
        """,
        (id_resp,)
    )
    linhas = cursor.fetchall()
    conn.close()
    
    resultado = []
    for l in linhas:
        status = "nenhum"
        motorista_nome = "Não associado"
        motorista_id = None
        
        if l['status_vinculo'] == 'confirmado':
            status = "confirmado"
            motorista_nome = l['motorista_nome']
            motorista_id = l['id_motorista_atual']
        elif l['status_vinculo'] == 'solicitado':
            status = "solicitado"
            motorista_nome = l['vinculo_motorista_nome']
            motorista_id = l['vinculo_id_motorista']
            
        resultado.append({
            "aluno_id": l['aluno_id'],
            "aluno_nome": l['aluno_nome'],
            "lat_casa": l['lat_casa'],
            "lng_casa": l['lng_casa'],
            "raio_aviso_km": l['raio_aviso_km'],
            "status_aviso": l['status_aviso'],
            "status_vinculo": status,
            "motorista_nome": motorista_nome,
            "motorista_id": motorista_id,
            "token_validacao": l['token_validacao']
        })
        
    return jsonify(resultado), 200

@app.route('/api/motoristas/disponiveis', methods=['GET'])
@responsavel_required
def listar_motoristas_disponiveis():
    """Retorna a lista de motoristas ativos disponíveis para solicitação de vínculo."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, nome, telefone FROM motoristas WHERE status_cadastro = 'ativo';")
    motoristas = [dict(m) for m in cursor.fetchall()]
    conn.close()
    return jsonify(motoristas), 200

# ==================== GEOCODIFICAÇÃO (Endereço → Coordenadas) ====================

@app.route('/api/geocode', methods=['POST'])
def geocode_endereco():
    """Converte um endereço de texto em coordenadas lat/lng usando Google Geocoding API.
    Prioriza resultados na região de Arujá/Guarulhos/SP.
    """
    dados = request.json or {}
    endereco = dados.get('endereco', '').strip()
    
    if not endereco:
        return jsonify({"erro": "Campo 'endereco' e obrigatorio."}), 400
    
    resultado = geocodificar_endereco(endereco)
    
    if resultado["status"] == "success":
        return jsonify(resultado), 200
    else:
        return jsonify({"erro": resultado.get("erro", "Endereco nao encontrado.")}), 404

@app.route('/api/escolas/search', methods=['GET'])
def buscar_escolas():
    """Busca escolas por nome (fuzzy, sem acentos) ou ordena por proximidade.
    Parâmetros:
      - q: termo de busca (opcional).
      - origin_lat, origin_lng: coordenadas de origem (obrigatório quando q está vazio).
    Retorna até 8 resultados JSON com id, nome, endereco, lat, lng.
    """
    import unicodedata

    def normalizar(texto):
        """Remove acentos e converte para minúsculas."""
        nfkd = unicodedata.normalize('NFKD', texto)
        return ''.join(c for c in nfkd if not unicodedata.combining(c)).lower()

    q = request.args.get('q', '').strip()
    origin_lat = request.args.get('origin_lat', type=float)
    origin_lng = request.args.get('origin_lng', type=float)

    conn = get_db_connection()
    cursor = conn.cursor()

    if q:
        # Busca todas as escolas e filtra via Python (para normalização de acentos)
        cursor.execute("SELECT id, nome, endereco, lat, lng FROM escolas")
        todas = [dict(row) for row in cursor.fetchall()]
        q_norm = normalizar(q)
        palavras = q_norm.split()

        resultados = []
        for escola in todas:
            nome_norm = normalizar(escola['nome'])
            endereco_norm = normalizar(escola['endereco'])
            texto_completo = nome_norm + ' ' + endereco_norm
            # Cada palavra digitada deve estar contida no nome ou endereço
            if all(p in texto_completo for p in palavras):
                resultados.append(escola)
        resultados = resultados[:8]
    else:
        if origin_lat is None or origin_lng is None:
            conn.close()
            return jsonify({"erro": "origin_lat e origin_lng são requeridos quando a busca está vazia."}), 400
        cursor.execute("SELECT id, nome, endereco, lat, lng FROM escolas")
        rows = cursor.fetchall()
        resultados = []
        for row in rows:
            distancia = haversine(origin_lat, origin_lng, row["lat"], row["lng"])
            resultados.append({**dict(row), "distancia": distancia})
        resultados.sort(key=lambda x: x["distancia"])
        resultados = resultados[:8]
        for r in resultados:
            r.pop('distancia', None)
    conn.close()
    return jsonify(resultados), 200

# ── Chave do Google Maps (usada para Places API) ──
GOOGLE_MAPS_API_KEY = os.environ.get('GOOGLE_MAPS_API_KEY', 'AIzaSyBAFjVTSLBo9cabcTFLE23NzRgDnzqWgTs')

def categorizar_escola(types):
    """Categoriza uma escola com base nos 'types' retornados pela Google Places API."""
    types_set = set(types) if types else set()
    if 'university' in types_set:
        return '🎓 Universidade'
    if 'secondary_school' in types_set:
        return '🏫 Ensino Médio'
    if 'primary_school' in types_set:
        return '📚 Ensino Fundamental'
    if 'school' in types_set:
        return '🏫 Escola'
    if 'preschool' in types_set or 'child_care' in types_set:
        return '🧒 Educação Infantil'
    return '📖 Instituição de Ensino'

@app.route('/api/escolas/buscar-web', methods=['GET'])
def buscar_escolas_web():
    """Busca escolas na web via Google Places Text Search API.
    Parâmetros:
      - q: termo de busca (obrigatório, mínimo 3 caracteres).
      - lat, lng: coordenadas de origem para priorizar resultados próximos.
    Retorna até 8 resultados com nome, endereço, coordenadas e categoria.
    """
    q = request.args.get('q', '').strip()
    lat = request.args.get('lat', type=float)
    lng = request.args.get('lng', type=float)

    if not q or len(q) < 3:
        return jsonify([]), 200

    # Monta a query para o Google Places
    search_query = f'{q} escola'

    params = {
        'query': search_query,
        'key': GOOGLE_MAPS_API_KEY,
        'language': 'pt-BR',
        'type': 'school',
    }
    if lat is not None and lng is not None:
        params['location'] = f'{lat},{lng}'
        params['radius'] = 30000  # 30km

    try:
        resp = requests.get(
            'https://maps.googleapis.com/maps/api/place/textsearch/json',
            params=params,
            timeout=5
        )
        data = resp.json()

        if data.get('status') not in ('OK', 'ZERO_RESULTS'):
            print(f"[PLACES API] Erro: {data.get('status')} - {data.get('error_message', '')}")
            return jsonify([]), 200

        resultados = []
        for place in data.get('results', [])[:8]:
            categoria = categorizar_escola(place.get('types', []))
            resultados.append({
                'nome': place.get('name', ''),
                'endereco': place.get('formatted_address', ''),
                'lat': place['geometry']['location']['lat'],
                'lng': place['geometry']['location']['lng'],
                'categoria': categoria,
                'place_id': place.get('place_id', ''),
                'fonte': 'google'
            })

        return jsonify(resultados), 200

    except Exception as e:
        print(f"[PLACES API] Erro de conexão: {e}")
        return jsonify([]), 200

@app.route('/api/escolas/salvar-web', methods=['POST'])
def salvar_escola_web():
    """Salva uma escola encontrada na web no banco de dados local.
    Aceita: nome, endereco, lat, lng, categoria.
    Retorna o id da escola inserida (ou existente se já houver com mesmo nome).
    """
    dados = request.json or {}
    nome = dados.get('nome', '').strip()
    endereco = dados.get('endereco', '').strip()
    lat = dados.get('lat')
    lng = dados.get('lng')

    if not nome or lat is None or lng is None:
        return jsonify({"erro": "nome, lat e lng são obrigatórios."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    # Verifica se já existe uma escola com nome muito parecido
    cursor.execute("SELECT id FROM escolas WHERE nome = ?", (nome,))
    existente = cursor.fetchone()
    if existente:
        conn.close()
        return jsonify({"id": existente["id"], "mensagem": "Escola já cadastrada."}), 200

    cursor.execute(
        "INSERT INTO escolas (nome, endereco, lat, lng) VALUES (?, ?, ?, ?)",
        (nome, endereco or 'Endereço não informado', lat, lng)
    )
    conn.commit()
    novo_id = cursor.lastrowid
    conn.close()

    return jsonify({"id": novo_id, "mensagem": "Escola salva com sucesso."}), 201

# ==================== ENDPOINT DE CADASTRO NOVO ALUNO ====================

@app.route('/api/alunos/cadastrar', methods=['POST'])
def cadastrar_aluno():
    """Cadastra um novo aluno no banco de dados e realiza o vínculo automático com o responsável.
    Aceita lat_casa/lng_casa diretamente OU um campo 'endereco' que será geocodificado.
    """
    dados = request.json or {}
    nome = dados.get('nome')
    lat_casa = dados.get('lat_casa')
    lng_casa = dados.get('lng_casa')
    escola = dados.get('escola')
    endereco = dados.get('endereco', '')
    id_responsavel = dados.get('id_responsavel')
    
    if not id_responsavel and session.get('responsavel_logged_in'):
        id_responsavel = session.get('responsavel_id')
    
    # Se não veio lat/lng mas veio endereço, geocodifica via Google Geocoding API
    if (lat_casa is None or lng_casa is None) and endereco:
        resultado_geo = geocodificar_endereco(endereco)
        if resultado_geo["status"] == "success" and resultado_geo["resultados"]:
            melhor = resultado_geo["melhor"]
            lat_casa = melhor["lat"]
            lng_casa = melhor["lng"]
        else:
            return jsonify({"erro": "Endereco nao encontrado. Informe um endereco valido."}), 400
        
    if not nome or lat_casa is None or lng_casa is None or not id_responsavel:
        return jsonify({"erro": "Campos nome, endereco (ou lat/lng) e id_responsavel sao obrigatorios."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # 1. Insere o aluno
        cursor.execute(
            """
            INSERT INTO alunos (nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, id_motorista_atual, escola)
            VALUES (?, ?, ?, 1.0, 0, NULL, ?);
            """,
            (nome, float(lat_casa), float(lng_casa), escola or 'Colégio Guarulhos')
        )
        id_aluno = cursor.lastrowid
        
        # 2. Vincula com o responsável na tabela de junção
        cursor.execute(
            """
            INSERT INTO responsavel_aluno (id_responsavel, id_aluno)
            VALUES (?, ?);
            """,
            (id_responsavel, id_aluno)
        )
        conn.commit()
        return jsonify({
            "status": "sucesso", 
            "id_aluno": id_aluno, 
            "lat": lat_casa,
            "lng": lng_casa,
            "mensagem": "Aluno cadastrado e vinculado com sucesso."
        }), 201
    except Exception as e:
        return jsonify({"erro": f"Erro ao cadastrar aluno: {e}"}), 500
    finally:
        conn.close()


# ==================== ROTAS DE CONTROLE CENTRAL ====================

@app.route('/teste-central')
def pagina_teste_central():
    """Renderiza a página de controle e teste central."""
    return render_template('teste_central.html')

@app.route('/api/central/status', methods=['GET'])
def central_status():
    """Retorna o status atual dos toggles, estatísticas e status das ferramentas/conexões."""
    config = carregar_config()
    conn = get_db_connection()
    cursor = conn.cursor()
    
    stats = {}
    try:
        cursor.execute("SELECT COUNT(*) FROM motoristas;")
        stats["total_motoristas"] = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM alunos;")
        stats["total_alunos"] = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM responsaveis;")
        stats["total_responsaveis"] = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM vinculos_transporte;")
        stats["total_vinculos"] = cursor.fetchone()[0]
        
        # Posição da van
        cursor.execute("SELECT * FROM posicao_van WHERE id = 1;")
        van = cursor.fetchone()
        if van:
            stats["van"] = {
                "id_motorista": van["id_motorista"],
                "latitude": van["latitude"],
                "longitude": van["longitude"],
                "timestamp": van["timestamp"]
            }
        else:
            stats["van"] = None
    except Exception as e:
        stats["erro"] = str(e)
    finally:
        conn.close()
        
    global SIMULADOR_INDICE
    stats["simulador_indice"] = SIMULADOR_INDICE
    stats["total_passos_rota"] = len(ROTA_VAN_INTERPOLADA)
    
    # ── Conexões e Ferramentas Status ──
    # 1. Database status
    try:
        db_conn = get_db_connection()
        db_conn.execute("SELECT 1;")
        db_conn.close()
        db_status = "Saudável"
    except Exception as e:
        db_status = f"Erro: {e}"

    # 2. n8n status
    n8n_status = "Offline"
    n8n_url = os.environ.get('N8N_URL') or 'http://localhost:5678'
    try:
        r_n8n = requests.get(f"{n8n_url}/", timeout=0.8)
        if r_n8n.status_code == 200:
            n8n_status = "Online"
    except Exception:
        pass

    # 3. ngrok status & URL
    ngrok_status = "Inativo"
    ngrok_url = os.environ.get('NGROK_URL') or ''
    try:
        r_ng = requests.get("http://127.0.0.1:4040/api/tunnels", timeout=0.8)
        if r_ng.status_code == 200:
            tunnels = r_ng.json().get("tunnels", [])
            if tunnels:
                ngrok_status = "Ativo"
                ngrok_url = tunnels[0].get("public_url")
    except Exception:
        pass

    # 4. localtunnel status & URL
    localtunnel_status = "Inativo"
    localtunnel_url = ""
    try:
        import glob
        import re
        padrao = r"C:\Users\henrique\.gemini\antigravity-ide\brain\*\.system_generated\tasks\*.log"
        arquivos = sorted(glob.glob(padrao), key=os.path.getmtime, reverse=True)
        for p in arquivos:
            try:
                with open(p, "r", encoding="utf-8") as f:
                    content = f.read()
                    m = re.search(r"(https://[a-zA-Z0-9\-\.]+\.(?:loca\.lt|tunnelmole\.net))", content)
                    if m:
                        localtunnel_url = m.group(1)
                        localtunnel_status = "Ativo"
                        break
            except Exception:
                pass
    except Exception:
        pass

    # 5. Telegram Webhook status & URL
    telegram_status = "Inativo"
    telegram_url = ""
    telegram_pending = 0
    token = os.environ.get('TELEGRAM_TOKEN')
    if token:
        try:
            r_tg = requests.get(f"https://api.telegram.org/bot{token}/getWebhookInfo", timeout=1.5)
            if r_tg.status_code == 200:
                tg_res = r_tg.json().get("result", {})
                tg_url = tg_res.get("url", "")
                if tg_url:
                    telegram_status = "Configurado"
                    telegram_url = tg_url
                    telegram_pending = tg_res.get("pending_update_count", 0)
        except Exception:
            pass

    stats["ferramentas"] = {
        "db": db_status,
        "n8n": n8n_status,
        "ngrok": ngrok_status,
        "ngrok_url": ngrok_url,
        "localtunnel": localtunnel_status,
        "localtunnel_url": localtunnel_url,
        "telegram": telegram_status,
        "telegram_url": telegram_url,
        "telegram_pending": telegram_pending
    }
    
    return jsonify({
        "config": config,
        "stats": stats
    }), 200

@app.route('/api/central/toggle', methods=['POST'])
def central_toggle():
    """Ativa ou desativa um componente de backend em tempo real."""
    dados = request.json or {}
    component = dados.get('component')
    value = dados.get('value')
    
    if component is None or value is None:
        return jsonify({"erro": "Parâmetros 'component' e 'value' são obrigatórios."}), 400
        
    config = carregar_config()
    if component not in config:
        return jsonify({"erro": f"Componente '{component}' inválido."}), 400
        
    config[component] = bool(value)
    salvar_config(config)
    
    print(f"[CENTRAL] Componente {component} alterado para {value}")
    return jsonify({"status": "sucesso", "config": config}), 200

@app.route('/api/central/db-reset', methods=['POST'])
def central_db_reset():
    """Reinicializa e popula o banco de dados com dados limpos de seed."""
    global SIMULADOR_INDICE
    try:
        init_db(force=True)
        seed_db()
        with SIMULADOR_LOCK:
            SIMULADOR_INDICE = 0
        print("[CENTRAL] Banco de dados reinicializado e re-seeded com sucesso.")
        return jsonify({"status": "sucesso", "mensagem": "Banco de dados reinicializado e re-seeded."}), 200
    except Exception as e:
        print(f"[CENTRAL ERRO] Falha ao reinicializar o banco: {e}")
        return jsonify({"erro": f"Erro ao reiniciar banco: {e}"}), 500

@app.route('/api/central/simular-passo', methods=['POST'])
def central_simular_passo():
    """Executa manualmente um passo da simulação de rota da van."""
    global SIMULADOR_INDICE
    rota = obter_rota_planejada(1)
    with SIMULADOR_LOCK:
        ponto = rota[SIMULADOR_INDICE % len(rota)]
        SIMULADOR_INDICE += 1
        
    sucesso = atualizar_posicao_simulada(ponto["latitude"], ponto["longitude"], 1)
    if sucesso:
        return jsonify({
            "status": "sucesso",
            "ponto": ponto,
            "indice": SIMULADOR_INDICE,
            "total_passos": len(rota)
        }), 200
    else:
        return jsonify({"erro": "Falha ao enviar telemetria do simulador manual."}), 500


@app.route('/api/central/retrain-nlp', methods=['POST'])
def central_retrain_nlp():
    try:
        import time
        # Pequena pausa dramática para mostrar "Inicializando" na UI
        time.sleep(1)
        ia_ante.treinar_modelo()
        print("[CENTRAL] Modelo IA NLP treinado com sucesso.")
        return jsonify({"status": "sucesso", "mensagem": "Modelo NLP treinado com sucesso."}), 200
    except Exception as e:
        print(f"[CENTRAL ERRO] Erro ao treinar NLP: {e}")
        return jsonify({"erro": str(e)}), 500


@app.route('/api/central/dados-formulario', methods=['GET'])
def central_dados_formulario():
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id, nome, email FROM responsaveis ORDER BY nome ASC;")
        responsaveis = [dict(r) for r in cursor.fetchall()]
        
        cursor.execute("SELECT id, nome, placa_van FROM motoristas WHERE status_cadastro = 'ativo' ORDER BY nome ASC;")
        motoristas = [dict(m) for m in cursor.fetchall()]
        
        return jsonify({
            "status": "sucesso",
            "responsaveis": responsaveis,
            "motoristas": motoristas
        }), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500
    finally:
        conn.close()


@app.route('/api/central/criar-responsavel', methods=['POST'])
def central_criar_responsavel():
    dados = request.json or {}
    nome = dados.get('nome', '').strip()
    email = dados.get('email', '').strip()
    telegram = dados.get('telegram', '').strip()
    whatsapp = dados.get('whatsapp', '').strip()
    
    if not nome or not email:
        return jsonify({"erro": "Nome e e-mail são obrigatórios."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO responsaveis (nome, email) VALUES (?, ?);", (nome, email))
        id_resp = cursor.lastrowid
        
        if telegram:
            cursor.execute("INSERT INTO canais_contato (id_responsavel, tipo_canal, identificador) VALUES (?, 'telegram', ?);", (id_resp, telegram))
        if whatsapp:
            cursor.execute("INSERT INTO canais_contato (id_responsavel, tipo_canal, identificador) VALUES (?, 'whatsapp', ?);", (id_resp, whatsapp))
            
        conn.commit()
        print(f"[CENTRAL] Criou Responsável: {nome} (ID: {id_resp})")
        return jsonify({"status": "sucesso", "id": id_resp, "mensagem": f"Responsável '{nome}' criado com sucesso!"}), 201
    except Exception as e:
        return jsonify({"erro": f"Erro ao criar responsável: {e}"}), 400
    finally:
        conn.close()


@app.route('/api/central/criar-motorista', methods=['POST'])
def central_criar_motorista():
    dados = request.json or {}
    nome = dados.get('nome', '').strip()
    email = dados.get('email', '').strip()
    telefone = dados.get('telefone', '').strip()
    placa_van = dados.get('placa_van', '').strip()
    
    if not nome or not email or not telefone:
        return jsonify({"erro": "Nome, e-mail e telefone são obrigatórios."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO motoristas (nome, email, telefone, status_cadastro, placa_van) VALUES (?, ?, ?, 'ativo', ?);",
            (nome, email, telefone, placa_van or None)
        )
        conn.commit()
        id_mot = cursor.lastrowid
        print(f"[CENTRAL] Criou Motorista: {nome} (ID: {id_mot})")
        return jsonify({"status": "sucesso", "id": id_mot, "mensagem": f"Motorista '{nome}' criado com sucesso!"}), 201
    except Exception as e:
        return jsonify({"erro": f"Erro ao criar motorista: {e}"}), 400
    finally:
        conn.close()


@app.route('/api/central/criar-aluno', methods=['POST'])
def central_criar_aluno():
    dados = request.json or {}
    nome = dados.get('nome', '').strip()
    endereco = dados.get('endereco', '').strip()
    lat = dados.get('lat')
    lng = dados.get('lng')
    escola = dados.get('escola', '').strip()
    id_responsavel = dados.get('id_responsavel')
    id_motorista = dados.get('id_motorista')
    
    # Geocodifica se necessário
    if (lat is None or lng is None) and endereco:
        resultado_geo = geocodificar_endereco(endereco)
        if resultado_geo["status"] == "success" and resultado_geo["resultados"]:
            melhor = resultado_geo["melhor"]
            lat = melhor["lat"]
            lng = melhor["lng"]
        else:
            return jsonify({"erro": "Endereço residencial não pôde ser geocodificado. Insira um válido."}), 400
            
    if not nome or lat is None or lng is None or not id_responsavel:
        return jsonify({"erro": "Nome, endereço (ou coordenadas) e responsável são obrigatórios."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Insere aluno
        cursor.execute(
            """
            INSERT INTO alunos (nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, id_motorista_atual, escola)
            VALUES (?, ?, ?, 1.0, 0, ?, ?);
            """,
            (nome, float(lat), float(lng), id_motorista or None, escola or 'Colégio Guarulhos')
        )
        id_aluno = cursor.lastrowid
        
        # Junção
        cursor.execute("INSERT INTO responsavel_aluno (id_responsavel, id_aluno) VALUES (?, ?);", (id_responsavel, id_aluno))
        
        # Cria e confirma vínculo se motorista selecionado
        if id_motorista:
            token = uuid.uuid4().hex
            cursor.execute(
                """
                INSERT INTO vinculos_transporte (id_aluno, id_motorista, status_vinculo, token_validacao)
                VALUES (?, ?, 'confirmado', ?);
                """,
                (id_aluno, id_motorista, token)
            )
            
        conn.commit()
        print(f"[CENTRAL] Criou Aluno: {nome} (ID: {id_aluno})")
        return jsonify({"status": "sucesso", "id": id_aluno, "mensagem": f"Aluno '{nome}' criado e associado!"}), 201
    except Exception as e:
        return jsonify({"erro": f"Erro ao criar aluno: {e}"}), 400
    finally:
        conn.close()


@app.route('/api/central/gerar-mock-completo', methods=['POST'])
def central_gerar_mock_completo():
    import random
    suffix = str(random.randint(100, 999))
    
    nome_mot = f"Motorista Mock {suffix}"
    email_mot = f"motorista.mock{suffix}@teste.com"
    tel_mot = f"11988880{suffix}"
    placa = f"MCK-{suffix}"
    
    nome_resp = f"Responsável Mock {suffix}"
    email_resp = f"resp.mock{suffix}@teste.com"
    tel_id = f"6465{suffix}"
    wpp_num = f"11999990{suffix}"
    
    nome_aluno = f"Aluno Mock {suffix}"
    
    # Seleciona endereço real do Arujá
    endereco_real = random.choice(MOCK_ENDERECOS_REAIS)
    lat_casa = endereco_real["lat"]
    lng_casa = endereco_real["lng"]
    
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Seleciona escola real cadastrada no banco
        cursor.execute("SELECT nome FROM escolas;")
        escolas_db = [row["nome"] for row in cursor.fetchall()]
        escola = random.choice(escolas_db) if escolas_db else "Colégio Guarulhos"
        
        # 1. Cria motorista
        cursor.execute(
            "INSERT INTO motoristas (nome, email, telefone, status_cadastro, placa_van) VALUES (?, ?, ?, 'ativo', ?);",
            (nome_mot, email_mot, tel_mot, placa)
        )
        id_mot = cursor.lastrowid
        
        # 2. Cria responsável
        cursor.execute("INSERT INTO responsaveis (nome, email) VALUES (?, ?);", (nome_resp, email_resp))
        id_resp = cursor.lastrowid
        
        # Canais
        cursor.execute("INSERT INTO canais_contato (id_responsavel, tipo_canal, identificador) VALUES (?, 'telegram', ?);", (id_resp, tel_id))
        cursor.execute("INSERT INTO canais_contato (id_responsavel, tipo_canal, identificador) VALUES (?, 'whatsapp', ?);", (id_resp, wpp_num))
        
        # 3. Cria aluno vinculado ao motorista recém-criado
        cursor.execute(
            """
            INSERT INTO alunos (nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, id_motorista_atual, escola)
            VALUES (?, ?, ?, 1.0, 0, ?, ?);
            """,
            (nome_aluno, lat_casa, lng_casa, id_mot, escola)
        )
        id_aluno = cursor.lastrowid
        
        # Junção
        cursor.execute("INSERT INTO responsavel_aluno (id_responsavel, id_aluno) VALUES (?, ?);", (id_resp, id_aluno))
        
        # 4. Confirma vínculo de transporte
        token = uuid.uuid4().hex
        cursor.execute(
            """
            INSERT INTO vinculos_transporte (id_aluno, id_motorista, status_vinculo, token_validacao)
            VALUES (?, ?, 'confirmado', ?);
            """,
            (id_aluno, id_mot, token)
        )
        
        conn.commit()
        print(f"[CENTRAL] Gerou Mock Completo Real (Mot: {id_mot}, Resp: {id_resp}, Aluno: {id_aluno}, Endereço: {endereco_real['endereco']}, Escola: {escola})")
        return jsonify({
            "status": "sucesso",
            "motorista": {"id": id_mot, "nome": nome_mot, "placa": placa},
            "responsavel": {"id": id_resp, "nome": nome_resp, "email": email_resp},
            "aluno": {"id": id_aluno, "nome": nome_aluno, "escola": escola, "lat": lat_casa, "lng": lng_casa, "endereco": endereco_real["endereco"]},
            "mensagem": "Fluxo de teste gerado com sucesso (Motorista + Responsável + Aluno + Vínculo Ativo)!"
        }), 201
    except Exception as e:
        return jsonify({"erro": f"Erro ao gerar mock completo: {e}"}), 500
    finally:
        conn.close()


if __name__ == '__main__':
    init_db()
    seed_db()
    ia_ante.treinar_modelo()
    
    # Inicializa thread do simulador em background se for o processo principal
    if os.environ.get('WERKZEUG_RUN_MAIN') == 'true' or not app.debug:
        t_sim = threading.Thread(target=thread_simulador_background, daemon=True)
        t_sim.start()
        print("[CENTRAL] Thread do simulador automático iniciada.")
        
    print("ANTE Backend rodando em http://localhost:5000")
    app.run(host='0.0.0.0', port=5000, debug=True)
