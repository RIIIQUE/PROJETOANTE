# 📋 PROJETO ANTE — Documentação Extensiva Completa

## Automação de Notificação de Transporte Escolar

**Versão:** 1.0.0  
**Data:** Junho de 2026  
**Autor:** Henrique de Sousa Silva  
**Stack:** Python (Flask) + SQLite + Scikit-Learn + n8n + Telegram Bot + Leaflet.js + Google Maps API + OSRM

---

# 📂 ESTRUTURA COMPLETA DO PROJETO

```plaintext
projeto-ante/
│
├── backend/                        # Core da aplicação Python / Flask
│   ├── app.py                      # Inicializador central do servidor e rotas
│   ├── database.py                 # Modelagem do banco SQLite e população (Seed)
│   ├── ia_engine.py                # Motor de IA local (TF-IDF + Regressão Logística)
│   ├── geofencing.py               # Lógica de cercas virtuais + EWMA + envio Telegram
│   ├── dados_treino.json           # Dataset de treino da IA (frases por intenção)
│   ├── database.db                 # Banco SQLite gerado automaticamente
│   ├── routes/                     # Segregação de endpoints por contexto
│   │   ├── admin_routes.py         # CRUD de Motoristas/Responsáveis/Vínculos
│   │   ├── telegram_routes.py      # Webhook reverso do Telegram + respostas IA
│   │   └── nlp_routes.py           # Endpoint de classificação NLP
│   └── services/                   # Camada de serviços e integrações externas
│       └── osrm_service.py         # Cálculo de rota viária real (OSRM)
│
├── frontend/                       # Camada de apresentação (HTML/CSS/JS)
│   ├── static/                     # Assets estáticos
│   │   ├── css/                    # Folhas de estilo
│   │   └── js/                     # Scripts client-side
│   └── templates/                  # Templates Jinja2 renderizados pelo Flask
│       ├── admin.html              # Dashboard administrativo completo
│       ├── mapa_responsavel.html   # Painel de rastreamento do responsável
│       └── cadastro.html           # Formulário de cadastro de alunos
│
├── automation_n8n/                 # Workflows do orquestrador n8n
│   ├── chatbot_workflow.json       # Chatbot cognitivo do Telegram
│   ├── cron_workflow.json          # Escalas automáticas e gestão IoT
│   └── geofencing_workflow.json    # Alertas de proximidade
│
├── scripts_auxiliares/             # Utilitários de infraestrutura
│   ├── set_webhook.py              # Pareamento do Telegram webhook
│   ├── test_endpoints.py           # Suíte de testes de integração
│   ├── list_workflows.py           # Listador de workflows do n8n
│   └── update_chatbot_workflow.py  # Atualizador do workflow do chatbot
│
├── simulador_iot.py                # Simulador de dispositivo IoT da van
├── .env                            # Variáveis de ambiente (tokens e chaves)
├── requirements.txt                # Dependências Python
├── package.json                    # Dependências Node.js (n8n)
└── README.md                       # Documentação do projeto
```

---

# 🔧 BLOCO 1 — VARIÁVEIS DE AMBIENTE (.env)

```env
# Configurações do Sistema ANTE (Automação de Notificação de Transporte Escolar)
TELEGRAM_TOKEN=8215592047:AAGK_RM4PlWtjfyFHLzIh5ilIpas4PXRkkc
NGROK_URL=https://casino-slinky-swore.ngrok-free.dev
N8N_URL=http://localhost:5678
DATABASE_NAME=database.db
FLASK_ENV=development
SECRET_KEY=ante_system_secret_session_key_guarulhos_2026
GOOGLE_MAPS_API_KEY=AIzaSyBAFjVTSLBo9cabcTFLE23NzRgDnzqWgTs
```

---

# 📦 BLOCO 2 — DEPENDÊNCIAS

## requirements.txt (Python)

```txt
Flask>=3.0.0
requests>=2.31.0
scikit-learn>=1.3.0
Werkzeug>=3.0.0
python-dotenv>=1.0.0
```

## package.json (Node.js — para o n8n)

```json
{
  "name": "projeto-ante",
  "version": "1.0.0",
  "description": "",
  "main": "index.js",
  "scripts": {
    "test": "echo \"Error: no test specified\" && exit 1"
  },
  "keywords": [],
  "author": "",
  "license": "ISC",
  "type": "commonjs",
  "dependencies": {
    "n8n": "^2.21.7"
  }
}
```

---

# 🏗️ BLOCO 3 — BACKEND: app.py (Servidor Central Flask)

Este é o arquivo principal que inicializa o servidor Flask, registra os Blueprints e define as rotas de telemetria, geofencing, vínculos, autenticação de responsáveis e geocodificação.

```python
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
from routes.admin_routes import admin_bp
from routes.telegram_routes import telegram_bp
from routes.nlp_routes import nlp_bp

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
    
    # 4. Chama verificar_geofencing de forma assíncrona em uma thread separada
    t = threading.Thread(target=verificar_geofencing, args=(id_motorista, latitude, longitude))
    t.start()
    
    print(f"[IOT] Posicao atualizada para Motorista ID {id_motorista}: ({latitude}, {longitude})")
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
        
        try:
            requests.post(N8N_VINCULO_WEBHOOK_URL, json=payload, timeout=5)
            print(f"[Webhook n8n] Solicitacao de vinculo enviada ao n8n.")
        except Exception as e:
            print(f"[Webhook n8n Erro] Falha ao enviar solicitacao ao n8n: {e}")
            
        return jsonify({"status": "solicitado", "token": token}), 200
        
    except Exception as e:
        print(f"[ERROR VINCULO] Erro ao criar solicitacao: {e}")
        return jsonify({"erro": f"Erro ao criar solicitacao: {e}"}), 400
    finally:
        conn.close()

@app.route('/api/vinculos/confirmar', methods=['POST', 'GET'])
def confirmar_vinculo():
    """Valida o token e confirma o vínculo, associando o aluno ao motorista."""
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
        cursor.execute(
            "UPDATE vinculos_transporte SET status_vinculo = 'confirmado' WHERE id = ?;",
            (id_solicitacao,)
        )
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
    
    cursor.execute("SELECT * FROM responsaveis WHERE id = ?;", (id_resp,))
    resp = cursor.fetchone()
    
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
    
    cursor.execute("SELECT * FROM responsaveis WHERE id = ?;", (id_resp,))
    resp = cursor.fetchone()
    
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
        cursor.execute(
            "UPDATE responsaveis SET nome = ?, email = ? WHERE id = ?;",
            (nome, email, id_resp)
        )
        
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
    """Converte um endereço de texto em coordenadas lat/lng usando Nominatim (OpenStreetMap).
    Prioriza resultados na região de Arujá/Guarulhos/SP.
    """
    dados = request.json or {}
    endereco = dados.get('endereco', '').strip()
    
    if not endereco:
        return jsonify({"erro": "Campo 'endereco' e obrigatorio."}), 400
    
    busca = f"{endereco}, Arujá, São Paulo, Brasil"
    
    try:
        r = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={
                "q": busca,
                "format": "json",
                "limit": 5,
                "addressdetails": 1,
                "countrycodes": "br"
            },
            headers={"User-Agent": "ANTE-TransporteEscolar/1.0"},
            timeout=10
        )
        
        resultados = r.json()
        
        if not resultados:
            r = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params={
                    "q": f"{endereco}, São Paulo, Brasil",
                    "format": "json",
                    "limit": 5,
                    "addressdetails": 1,
                    "countrycodes": "br"
                },
                headers={"User-Agent": "ANTE-TransporteEscolar/1.0"},
                timeout=10
            )
            resultados = r.json()
        
        if not resultados:
            return jsonify({"erro": "Endereco nao encontrado. Tente ser mais especifico (ex: Rua das Flores, 123, Aruja)."}), 404
        
        opcoes = []
        for res in resultados:
            opcoes.append({
                "lat": float(res["lat"]),
                "lng": float(res["lon"]),
                "endereco_completo": res.get("display_name", endereco),
                "tipo": res.get("type", "unknown")
            })
        
        return jsonify({
            "status": "success",
            "resultados": opcoes,
            "melhor": opcoes[0]
        }), 200
        
    except Exception as e:
        print(f"[GEOCODE Erro] {e}")
        return jsonify({"erro": f"Erro ao geocodificar: {e}"}), 500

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
    
    if (lat_casa is None or lng_casa is None) and endereco:
        try:
            busca = f"{endereco}, Arujá, São Paulo, Brasil"
            r = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": busca, "format": "json", "limit": 1, "countrycodes": "br"},
                headers={"User-Agent": "ANTE-TransporteEscolar/1.0"},
                timeout=10
            )
            resultados = r.json()
            if resultados:
                lat_casa = float(resultados[0]["lat"])
                lng_casa = float(resultados[0]["lon"])
            else:
                return jsonify({"erro": "Endereco nao encontrado. Informe um endereco valido."}), 400
        except Exception as e:
            return jsonify({"erro": f"Erro ao geocodificar endereco: {e}"}), 500
        
    if not nome or lat_casa is None or lng_casa is None or not id_responsavel:
        return jsonify({"erro": "Campos nome, endereco (ou lat/lng) e id_responsavel sao obrigatorios."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO alunos (nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, id_motorista_atual, escola)
            VALUES (?, ?, ?, 1.0, 0, NULL, ?);
            """,
            (nome, float(lat_casa), float(lng_casa), escola or 'Colégio Guarulhos')
        )
        id_aluno = cursor.lastrowid
        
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


if __name__ == '__main__':
    init_db()
    seed_db()
    ia_ante.treinar_modelo()
    print("ANTE Backend rodando em http://localhost:5000")
    app.run(host='0.0.0.0', port=5000, debug=True)
```

---

# 🗄️ BLOCO 4 — BACKEND: database.py (Modelagem do Banco de Dados)

Este arquivo define todas as tabelas do banco SQLite e popula com dados de teste (seed).

```python
import sqlite3
import os
from werkzeug.security import generate_password_hash

DATABASE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database.db")

def get_db_connection():
    """Retorna uma conexão ativa com o banco SQLite com suporte a Foreign Keys."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def init_db(force=False):
    """Cria as tabelas do ecossistema ANTE. Se force=True, recria o banco do zero."""
    if force and os.path.exists(DATABASE_PATH):
        try:
            os.remove(DATABASE_PATH)
            print("Database file database.db deleted for a clean setup.")
        except Exception as e:
            print(f"Could not delete database file: {e}")

    conn = get_db_connection()
    cursor = conn.cursor()

    # Tabela de Administradores
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS administradores (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario TEXT NOT NULL UNIQUE,
        senha_hash TEXT NOT NULL
    );
    """)

    # Tabela de Motoristas
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS motoristas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        telefone TEXT NOT NULL,
        status_cadastro TEXT DEFAULT 'ativo',
        rastreamento_bloqueado INTEGER DEFAULT 0,
        placa_van TEXT NULL
    );
    """)

    # Tabela de Alunos
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS alunos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        lat_casa REAL NOT NULL,
        lng_casa REAL NOT NULL,
        raio_aviso_km REAL NOT NULL DEFAULT 1.0,
        status_aviso INTEGER NOT NULL DEFAULT 0,
        id_motorista_atual INTEGER NULL,
        escola TEXT NOT NULL DEFAULT 'Colégio Guarulhos',
        FOREIGN KEY (id_motorista_atual) REFERENCES motoristas(id) ON DELETE SET NULL
    );
    """)

    # Tabela de Responsáveis (Pais)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS responsaveis (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE
    );
    """)

    # Tabela de Canais de Contato
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS canais_contato (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_responsavel INTEGER NOT NULL,
        tipo_canal TEXT NOT NULL CHECK(tipo_canal IN ('telegram', 'whatsapp')),
        identificador TEXT NOT NULL,
        FOREIGN KEY (id_responsavel) REFERENCES responsaveis(id) ON DELETE CASCADE
    );
    """)

    # Tabela de Junção (M:N) Responsável <-> Aluno
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS responsavel_aluno (
        id_responsavel INTEGER NOT NULL,
        id_aluno INTEGER NOT NULL,
        PRIMARY KEY (id_responsavel, id_aluno),
        FOREIGN KEY (id_responsavel) REFERENCES responsaveis(id) ON DELETE CASCADE,
        FOREIGN KEY (id_aluno) REFERENCES alunos(id) ON DELETE CASCADE
    );
    """)

    # Tabela de Vínculos de Transporte
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS vinculos_transporte (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_aluno INTEGER NOT NULL,
        id_motorista INTEGER NOT NULL,
        status_vinculo TEXT NOT NULL DEFAULT 'solicitado' CHECK(status_vinculo IN ('solicitado', 'confirmado', 'rejeitado')),
        data_solicitacao TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        token_validacao TEXT NOT NULL UNIQUE,
        FOREIGN KEY (id_aluno) REFERENCES alunos(id) ON DELETE CASCADE,
        FOREIGN KEY (id_motorista) REFERENCES motoristas(id) ON DELETE CASCADE
    );
    """)

    # Tabela de Posição Atual da Van
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS posicao_van (
        id INTEGER PRIMARY KEY CHECK(id = 1),
        id_motorista INTEGER,
        latitude REAL,
        longitude REAL,
        timestamp TEXT
    );
    """)

    # Tabela de Histórico de Posições (Alta Volatilidade)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS historico_posicoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_motorista INTEGER,
        latitude REAL,
        longitude REAL,
        timestamp TEXT
    );
    """)

    # Tabela de Histórico de ETAs calculados (para EWMA)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS historico_etas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_aluno INTEGER NOT NULL,
        duracao_segundos REAL NOT NULL,
        timestamp TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        FOREIGN KEY (id_aluno) REFERENCES alunos(id) ON DELETE CASCADE
    );
    """)

    conn.commit()
    conn.close()
    print("Database tables initialized successfully.")

def seed_db():
    """Popula o banco de dados com dados iniciais de teste caso esteja vazio."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Verifica se já está populado
    cursor.execute("SELECT COUNT(*) FROM administradores;")
    if cursor.fetchone()[0] > 0:
        print("Database already contains seed data. Skipping seed.")
        conn.close()
        return

    # 1. Administrador padrão (usuario: admin, senha: admin123)
    senha_hash = generate_password_hash("admin123")
    cursor.execute(
        "INSERT INTO administradores (usuario, senha_hash) VALUES (?, ?);",
        ("admin", senha_hash)
    )

    # 2. Motoristas (3 Perfis)
    cursor.execute(
        "INSERT INTO motoristas (id, nome, email, telefone, status_cadastro, rastreamento_bloqueado, placa_van) VALUES (?, ?, ?, ?, ?, ?, ?);",
        (1, "Carlos Alencar", "carlos@van.com", "11999998888", "ativo", 0, "ABC-1234")
    )
    cursor.execute(
        "INSERT INTO motoristas (id, nome, email, telefone, status_cadastro, rastreamento_bloqueado, placa_van) VALUES (?, ?, ?, ?, ?, ?, ?);",
        (2, "Marcos Rocha", "marcos@van.com", "11988887777", "ativo", 0, "DEF-5678")
    )
    cursor.execute(
        "INSERT INTO motoristas (id, nome, email, telefone, status_cadastro, rastreamento_bloqueado, placa_van) VALUES (?, ?, ?, ?, ?, ?, ?);",
        (3, "Fernando Costa", "fernando@van.com", "11977776666", "ativo", 0, "GHI-9012")
    )

    # 3. Responsáveis (5 Perfis - Incluindo o Henrique)
    cursor.execute(
        "INSERT INTO responsaveis (id, nome, email) VALUES (?, ?, ?);",
        (1, "Henrique de Sousa Silva", "henriquezk2020@gmail.com")
    )
    cursor.execute(
        "INSERT INTO responsaveis (id, nome, email) VALUES (?, ?, ?);",
        (2, "Mariana Sousa Silva", "mariana@responsavel.com")
    )
    cursor.execute(
        "INSERT INTO responsaveis (id, nome, email) VALUES (?, ?, ?);",
        (3, "Roberto Souza", "roberto@responsavel.com")
    )
    cursor.execute(
        "INSERT INTO responsaveis (id, nome, email) VALUES (?, ?, ?);",
        (4, "Juliana Ramos", "juliana@responsavel.com")
    )
    cursor.execute(
        "INSERT INTO responsaveis (id, nome, email) VALUES (?, ?, ?);",
        (5, "André Santos", "andre@responsavel.com")
    )

    # 4. Alunos (5 Perfis - Pedro de Sousa Silva em Arujá e outros)
    cursor.execute(
        "INSERT INTO alunos (id, nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, id_motorista_atual, escola) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
        (1, "Pedro de Sousa Silva", -23.405500, -46.328500, 1.0, 0, 1, "Colégio Guarulhos")
    )
    cursor.execute(
        "INSERT INTO alunos (id, nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, id_motorista_atual, escola) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
        (2, "Lucas Sousa Silva", -23.403000, -46.324500, 1.0, 0, 1, "Colégio Guarulhos")
    )
    cursor.execute(
        "INSERT INTO alunos (id, nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, id_motorista_atual, escola) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
        (3, "Camila Souza", -23.401000, -46.321000, 1.0, 0, 2, "Escola Estadual Arujá")
    )
    cursor.execute(
        "INSERT INTO alunos (id, nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, id_motorista_atual, escola) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
        (4, "Gustavo Ramos", -23.408000, -46.331000, 1.0, 0, 2, "Escola Estadual Arujá")
    )
    cursor.execute(
        "INSERT INTO alunos (id, nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, id_motorista_atual, escola) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
        (5, "Beatriz Santos", -23.409000, -46.332000, 1.0, 0, 3, "EMEF Monteiro Lobato")
    )

    # 5. Canais de Contato (Para notificação Telegram/WhatsApp)
    cursor.execute(
        "INSERT INTO canais_contato (id_responsavel, tipo_canal, identificador) VALUES (?, ?, ?);",
        (1, "telegram", "6465208194")
    )
    cursor.execute(
        "INSERT INTO canais_contato (id_responsavel, tipo_canal, identificador) VALUES (?, ?, ?);",
        (2, "telegram", "123456789")
    )
    cursor.execute(
        "INSERT INTO canais_contato (id_responsavel, tipo_canal, identificador) VALUES (?, ?, ?);",
        (3, "whatsapp", "11966665555")
    )

    # 6. Relacionamento Responsável <-> Aluno (M:N)
    cursor.execute("INSERT INTO responsavel_aluno (id_responsavel, id_aluno) VALUES (?, ?);", (1, 1))
    cursor.execute("INSERT INTO responsavel_aluno (id_responsavel, id_aluno) VALUES (?, ?);", (2, 2))
    cursor.execute("INSERT INTO responsavel_aluno (id_responsavel, id_aluno) VALUES (?, ?);", (3, 3))
    cursor.execute("INSERT INTO responsavel_aluno (id_responsavel, id_aluno) VALUES (?, ?);", (4, 4))
    cursor.execute("INSERT INTO responsavel_aluno (id_responsavel, id_aluno) VALUES (?, ?);", (5, 5))

    # 7. Posição Inicial da Van (Em Arujá, longe da casa do Pedro)
    cursor.execute(
        "INSERT OR REPLACE INTO posicao_van (id, id_motorista, latitude, longitude, timestamp) VALUES (?, ?, ?, ?, datetime('now', 'localtime'));",
        (1, 1, -23.3995, -46.3202)
    )

    # 8. Vínculos de Transporte Confirmados
    cursor.execute(
        "INSERT INTO vinculos_transporte (id_aluno, id_motorista, status_vinculo, token_validacao) VALUES (?, ?, ?, ?);",
        (1, 1, 'confirmado', 'seed_token_pedro_123')
    )
    cursor.execute(
        "INSERT INTO vinculos_transporte (id_aluno, id_motorista, status_vinculo, token_validacao) VALUES (?, ?, ?, ?);",
        (2, 1, 'confirmado', 'seed_token_lucas_123')
    )
    cursor.execute(
        "INSERT INTO vinculos_transporte (id_aluno, id_motorista, status_vinculo, token_validacao) VALUES (?, ?, ?, ?);",
        (3, 2, 'confirmado', 'seed_token_camila_123')
    )
    cursor.execute(
        "INSERT INTO vinculos_transporte (id_aluno, id_motorista, status_vinculo, token_validacao) VALUES (?, ?, ?, ?);",
        (4, 2, 'confirmado', 'seed_token_gustavo_123')
    )
    cursor.execute(
        "INSERT INTO vinculos_transporte (id_aluno, id_motorista, status_vinculo, token_validacao) VALUES (?, ?, ?, ?);",
        (5, 3, 'confirmado', 'seed_token_beatriz_123')
    )

    conn.commit()
    conn.close()
    print("Database seeded with test data successfully.")

if __name__ == "__main__":
    init_db(force=True)
    seed_db()
```

---

# 🧠 BLOCO 5 — BACKEND: ia_engine.py (Motor de IA Local)

Classificador de intenções baseado em TF-IDF + Regressão Logística (Scikit-Learn). Treina localmente em menos de 1 segundo.

```python
"""
ia_engine.py — Motor de IA Local do Sistema ANTE
Classificador de Intencoes usando TF-IDF + Regressao Logistica (Scikit-Learn)

Treina em < 1 segundo na inicializacao e classifica intencoes de mensagens
de usuarios do Telegram sem depender de APIs externas (Azure, OpenAI, etc.).
"""
import json
import os

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

# Caminho do ficheiro de treino (relativo ao diretorio do script)
CAMINHO_DADOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados_treino.json")


class IA_Classificador:
    """
    Classificador de intencoes baseado em TF-IDF + LogisticRegression.
    Treina localmente com dados em dados_treino.json.
    """

    def __init__(self):
        self.vectorizer = TfidfVectorizer()
        self.model = LogisticRegression(max_iter=1000)
        self.treinado = False

    def treinar_modelo(self, caminho_json=CAMINHO_DADOS):
        """Le o JSON de treino, treina o modelo e deixa pronto em memoria."""
        if not os.path.exists(caminho_json):
            print(f"[IA ANTE] ERRO: Arquivo {caminho_json} nao encontrado!")
            return False

        with open(caminho_json, "r", encoding="utf-8") as f:
            dados = json.load(f)

        X_texto = []
        y_intencao = []

        # Mapeia o JSON de treino para vetores da IA
        for intencao, frases in dados.items():
            for frase in frases:
                X_texto.append(frase.lower())
                y_intencao.append(intencao)

        # Processo de Extracao de Features e Treino Matematico da IA
        X_vetorizado = self.vectorizer.fit_transform(X_texto)
        self.model.fit(X_vetorizado, y_intencao)
        self.treinado = True

        total_frases = len(X_texto)
        total_intencoes = len(dados.keys())
        print(f"[IA ANTE] Rede Linear treinada! {total_frases} frases | {total_intencoes} intencoes: {list(dados.keys())}")
        return True

    def predizer(self, texto_usuario):
        """
        Classifica a intencao do texto recebido.

        Retorna:
            Nome da intencao detectada ou 'None' se abaixo do limiar de confianca.
        """
        if not self.treinado:
            print("[IA ANTE] AVISO: Modelo nao treinado. Retornando None.")
            return "None"

        # Converte a frase do usuario no mesmo formato matematico do treino
        vetor_usuario = self.vectorizer.transform([texto_usuario.lower()])

        # Predicao da IA com calculo de probabilidade
        probabilidades = self.model.predict_proba(vetor_usuario)
        max_prob = probabilidades.max()

        # Limiar dinamico: frases curtas (1-2 palavras) aceitam menos confianca
        palavras = len(texto_usuario.split())
        threshold = 0.30 if palavras <= 2 else 0.45

        # Limiar de confianca (Threshold)
        if max_prob < threshold:
            print(f"[IA ANTE] Baixa confianca ({max_prob:.1%}) para: '{texto_usuario}' -> None")
            return "None"

        intencao = self.model.predict(vetor_usuario)[0]
        print(f"[IA ANTE] '{texto_usuario}' -> {intencao} ({max_prob:.1%})")
        return intencao

    def extrair_entidades(self, texto_usuario):
        """
        Extrai entidades simples (Aluno, Motorista, Escola/Local) do texto usando NLP baseado em regras.
        Retorna uma lista de dicionários com as entidades encontradas.
        """
        import re
        entidades = []
        
        # 1. Padrões comuns para Aluno (captura nomes próprios após gatilhos)
        padrao_aluno = re.compile(
            r'(?:filho|filha|aluno|aluna|crianca|estudante|registrar o|registrar a|cadastrar o|cadastrar a)\s+([A-ZÀ-Ú][a-zà-ú]+(?:\s+[A-ZÀ-Ú][a-zà-ú]+)*)'
        )
        match_aluno = padrao_aluno.search(texto_usuario)
        if not match_aluno:
            padrao_aluno_nocase = re.compile(
                r'(?:filho|filha|aluno|aluna|crianca|estudante|registrar o|registrar a|cadastrar o|cadastrar a)\s+([a-zà-ú]+)', re.IGNORECASE
            )
            match_aluno = padrao_aluno_nocase.search(texto_usuario)
            
        if match_aluno:
            entidades.append({
                "categoria": "ALUNO",
                "valor": match_aluno.group(1).strip().title()
            })
            
        # 2. Padrões comuns para Motorista
        padrao_motorista = re.compile(
            r'(?:motorista|tio|tia|van do|van da)\s+([A-ZÀ-Ú][a-zà-ú]+(?:\s+[A-ZÀ-Ú][a-zà-ú]+)*)'
        )
        match_motorista = padrao_motorista.search(texto_usuario)
        if not match_motorista:
            padrao_motorista_nocase = re.compile(
                r'(?:motorista|tio|tia|van do|van da)\s+([a-zà-ú]+)', re.IGNORECASE
            )
            match_motorista = padrao_motorista_nocase.search(texto_usuario)
            
        if match_motorista:
            nome_motorista = match_motorista.group(1).strip().title()
            if not any(e["valor"] == nome_motorista for e in entidades):
                entidades.append({
                    "categoria": "MOTORISTA",
                    "valor": nome_motorista
                })
                
        # 3. Padrões para Escolas/Destinos
        padrao_escola = re.compile(
            r'(?:colegio|colégio|escola|emef)\s+([a-zà-ú]+(?:\s+[a-zà-ú]+)*)', re.IGNORECASE
        )
        match_escola = padrao_escola.search(texto_usuario)
        if match_escola:
            entidades.append({
                "categoria": "DESTINO",
                "valor": match_escola.group(0).strip().title()
            })
            
        return entidades


# Instancia global para o sistema — treinada uma vez ao importar
ia_ante = IA_Classificador()
```

---

# 📍 BLOCO 6 — BACKEND: geofencing.py (Cercas Virtuais + EWMA)

Lógica de geofencing com debounce, EWMA (Média Móvel Exponencial Ponderada) e envio direto via Telegram.

```python
import math
import threading
import requests
import json
from database import get_db_connection
from services.osrm_service import calcular_rota_osrm

# ─── CONFIG ─────────────────────────────────────────────────────────────────────
N8N_WEBHOOK_URL = "http://localhost:5678/webhook/alerta_van"
TELEGRAM_TOKEN  = "8215592047:AAGK_RM4PlWtjfyFHLzIh5ilIpas4PXRkkc"
TELEGRAM_API    = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"

# Limiar em segundos (5 minutos de viagem real pelas ruas)
LIMIAR_SEGUNDOS = 300

# ─── LOCK ANTI-DUPLICATAS ───────────────────────────────────────────────────────
_geofencing_lock = threading.Lock()

# ─── HAVERSINE (utilidade auxiliar, usada em fallback) ──────────────────────────
def haversine(lat1, lon1, lat2, lon2):
    """Calcula a distância em quilômetros entre dois pontos geográficos."""
    R = 6371.0  # Raio da Terra em Km
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.sin(dlon / 2) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


# --- ENVIO DIRETO TELEGRAM ---
def _enviar_telegram_direto(chat_id, mensagem, reply_markup=None):
    """Envia mensagem formatada em HTML diretamente pela API do Telegram com suporte a botões."""
    payload = {
        "chat_id": chat_id,
        "text": mensagem,
        "parse_mode": "HTML"
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    try:
        r = requests.post(TELEGRAM_API, json=payload, timeout=10)
        print(f"[TELEGRAM DIRETO] chat_id={chat_id} | status={r.status_code}")
        return r.status_code == 200
    except Exception as e:
        print(f"[TELEGRAM DIRETO Erro] {e}")
        return False


# --- FORMATAR MENSAGEM ---
def _formatar_mensagem_alerta(nome_aluno, distancia_km, tempo_minutos, usando_ewma=False):
    """Gera a string HTML rica para o alerta de proximidade."""
    tag_ewma = " (suavizado por EWMA)" if usando_ewma else ""
    return (
        f"🚐 <b>ALERTA ANTE - Transporte Escolar</b>\n\n"
        f"A van que transporta <b>{nome_aluno}</b> esta se aproximando!\n\n"
        f"Distancia atual: <b>{distancia_km} km</b>\n"
        f"Tempo estimado de chegada: <b>{tempo_minutos} min</b>{tag_ewma}"
    )


# ─── LÓGICA PRINCIPAL DE GEOFENCING ────────────────────────────────────────────
def verificar_geofencing(id_motorista, van_lat, van_lng):
    """Consulta a API OSRM para cada aluno do motorista ativo.

    Lógica de DEBOUNCE:
      - Se duração < 300s e aluno NÃO foi avisado → envia alerta + trava (status_aviso = 1)
      - Se duração >= 300s e aluno JÁ foi avisado  → reseta trava (status_aviso = 0)
      - Se duração < 300s e aluno JÁ foi avisado   → ignora (debounce ativo)

    O threading.Lock garante que duas atualizações de posição concorrentes não
    processem o mesmo aluno ao mesmo tempo, eliminando duplicatas.
    """
    print(f"\n[GEOFENCING] --------------------------------------------------")
    print(f"[GEOFENCING] Verificacao para Motorista ID {id_motorista} em ({van_lat}, {van_lng})")

    with _geofencing_lock:
        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            cursor.execute(
                "SELECT id, nome, lat_casa, lng_casa, status_aviso "
                "FROM alunos WHERE id_motorista_atual = ?;",
                (id_motorista,)
            )
            alunos = cursor.fetchall()

            if not alunos:
                print(f"[GEOFENCING] Nenhum aluno vinculado ao motorista {id_motorista}.")
                return

            for aluno in alunos:
                aluno_id      = aluno["id"]
                aluno_nome    = aluno["nome"]
                lat_casa      = aluno["lat_casa"]
                lng_casa      = aluno["lng_casa"]
                status_aviso  = aluno["status_aviso"]

                # --- Chama OSRM ---
                res = calcular_rota_osrm(van_lat, van_lng, lat_casa, lng_casa)

                if res["status"] != "success":
                    print(f"[GEOFENCING] [ERRO] OSRM falhou para {aluno_nome}. Pulando.")
                    continue

                duration      = res["duration"]   # segundos
                distance      = res["distance"]   # metros

                # --- Algoritmo EWMA (Media Movel Exponencial Ponderada) ---
                cursor.execute(
                    "SELECT duracao_segundos FROM historico_etas WHERE id_aluno = ? ORDER BY id DESC LIMIT 1;",
                    (aluno_id,)
                )
                ultimo_eta = cursor.fetchone()
                
                alpha = 0.7
                if ultimo_eta:
                    duration_suavizada = alpha * duration + (1.0 - alpha) * ultimo_eta["duracao_segundos"]
                    usou_ewma = True
                else:
                    duration_suavizada = duration
                    usou_ewma = False
                
                cursor.execute(
                    "INSERT INTO historico_etas (id_aluno, duracao_segundos) VALUES (?, ?);",
                    (aluno_id, duration_suavizada)
                )
                conn.commit()

                distancia_km  = round(distance / 1000.0, 1)
                tempo_minutos = math.ceil(duration_suavizada / 60.0)

                print(f"[GEOFENCING] [STATUS] {aluno_nome}: {distancia_km} km | {tempo_minutos} min (EWMA={usou_ewma}) | aviso={status_aviso}")

                # --- CASO 1: Dentro do raio E ainda nao avisado -> DISPARA ---
                if duration_suavizada < LIMIAR_SEGUNDOS and not status_aviso:
                    print(f"[TRIGGER] [AVISO] {aluno_nome} - dentro de {tempo_minutos} min (suavizado)! Enviando alerta...")

                    cursor.execute(
                        "UPDATE alunos SET status_aviso = 1 WHERE id = ?;",
                        (aluno_id,)
                    )
                    conn.commit()

                    cursor.execute(
                        """
                        SELECT cc.tipo_canal, cc.identificador
                        FROM canais_contato cc
                        JOIN responsavel_aluno ra ON cc.id_responsavel = ra.id_responsavel
                        WHERE ra.id_aluno = ?;
                        """,
                        (aluno_id,)
                    )
                    canais = cursor.fetchall()

                    mensagem = _formatar_mensagem_alerta(aluno_nome, distancia_km, tempo_minutos, usando_ewma=usou_ewma)
                    
                    keyboard = {
                        "inline_keyboard": [[
                            {"text": "Clique aqui 🗺️", "url": "http://localhost:5000/mapa"}
                        ]]
                    }

                    for canal in canais:
                        if canal["tipo_canal"] == "telegram":
                            _enviar_telegram_direto(canal["identificador"], mensagem, reply_markup=keyboard)

                    canais_contato = [
                        {"tipo_canal": c["tipo_canal"], "identificador": c["identificador"]}
                        for c in canais
                    ]
                    payload = {
                        "id_aluno": aluno_id,
                        "nome": aluno_nome,
                        "distancia_km": distancia_km,
                        "tempo_minutos": tempo_minutos,
                        "mensagem_formatada": mensagem,
                        "canais_contato": canais_contato
                    }
                    try:
                        r = requests.post(N8N_WEBHOOK_URL, json=payload, timeout=5)
                        print(f"[N8N] Webhook enviado. Status: {r.status_code}")
                    except Exception as e:
                        print(f"[N8N Erro] {e}")

                # --- CASO 2: Dentro do raio MAS ja avisado -> DEBOUNCE ---
                elif duration_suavizada < LIMIAR_SEGUNDOS and status_aviso:
                    print(f"[DEBOUNCE] [INFO] {aluno_nome} - ja notificado. Ignorando duplicata.")

                # --- CASO 3: Fora do raio E avisado -> RESETA trava ---
                elif duration_suavizada >= LIMIAR_SEGUNDOS and status_aviso:
                    print(f"[RESET] [INFO] {aluno_nome} - van se afastou ({tempo_minutos} min). Resetando trava.")
                    cursor.execute(
                        "UPDATE alunos SET status_aviso = 0 WHERE id = ?;",
                        (aluno_id,)
                    )
                    conn.commit()

                # --- CASO 4: Fora do raio e nao avisado -> nada a fazer ---
                else:
                    print(f"[OK] [INFO] {aluno_nome} - fora do raio ({tempo_minutos} min). Sem acao.")

        except Exception as e:
            print(f"[GEOFENCING ERRO] [ERRO] {e}")
        finally:
            conn.close()

    print(f"[GEOFENCING] --------------------------------------------------\n")
```

---

# 🗺️ BLOCO 7 — BACKEND: services/osrm_service.py (Roteamento Viário)

```python
import requests

def calcular_rota_osrm(lat_van, lng_van, lat_aluno, lng_aluno):
    """
    Consome a API pública do OSRM para obter a rota viária real entre a van e a casa do aluno.
    Importante: O OSRM espera longitude primeiro na URL!
    Retorna um dicionário com:
        - duration: tempo em segundos
        - distance: distância em metros
        - status: 'success' ou 'error'
    """
    url = f"http://router.project-osrm.org/route/v1/driving/{lng_van},{lat_van};{lng_aluno},{lat_aluno}?overview=false"
    try:
        response = requests.get(url, timeout=5)
        if response.status_code == 200:
            data = response.json()
            if data.get("code") == "Ok" and data.get("routes"):
                route = data["routes"][0]
                return {
                    "status": "success",
                    "duration": route.get("duration", 0.0),
                    "distance": route.get("distance", 0.0)
                }
    except Exception as e:
        print(f"[OSRM SERVICE] Erro ao consultar API OSRM: {e}")
    
    return {"status": "error", "duration": 0.0, "distance": 0.0}
```

---

# 🔐 BLOCO 8 — BACKEND: routes/admin_routes.py (CRUD Administrativo)

```python
from flask import Blueprint, request, jsonify, session
from functools import wraps
from werkzeug.security import check_password_hash
from database import get_db_connection

admin_bp = Blueprint('admin', __name__)

def admin_required(f):
    """Decorator para exigir autenticação de administrador nas rotas."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('admin_logged_in'):
            return jsonify({"erro": "Nao autorizado. Acesso restrito a administradores."}), 401
        return f(*args, **kwargs)
    return decorated_function

@admin_bp.route('/login', methods=['POST'])
def login():
    """Realiza o login do administrador e inicia a sessão segura."""
    dados = request.json or {}
    usuario = dados.get('usuario')
    senha = dados.get('senha')
    
    if not usuario or not senha:
        return jsonify({"erro": "Usuario e senha sao obrigatorios."}), 400
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM administradores WHERE usuario = ?;", (usuario,))
    admin = cursor.fetchone()
    conn.close()
    
    if admin and check_password_hash(admin['senha_hash'], senha):
        session['admin_logged_in'] = True
        session['usuario'] = usuario
        return jsonify({"status": "sucesso", "mensagem": "Login efetuado com sucesso."}), 200
        
    return jsonify({"erro": "Usuario ou senha invalidos."}), 401

@admin_bp.route('/logout', methods=['GET', 'POST'])
def logout():
    """Destrói a sessão do administrador."""
    session.pop('admin_logged_in', None)
    session.pop('usuario', None)
    return jsonify({"status": "sucesso", "mensagem": "Logout efetuado com sucesso."}), 200

# ==================== CRUD MOTORISTAS ====================

@admin_bp.route('/api/motoristas', methods=['GET'])
@admin_required
def listar_motoristas():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT 
            m.*, 
            GROUP_CONCAT(a.nome || ' (Destino: ' || a.escola || ' | Pais: ' || r.nome || ' | Tel: ' || COALESCE(
                (SELECT cc.identificador FROM canais_contato cc WHERE cc.id_responsavel = r.id AND cc.tipo_canal = 'whatsapp' LIMIT 1),
                (SELECT cc.identificador FROM canais_contato cc WHERE cc.id_responsavel = r.id AND cc.tipo_canal = 'telegram' LIMIT 1),
                'Sem Contato'
            ) || ')', '; ') AS passageiros
        FROM motoristas m
        LEFT JOIN alunos a ON m.id = a.id_motorista_atual
        LEFT JOIN responsavel_aluno ra ON a.id = ra.id_aluno
        LEFT JOIN responsaveis r ON ra.id_responsavel = r.id
        GROUP BY m.id;
    """)
    motoristas = [dict(m) for m in cursor.fetchall()]
    conn.close()
    return jsonify(motoristas), 200

@admin_bp.route('/api/motoristas', methods=['POST'])
@admin_required
def criar_motorista():
    dados = request.json or {}
    nome = dados.get('nome')
    email = dados.get('email')
    telefone = dados.get('telefone')
    status_cadastro = dados.get('status_cadastro', 'ativo')
    placa_van = dados.get('placa_van')
    
    if not nome or not email or not telefone:
        return jsonify({"erro": "Nome, email e telefone sao obrigatorios."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
         cursor.execute(
             "INSERT INTO motoristas (nome, email, telefone, status_cadastro, placa_van) VALUES (?, ?, ?, ?, ?);",
             (nome, email, telefone, status_cadastro, placa_van)
         )
         conn.commit()
         novo_id = cursor.lastrowid
         return jsonify({"status": "sucesso", "id": novo_id}), 201
    except Exception as e:
        return jsonify({"erro": f"Erro ao criar motorista (talvez e-mail ja cadastrado): {e}"}), 400
    finally:
        conn.close()

@admin_bp.route('/api/motoristas/<int:id>', methods=['PUT'])
@admin_required
def atualizar_motorista(id):
    dados = request.json or {}
    nome = dados.get('nome')
    email = dados.get('email')
    telefone = dados.get('telefone')
    status_cadastro = dados.get('status_cadastro')
    rastreamento_bloqueado = dados.get('rastreamento_bloqueado')
    placa_van = dados.get('placa_van')
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    campos = []
    valores = []
    
    if nome is not None: campos.append("nome = ?"); valores.append(nome)
    if email is not None: campos.append("email = ?"); valores.append(email)
    if telefone is not None: campos.append("telefone = ?"); valores.append(telefone)
    if status_cadastro is not None: campos.append("status_cadastro = ?"); valores.append(status_cadastro)
    if rastreamento_bloqueado is not None: campos.append("rastreamento_bloqueado = ?"); valores.append(rastreamento_bloqueado)
    if placa_van is not None: campos.append("placa_van = ?"); valores.append(placa_van)
        
    if not campos:
        conn.close()
        return jsonify({"erro": "Nenhum campo informado para atualizacao."}), 400
        
    valores.append(id)
    query = f"UPDATE motoristas SET {', '.join(campos)} WHERE id = ?;"
    
    try:
        cursor.execute(query, valores)
        conn.commit()
        return jsonify({"status": "sucesso"}), 200
    except Exception as e:
        return jsonify({"erro": f"Erro ao atualizar motorista: {e}"}), 400
    finally:
        conn.close()

@admin_bp.route('/api/motoristas/<int:id>', methods=['DELETE'])
@admin_required
def deletar_motorista(id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM motoristas WHERE id = ?;", (id,))
        conn.commit()
        return jsonify({"status": "sucesso", "mensagem": "Motorista deletado com remocao segura."}), 200
    except Exception as e:
        return jsonify({"erro": f"Erro ao deletar motorista: {e}"}), 400
    finally:
        conn.close()


# ==================== CRUD RESPONSÁVEIS ====================

@admin_bp.route('/api/responsaveis', methods=['GET'])
@admin_required
def listar_responsaveis():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT 
            r.id, r.nome, r.email, 
            GROUP_CONCAT(a.nome, ', ') AS criancas_atreladas,
            GROUP_CONCAT(COALESCE(m.nome, 'Não associado'), ', ') AS motoristas_escolhidos
        FROM responsaveis r
        LEFT JOIN responsavel_aluno ra ON r.id = ra.id_responsavel
        LEFT JOIN alunos a ON ra.id_aluno = a.id
        LEFT JOIN motoristas m ON a.id_motorista_atual = m.id
        GROUP BY r.id;
    """)
    responsaveis = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify(responsaveis), 200

@admin_bp.route('/api/responsaveis', methods=['POST'])
@admin_required
def criar_responsavel():
    dados = request.json or {}
    nome = dados.get('nome')
    email = dados.get('email')
    
    if not nome or not email:
        return jsonify({"erro": "Nome e email sao obrigatorios."}), 400
        
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO responsaveis (nome, email) VALUES (?, ?);", (nome, email))
        conn.commit()
        novo_id = cursor.lastrowid
        return jsonify({"status": "sucesso", "id": novo_id}), 201
    except Exception as e:
        return jsonify({"erro": f"Erro ao criar responsavel: {e}"}), 400
    finally:
        conn.close()

@admin_bp.route('/api/responsaveis/<int:id>', methods=['PUT'])
@admin_required
def atualizar_responsavel(id):
    dados = request.json or {}
    nome = dados.get('nome')
    email = dados.get('email')
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    campos = []
    valores = []
    if nome is not None: campos.append("nome = ?"); valores.append(nome)
    if email is not None: campos.append("email = ?"); valores.append(email)
        
    if not campos:
        conn.close()
        return jsonify({"erro": "Nenhum campo informado para atualizacao."}), 400
        
    valores.append(id)
    query = f"UPDATE responsaveis SET {', '.join(campos)} WHERE id = ?;"
    
    try:
        cursor.execute(query, valores)
        conn.commit()
        return jsonify({"status": "sucesso"}), 200
    except Exception as e:
        return jsonify({"erro": f"Erro ao atualizar responsavel: {e}"}), 400
    finally:
        conn.close()

@admin_bp.route('/api/responsaveis/<int:id>', methods=['DELETE'])
@admin_required
def deletar_responsavel(id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM responsaveis WHERE id = ?;", (id,))
        conn.commit()
        return jsonify({"status": "sucesso", "mensagem": "Responsavel deletado com remocao segura."}), 200
    except Exception as e:
        return jsonify({"erro": f"Erro ao deletar responsavel: {e}"}), 400
    finally:
        conn.close()

# ==================== OUTRAS ROTAS AUXILIARES DO ADMIN ====================

@admin_bp.route('/api/vinculos', methods=['GET'])
@admin_required
def listar_vinculos():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT vt.*, a.nome as nome_aluno, m.nome as nome_motorista
        FROM vinculos_transporte vt
        JOIN alunos a ON vt.id_aluno = a.id
        JOIN motoristas m ON vt.id_motorista = m.id;
    """)
    vinculos = [dict(v) for v in cursor.fetchall()]
    conn.close()
    return jsonify(vinculos), 200
```

---

# 📱 BLOCO 9 — BACKEND: routes/telegram_routes.py (Webhook Reverso Telegram)

```python
import requests
from flask import Blueprint, request, jsonify
from ia_engine import ia_ante
from database import get_db_connection
from geofencing import haversine
from services.osrm_service import calcular_rota_osrm

telegram_bp = Blueprint('telegram', __name__)

TOKEN = "8215592047:AAGK_RM4PlWtjfyFHLzIh5ilIpas4PXRkkc"
API_URL = f"https://api.telegram.org/bot{TOKEN}"
NGROK_URL = "https://casino-slinky-swore.ngrok-free.dev"

# ── URLs do n8n ──────────────────────────────────────────────────────────────
N8N_TELEGRAM_WEBHOOK_URL_PROD = "http://127.0.0.1:5678/webhook/telegram-mensagem"
N8N_TELEGRAM_WEBHOOK_URL_TEST = "http://127.0.0.1:5678/webhook-test/telegram-mensagem"


def enviar_mensagem_telegram(chat_id, texto, reply_markup=None):
    """Envia mensagem formatada em HTML para a API do Telegram com botões opcionais."""
    url = f"{API_URL}/sendMessage"
    payload = {"chat_id": chat_id, "text": texto, "parse_mode": "HTML"}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    try:
        r = requests.post(url, json=payload, timeout=10)
        print(f"[TELEGRAM] Enviado para chat_id={chat_id} | status={r.status_code}")
        return r.json()
    except Exception as e:
        print(f"[TELEGRAM] Erro ao enviar mensagem: {e}")
        return {"ok": False, "description": str(e)}


def _responder_consultar_chegada(chat_id, from_name):
    """Processa a intenção ConsultarChegada DIRETAMENTE no Flask.
    Busca a posição da van, calcula distância OSRM para cada aluno do
    motorista e responde com os dados reais formatados em HTML.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute(
            """
            SELECT cc.id_responsavel, r.nome as resp_nome
            FROM canais_contato cc
            JOIN responsaveis r ON cc.id_responsavel = r.id
            WHERE cc.tipo_canal = 'telegram' AND cc.identificador = ?;
            """,
            (str(chat_id),)
        )
        resp = cursor.fetchone()
        
        if not resp:
            enviar_mensagem_telegram(chat_id,
                f"Ola {from_name}! Nao encontrei um cadastro vinculado ao seu Telegram.\n"
                f"Cadastre-se em: <a href='{NGROK_URL}/cadastro'>Formulario de Cadastro</a>"
            )
            return
        
        id_responsavel = resp["id_responsavel"]
        
        cursor.execute(
            """
            SELECT a.id, a.nome, a.lat_casa, a.lng_casa, a.id_motorista_atual, a.escola
            FROM alunos a
            JOIN responsavel_aluno ra ON a.id = ra.id_aluno
            WHERE ra.id_responsavel = ?;
            """,
            (id_responsavel,)
        )
        alunos = cursor.fetchall()
        
        if not alunos:
            enviar_mensagem_telegram(chat_id,
                f"Ola {from_name}! Voce ainda nao tem filhos cadastrados no sistema.\n"
                f"Cadastre em: <a href='{NGROK_URL}/cadastro'>Formulario de Cadastro</a>"
            )
            return
        
        linhas = []
        for aluno in alunos:
            nome_aluno = aluno["nome"]
            id_motorista = aluno["id_motorista_atual"]
            
            if not id_motorista:
                linhas.append(f"  - <b>{nome_aluno}</b>: sem motorista vinculado")
                continue
            
            cursor.execute(
                "SELECT latitude, longitude FROM posicao_van WHERE id_motorista = ?;",
                (id_motorista,)
            )
            van = cursor.fetchone()
            
            if not van:
                linhas.append(f"  - <b>{nome_aluno}</b>: van inativa no momento")
                continue
            
            res = calcular_rota_osrm(van["latitude"], van["longitude"], aluno["lat_casa"], aluno["lng_casa"])
            
            if res["status"] == "success":
                duration = res["duration"]
                
                cursor.execute(
                    "SELECT duracao_segundos FROM historico_etas WHERE id_aluno = ? ORDER BY id DESC LIMIT 1;",
                    (aluno["id"],)
                )
                ultimo_eta = cursor.fetchone()
                
                alpha = 0.7
                if ultimo_eta:
                    duration_suavizada = alpha * duration + (1.0 - alpha) * ultimo_eta["duracao_segundos"]
                    usou_ewma = True
                else:
                    duration_suavizada = duration
                    usou_ewma = False
                
                cursor.execute(
                    "INSERT INTO historico_etas (id_aluno, duracao_segundos) VALUES (?, ?);",
                    (aluno["id"], duration_suavizada)
                )
                conn.commit()

                import math
                dist_km = round(res["distance"] / 1000.0, 1)
                tempo_min = math.ceil(duration_suavizada / 60.0)
                tag_ewma = " (suavizado por EWMA 🤖)" if usou_ewma else ""
                linhas.append(
                    f"  - <b>{nome_aluno}</b>: a <b>{dist_km} km</b> "
                    f"(~<b>{tempo_min} min</b>{tag_ewma} de viagem)"
                )
            else:
                dist_h = round(haversine(van["latitude"], van["longitude"], aluno["lat_casa"], aluno["lng_casa"]), 1)
                linhas.append(f"  - <b>{nome_aluno}</b>: aprox. <b>{dist_h} km</b> (linha reta)")
        
        detalhes = "\n".join(linhas)
        mensagem = (
            f"Ola <b>{from_name}</b>! Aqui esta o status da van:\n\n"
            f"{detalhes}"
        )
        
        keyboard = {
            "inline_keyboard": [[
                {"text": "Clique aqui 🗺️", "url": f"{NGROK_URL}/mapa"}
            ]]
        }
        enviar_mensagem_telegram(chat_id, mensagem, reply_markup=keyboard)
        
    except Exception as e:
        print(f"[CONSULTAR CHEGADA Erro] {e}")
        enviar_mensagem_telegram(chat_id,
            f"Desculpe {from_name}, houve um erro ao consultar a posicao da van. Tente novamente em instantes."
        )
    finally:
        conn.close()


def _responder_saudacao(chat_id, from_name):
    """Responde à saudação com menu de opções."""
    mensagem = (
        f"Ola <b>{from_name}</b>! Bem-vindo ao <b>Sistema ANTE</b> de transporte escolar!\n\n"
        f"Posso te ajudar com:\n"
        f"1. <b>Onde esta a van?</b> (ex: \"onde ta a van?\")\n"
        f"2. <b>Cadastrar filho</b> (ex: \"quero cadastrar meu filho\")\n"
        f"3. <b>Solicitar acompanhamento</b> (ex: \"quero acompanhar a van\")\n\n"
        f"Como posso te ajudar?"
    )
    enviar_mensagem_telegram(chat_id, mensagem)


def _responder_cadastro(chat_id, from_name):
    """Responde com link para cadastro."""
    mensagem = (
        f"Ola <b>{from_name}</b>! Clique no botao abaixo para acessar o formulario e cadastrar o seu filho."
    )
    keyboard = {
        "inline_keyboard": [[
            {"text": "Clique aqui 📝", "url": f"{NGROK_URL}/cadastro"}
        ]]
    }
    enviar_mensagem_telegram(chat_id, mensagem, reply_markup=keyboard)


@telegram_bp.route('/api/telegram/receber', methods=['POST'])
def receber_telegram():
    """Recebe mensagens do Telegram. Processa as intenções principais 
    DIRETAMENTE no Flask (sem depender do n8n) para garantir dados corretos.
    
    Intenções processadas localmente:
      - ConsultarChegada: busca distância OSRM real e responde com km
      - Saudacao: menu de boas-vindas
      - CadastrarAluno: link para formulário
    
    Intenções delegadas ao n8n:
      - SolicitarAcompanhamento, SolicitarVinculo, Ajuda, etc.
    """
    dados = request.get_json() or {}
    
    if 'message' not in dados or 'text' not in dados.get('message', {}):
        return jsonify({"status": "ok"}), 200
    
    chat_id = dados['message']['chat']['id']
    texto = dados['message']['text']
    from_name = dados['message'].get('from', {}).get('first_name', 'Usuario')
    
    print(f"[TELEGRAM-PROXY] Mensagem recebida: '{texto}' de {from_name} (chat_id={chat_id})")
    
    # ── Classifica a intenção usando a IA local ──
    intencao = ia_ante.predizer(texto)
    print(f"[TELEGRAM-PROXY] Intencao detectada: {intencao}")
    
    # ── Processa localmente as intenções que precisam de dados do banco ──
    if intencao == "ConsultarChegada":
        _responder_consultar_chegada(chat_id, from_name)
        return jsonify({"status": "ok"}), 200
    
    if intencao == "Saudacao":
        _responder_saudacao(chat_id, from_name)
        return jsonify({"status": "ok"}), 200
    
    if intencao == "CadastrarAluno":
        _responder_cadastro(chat_id, from_name)
        return jsonify({"status": "ok"}), 200
    
    # ── Para outras intenções, delega ao n8n ──
    payload_para_n8n = {
        "update_id": dados.get("update_id", 0),
        "message": {
            "text": texto,
            "chat": {"id": chat_id},
            "from": {"first_name": from_name}
        }
    }
    
    for label, url in [("prod", N8N_TELEGRAM_WEBHOOK_URL_PROD), ("test", N8N_TELEGRAM_WEBHOOK_URL_TEST)]:
        try:
            print(f"[TELEGRAM-PROXY] Delegando ao n8n {label}...")
            r = requests.post(url, json=payload_para_n8n, timeout=5)
            if r.status_code == 200:
                print(f"[TELEGRAM-PROXY] Sucesso no n8n {label}.")
                return jsonify({"status": "ok"}), 200
            print(f"[TELEGRAM-PROXY] n8n {label} retornou {r.status_code}.")
        except requests.exceptions.RequestException as e:
            print(f"[TELEGRAM-PROXY] Erro n8n {label}: {e}")
    
    enviar_mensagem_telegram(chat_id,
        f"Desculpe {from_name}, nao entendi bem. Tente:\n\n"
        f"- \"onde esta a van?\"\n"
        f"- \"quero cadastrar meu filho\"\n"
        f"- \"bom dia\" (para ver o menu)"
    )
    
    return jsonify({"status": "ok"}), 200
```

---

# 🧪 BLOCO 10 — BACKEND: routes/nlp_routes.py (Endpoint NLP)

```python
from flask import Blueprint, request, jsonify
from ia_engine import ia_ante

nlp_bp = Blueprint('nlp', __name__)

@nlp_bp.route('/api/nlp/classificar', methods=['POST'])
def classificar_nlp():
    """Classifica a intencao de uma mensagem usando o motor de IA local (Scikit-Learn TF-IDF)
    e extrai entidades.
    Rota principal consumida pelo n8n em substituicao ao Azure CLU.
    """
    dados = request.get_json() or {}
    texto = dados.get('texto', '').strip()

    if not texto:
        return jsonify({"error": "Parametro 'texto' obrigatorio"}), 400

    intencao_detectada = ia_ante.predizer(texto)
    entidades_detectadas = ia_ante.extrair_entidades(texto)
    
    return jsonify({
        "status": "success",
        "intencao": intencao_detectada,
        "entidades": entidades_detectadas,
        "texto": texto
    }), 200

# Alias de compatibilidade com o endpoint anterior
@nlp_bp.route('/api/classificar-intencao', methods=['POST'])
def classificar_intencao():
    """Alias para /api/nlp/classificar (compatibilidade retroativa)."""
    return classificar_nlp()
```

---

# 📊 BLOCO 11 — DATASET DE TREINO DA IA (dados_treino.json)

```json
{
  "ConsultarChegada": [
    "onde esta a van", "quanto falta para chegar", "a van ja passou", "cade o motorista",
    "o transporte esta perto", "a carrinha demora", "quanto tempo falta",
    "onde esta o tio da van", "ja passou na rua de tras", "a van ta chegando",
    "falta muito para a van passar", "onde anda o motorista", "pode me dizer a localizacao da van",
    "a carrinha ja recolheu as criancas", "ja esta perto de casa", "cade a van que nao chegou",
    "previsao de chegada da van", "que horas o transporte chega", "a van se atrasou",
    "quais as coordenadas da van", "me passa o status da van", "a van ja saiu da escola",
    "rastreamento da van agora", "onde a van esta localizada", "meu filho ja esta na van",
    "a van ja buscou o joao", "o motorista ja ta vindo", "a van esta presa no transito",
    "daqui a quanto tempo a van chega", "queria saber a posicao da van",
    "ja posso descer para esperar a van", "a van ja cruzou a avenida",
    "onde fica a van nesse momento", "cade o tio", "a van ja recolheu o pessoal",
    "quanto tempo pro embarque", "a van mudou de rota", "o motorista ja iniciou o trajeto",
    "qual a distancia da van", "o transporte escolar ja ta perto", "a van ja esta na rua",
    "aonde esta a carrinha", "me avisa onde a van ta", "pode verificar a posicao da van",
    "o motorista ja comecou a rota", "tempo estimado para a van chegar", "a van ta longe",
    "onde esta o carro da escola", "localizacao em tempo real da van", "rastrear transporte escolar",
    "localizacao", "rastreamento", "distancia", "posicao", "mapa", "van", "onde",
    "quanto tempo", "chegou", "chegando", "perto", "longe", "chegar"
  ],
  "CadastrarAluno": [
    "quero cadastrar meu filho", "registrar nova crianca", "fazer cadastro de aluno",
    "incluir estudante na rota", "novo cadastro de crianca", "quero colocar meu filho na van",
    "cadastrar novo estudante", "como faco para cadastrar um aluno",
    "preciso registrar uma crianca no transporte", "adicionar meu filho na lista da van",
    "fazer a inscricao do meu filho na van", "cadastrar aluno novo",
    "quero registrar o joao na van", "como funciona o cadastro de criancas",
    "formulario para cadastrar estudante", "quero colocar mais um aluno na rota",
    "adicionar crianca no sistema", "cadastrar meu neto no transporte",
    "registrar aluno para o proximo mes", "quero fazer o cadastro de embarque",
    "como cadastrar endereco do aluno", "incluir crianca na van do motorista",
    "fazer cadastro de transporte escolar", "quero registrar uma nova matricula",
    "adicionar dependente no sistema da van", "cadastrar crianca para pegar a van",
    "como faco o registro do meu filho", "cadastrar aluno para o trajeto da escola",
    "quero inscrever meu filho na rota", "fazer o cadastro residencial do aluno",
    "inserir nova crianca no banco de dados", "fazer matricula de transporte para meu filho",
    "adicionar novo passageiro na van", "quero registrar o endereco do meu filho",
    "cadastro de aluno para comecar amanha", "como adicionar estudante na van",
    "quero fazer a inclusao de um aluno", "registrar crianca para transporte matutino",
    "cadastro de crianca para van da tarde", "incluir novo aluno no mapa",
    "cadastrar", "cadastro", "filho", "filha", "crianca", "aluno", "matricular",
    "registrar", "incluir", "inscricao", "estudante"
  ],
  "SolicitarAcompanhamento": [
    "quero acompanhar a van", "dar acesso para outra pessoa", "liberar rastreamento pro meu tio",
    "solicitar permissao de visualizacao", "adicionar segundo responsavel",
    "como dou acesso para a mae", "quero liberar o bot para o meu pai",
    "vincular outro numero para rastrear", "autorizar acesso para o avo",
    "quero cadastrar outro responsavel", "como adicionar mais alguem para ver a van",
    "permitir que outra pessoa veja a localizacao", "dar permissao de acesso ao transporte",
    "vincular numero do WhatsApp do pai", "liberar rastreador para o tio da crianca",
    "adicionar segundo telefone para avisos", "quero que a mae tambem receba os alertas",
    "como autorizar outro usuario no sistema", "vincular mais um contato ao aluno",
    "solicitar novo vinculo de responsavel", "liberar visualizacao do mapa para terceiros",
    "como cadastrar o pai no bot", "quero adicionar minha esposa no sistema",
    "dar acesso ao rastreamento para a baba", "autorizar mais um celular para ver a van",
    "como partilhar o acesso com o responsavel", "vincular conta do telegram do pai",
    "liberar alertas de proximidade para outra pessoa", "quero cadastrar o co-responsavel",
    "como dou permissao para monitorar a van", "adicionar outro membro da familia no bot",
    "quero que o pai veja o trajeto", "solicitar inclusao de segundo tutor",
    "vincular numero de telefone extra", "como liberar o acesso da van para o tio",
    "autorizar visualizacao da rota para outra pessoa", "quero adicionar outro contato na lista",
    "como cadastrar mais um responsavel pelo aluno", "liberar mapa para o pai",
    "vincular conta secundaria", "acompanhamento", "solicitar", "vinculo", "vincular",
    "motorista", "contrato", "acesso", "permissao", "responsavel",
    "quero acompanhar", "acompanhar a van", "quero ver a van", "ver a van",
    "quero monitorar a van", "monitorar a van", "quero rastrear", "quero visualizar",
    "quero liberar acesso", "liberar acesso", "segundo responsavel", "novo acesso"
  ],
  "SolicitarVinculo": [
    "quero contratar motorista", "solicitar vinculo com motorista",
    "quero contratar a van", "quero o motorista carlos", "solicitar transporte escolar",
    "quero vincular com um motorista", "quero vinculo com motorista",
    "contratar servico de van", "pedir motorista para meu filho",
    "solicitar servico de transporte", "como contrato a van", "quero a van do carlos",
    "iniciar contrato de transporte", "quero contratar transporte",
    "como faco para contratar a van", "vincular com motorista disponivel",
    "contratar", "solicitar transporte", "quero van", "motorista disponivel"
  ],
  "Saudacao": [
    "oi", "ola", "bom dia", "boa tarde", "tudo bem", "boa noite", "opa", "eae",
    "oi bot", "ola sistema", "tudo certinho", "salve", "como vai", "oi tudo bem",
    "bom dia bot", "boa tarde de trabalho", "ola preciso de ajuda",
    "oi gostaria de uma informacao", "oi pode me ajudar", "ola tudo bem com voce",
    "hello", "hi", "ei", "oi oi", "boas", "boa", "olá"
  ],
  "Ajuda": [
    "ajuda", "help", "o que voce faz", "como funciona", "para que serve",
    "quais opcoes", "menu", "o que posso perguntar", "me ajuda", "preciso de ajuda",
    "como usar", "comandos", "o que e o ante", "o que e esse sistema",
    "quais as funcionalidades", "o que posso fazer aqui", "me mostra as opcoes",
    "lista de comandos", "como interagir", "nao entendi como funciona"
  ]
}
```

---

# 🖥️ BLOCO 12 — FRONTEND: templates/admin.html (Painel Administrativo)

> **Nota:** Este arquivo contém o HTML completo do dashboard administrativo com login, CRUD de motoristas, responsáveis e vínculos usando Bootstrap 5, DataTables e tema dark mode. O código completo está nos templates Jinja2 do Flask e utiliza JavaScript vanilla para chamadas AJAX.

O arquivo `admin.html` possui 633 linhas e inclui:
- **Formulário de Login** com autenticação via sessão Flask
- **Dashboard com 3 abas:** Motoristas, Responsáveis, Vínculos
- **DataTables** com internacionalização pt-BR
- **Modais Bootstrap** para criação/edição de Motoristas e Responsáveis
- **CRUD completo** via fetch API (GET, POST, PUT, DELETE)
- **Theme:** Dark mode com variáveis CSS customizadas (Inter font, cores #0b0f19)

---

# 🗺️ BLOCO 13 — FRONTEND: templates/mapa_responsavel.html (Painel do Responsável)

> O arquivo `mapa_responsavel.html` possui 563 linhas e inclui:

- **Tela de Login** do responsável via e-mail
- **Formulário de Perfil** para editar nome, e-mail, Telegram ID e WhatsApp
- **Lista de Filhos** com cards dinâmicos e badges de status de vínculo
- **Mapa Leaflet.js** em tempo real com:
  - Tile layer CartoDB dark_all
  - Marcador customizado da van (emoji 🚐 pulsante)
  - Marcadores das casas dos alunos
  - Círculos de geofencing (raio de aviso)
  - Rota viária real via Leaflet Routing Machine (OSRM)
  - Polling a cada 5 segundos para atualização em tempo real
- **Modal de Solicitação de Vínculo** com select dinâmico de motoristas ativos

---

# 📝 BLOCO 14 — FRONTEND: templates/cadastro.html (Cadastro de Alunos)

> O arquivo `cadastro.html` possui 539 linhas e inclui:

- **Tela de Login** do responsável via e-mail (mesmo padrão)
- **Formulário de Cadastro** com campos: Nome, Endereço, Escola
- **Integração Google Maps JavaScript API** com:
  - Mapa interativo com estilo dark mode customizado
  - Geocodificação direta via Google Geocoder (endereço → coordenadas)
  - Geocodificação reversa (clique no mapa → endereço)
  - Marcador customizado SVG (emoji 🏠 verde)
  - Validação visual com overlay e spinner animado
- **Botão de cadastro** habilitado apenas após validação do endereço
- **Toast notifications** para feedback visual
- **Chave Google Maps API:** AIzaSyBAFjVTSLBo9cabcTFLE23NzRgDnzqWgTs

---

# ⚙️ BLOCO 15 — AUTOMAÇÃO N8N: chatbot_workflow.json (Chatbot Cognitivo)

**Nome do Workflow:** ANTE - Chatbot Cognitivo & Atendimento Reativo

**Fluxo de Execução:**
1. **Webhook** (POST `/webhook/telegram-mensagem`) → Recebe mensagem do Telegram
2. **Extrair Mensagens** (Code Node) → Normaliza dados de polling ou webhook único
3. **IA Local Flask (TF-IDF)** (HTTP Request) → Classifica intenção via `POST /api/nlp/classificar`
4. **Switch Intents** → Roteia por intenção detectada:
   - **ConsultarChegada** → Busca distância API → Responde com km via Telegram
   - **CadastrarAluno** → Responde com link para formulário de cadastro
   - **SolicitarAcompanhamento** → Solicita vínculo via API → Responde com token
   - **Saudacao** → Responde com menu de boas-vindas
   - **None/Default** → Responde com sugestões de comandos

```json
{
  "name": "ANTE - Chatbot Cognitivo & Atendimento Reativo",
  "nodes": [
    {
      "parameters": {
        "httpMethod": "POST",
        "path": "telegram-mensagem",
        "options": {}
      },
      "type": "n8n-nodes-base.webhook",
      "typeVersion": 1,
      "position": [0, 240],
      "id": "webhook-telegram",
      "name": "Webhook"
    },
    {
      "parameters": {
        "jsCode": "let updates = [];\nconst data = $input.first().json;\nif (data.result && Array.isArray(data.result)) {\n  updates = data.result;\n} else if (data.update_id) {\n  updates = [data];\n} else if (data.body && data.body.update_id) {\n  updates = [data.body];\n} else if (data.body && data.body.message) {\n  updates = [data.body];\n} else {\n  updates = [data];\n}\n\nreturn updates\n  .filter(u => u.message && u.message.text)\n  .map(u => ({\n    json: {\n      update_id: u.update_id || 0,\n      chat_id: u.message.chat.id,\n      message_text: u.message.text,\n      from_name: u.message.from?.first_name || 'Usuário'\n    }\n  }));"
      },
      "type": "n8n-nodes-base.code",
      "typeVersion": 2,
      "position": [200, 240],
      "id": "extract-messages",
      "name": "Extrair Mensagens"
    },
    {
      "parameters": {
        "method": "POST",
        "url": "http://127.0.0.1:5000/api/nlp/classificar",
        "sendBody": true,
        "contentType": "json",
        "bodyParameters": {
          "parameters": [
            { "name": "texto", "value": "={{ $json.message_text }}" }
          ]
        }
      },
      "type": "n8n-nodes-base.httpRequest",
      "typeVersion": 4.1,
      "position": [420, 240],
      "id": "ia-local-nlp",
      "name": "IA Local Flask (TF-IDF)"
    },
    {
      "parameters": {
        "dataType": "string",
        "value1": "={{ $json.intencao }}",
        "rules": {
          "rules": [
            { "value2": "ConsultarChegada" },
            { "value2": "CadastrarAluno", "output": 1 },
            { "value2": "SolicitarAcompanhamento", "output": 2 },
            { "value2": "Saudacao", "output": 3 }
          ]
        }
      },
      "type": "n8n-nodes-base.switch",
      "typeVersion": 1,
      "position": [660, 240],
      "id": "switch-intents",
      "name": "Switch Intents"
    }
  ],
  "connections": {
    "Webhook": { "main": [[{ "node": "Extrair Mensagens", "type": "main", "index": 0 }]] },
    "Extrair Mensagens": { "main": [[{ "node": "IA Local Flask (TF-IDF)", "type": "main", "index": 0 }]] },
    "IA Local Flask (TF-IDF)": { "main": [[{ "node": "Switch Intents", "type": "main", "index": 0 }]] },
    "Switch Intents": {
      "main": [
        [{ "node": "Buscar Distancia", "type": "main", "index": 0 }],
        [{ "node": "Responder Cadastro", "type": "main", "index": 0 }],
        [{ "node": "Solicitar Vinculo API", "type": "main", "index": 0 }],
        [{ "node": "Responder Saudacao", "type": "main", "index": 0 }],
        [{ "node": "Responder Default (None)", "type": "main", "index": 0 }]
      ]
    }
  }
}
```

---

# ⏰ BLOCO 16 — AUTOMAÇÃO N8N: cron_workflow.json (Regente Proativo)

**Nome do Workflow:** ANTE - O Regente Proativo (Escalas e Gestão IoT)

**Funções:**
1. **Verificação de Feriados (Domingo 18h):**
   - Cron dispara todo domingo às 18h
   - Consulta BrasilAPI (`/api/feriados/v1/2026`) para listar feriados da semana
   - Se há feriado, envia mensagem ao motorista via Telegram com botões Sim/Não

2. **Gestão de Escalas IoT (Segunda a Sexta):**
   - **Cron 06h** → Libera rastreamento (`POST /api/motoristas/bloquear` com `bloqueado: false`)
   - **Cron 09h** → Bloqueia rastreamento (`POST /api/motoristas/bloquear` com `bloqueado: true`)

---

# 🔔 BLOCO 17 — AUTOMAÇÃO N8N: geofencing_workflow.json (Alertas de Proximidade)

**Nome do Workflow:** ANTE - Alertas de Geofencing (Notificações Proativas)

**Fluxo:**
1. **Webhook** (POST `/webhook/alerta_van`) → Recebe payload do `geofencing.py`
2. **Enviar Alerta Telegram** → Envia mensagem HTML formatada para o responsável via Telegram API

O payload recebido contém: `id_aluno`, `nome`, `distancia_km`, `tempo_minutos`, `mensagem_formatada`, `canais_contato`.

---

# 🧪 BLOCO 18 — SCRIPTS AUXILIARES

## set_webhook.py (Pareamento Telegram)

```python
import sys
import requests

TOKEN = "8215592047:AAGK_RM4PlWtjfyFHLzIh5ilIpas4PXRkkc"
API_URL = f"https://api.telegram.org/bot{TOKEN}"

def main():
    if len(sys.argv) > 1:
        ngrok_url = sys.argv[1].strip()
    else:
        print("--- CONFIGURAÇÃO DE WEBHOOK REVERSO DO TELEGRAM ---")
        ngrok_url = input("Digite a URL do seu Ngrok (ex: https://xxx.ngrok-free.app): ").strip()

    if not ngrok_url:
        print("URL do Ngrok vazia. Operação cancelada.")
        return

    if ngrok_url.endswith("/"):
        ngrok_url = ngrok_url[:-1]
    
    if not ngrok_url.endswith("/api/telegram/receber"):
        webhook_url = f"{ngrok_url}/api/telegram/receber"
    else:
        webhook_url = ngrok_url

    print(f"\n[Telegram] Registrando webhook para: {webhook_url}...")
    
    try:
        endpoint = f"{API_URL}/setWebhook"
        params = {
            "url": webhook_url,
            "allowed_updates": ["message"]
        }
        
        response = requests.get(endpoint, params=params, timeout=10)
        result = response.json()
        
        if result.get("ok"):
            print("====================================================")
            print("🚀 Webhook registrado com sucesso no Telegram!")
            print(f"Descrição: {result.get('description')}")
            print("====================================================")
        else:
            print("====================================================")
            print("❌ Erro ao registrar webhook:")
            print(f"Detalhes: {result}")
            print("====================================================")
            
    except Exception as e:
        print(f"Erro de conexão ao chamar API do Telegram: {e}")

if __name__ == "__main__":
    main()
```

## list_workflows.py (Listador de workflows n8n)

```python
import requests
import json

# Lista workflows existentes no n8n
r = requests.get('http://127.0.0.1:5678/api/v1/workflows', headers={'Content-Type': 'application/json'})
print(f"Status: {r.status_code}")
data = r.json()
workflows = data.get('data', [])
for w in workflows:
    wid = w.get('id', '?')
    wname = w.get('name', '?')
    wactive = w.get('active', False)
    print(f"  ID={wid} | {wname} | active={wactive}")
```

## update_chatbot_workflow.py (Atualizador do Chatbot n8n)

```python
"""
Atualiza o workflow ANTE-Chatbot no n8n usando login de sessão.
"""
import requests
import json

N8N = "http://127.0.0.1:5678"
s = requests.Session()

login_combos = [
    {"email": "henriquezk2020@gmail.com", "password": "123456"},
    {"email": "henriquezk2020@gmail.com", "password": "admin"},
    {"email": "admin@admin.com", "password": "admin"},
    {"email": "henrique@ante.com", "password": "123456"},
]

logged_in = False
for creds in login_combos:
    try:
        r = s.post(f"{N8N}/rest/login", json=creds, timeout=5)
        print(f"  Login {creds['email']} -> {r.status_code}")
        if r.status_code == 200:
            logged_in = True
            print("  ✅ Login OK!")
            break
    except Exception as e:
        print(f"  Erro: {e}")

if not logged_in:
    print("\n❌ Não foi possível fazer login no n8n.")
    print("\nPara corrigir os KMs MANUALMENTE no n8n:")
    print("1. Abra http://localhost:5678")
    print("2. Clique no workflow 'ANTE - Chatbot Cognitivo & Atendimento Reativo'")
    print("3. Clique duplo no nó 'Responder Chegada'")
    print("4. No campo 'text', troque:")
    print("   {{ $json[0].distancia_km }}  →  {{ $json.distancia_km }}")
    print("   {{ $json[0].nome }}          →  {{ $json.nome }}")
    print("5. Salve (Ctrl+S) e ative o workflow")
    exit(0)

r = s.get(f"{N8N}/rest/workflows", timeout=5)
print(f"\nWorkflows: {r.status_code}")
data = r.json()
workflows = data.get("data", data)
if isinstance(workflows, list):
    for w in workflows:
        print(f"  ID={w['id']} | {w['name']}")

with open("automation_n8n/chatbot_workflow.json", "r", encoding="utf-8") as f:
    wf = json.load(f)

for w in workflows:
    if "Chatbot" in w.get("name", ""):
        wid = w["id"]
        print(f"\nAtualizando workflow ID={wid}...")
        r = s.patch(f"{N8N}/rest/workflows/{wid}", json=wf, timeout=10)
        print(f"  PATCH -> {r.status_code}")
        if r.status_code == 200:
            print("  ✅ Workflow atualizado!")
            r2 = s.patch(f"{N8N}/rest/workflows/{wid}", json={"active": True}, timeout=5)
            print(f"  Ativação -> {r2.status_code}")
        else:
            print(f"  ❌ {r.text[:300]}")
        break
```

---

# 🚐 BLOCO 19 — SIMULADOR IoT (simulador_iot.py)

```python
import requests
import time
import sys

URL_SERVIDOR = "http://127.0.0.1:5000/api/localizacao"
ID_MOTORISTA = 1

# Pontos de controle da rota da van (Arujá, SP)
pontos_controle = [
    {"latitude": -23.399500, "longitude": -46.320200},  # Centro - Início (Longe)
    {"latitude": -23.401800, "longitude": -46.321800},  # Av. Expedicionários (Entrou no raio)
    {"latitude": -23.404500, "longitude": -46.324200},  # Expedicionários/Dutra
    {"latitude": -23.405000, "longitude": -46.327200},  # Av. João Manoel
    {"latitude": -23.405500, "longitude": -46.328500}   # Casa de Pedro de Sousa Silva (Chegou!)
]

def gerar_rota_interpolada(pontos, total_passos=36):
    """Gera uma lista de coordenadas interpoladas linearmente para suavizar o movimento."""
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
            rota_final.append({"latitude": round(lat, 6), "longitude": round(lng, 6), "id_motorista": ID_MOTORISTA})
            
    rota_final.append({"latitude": pontos[-1]["latitude"], "longitude": pontos[-1]["longitude"], "id_motorista": ID_MOTORISTA})
    return rota_final

rota_van = gerar_rota_interpolada(pontos_controle, 36)

def modo_sleep(tempo_segundos=30):
    """Entra em modo de economia de energia quando o rastreamento está bloqueado."""
    print(f"\n[SLEEP MODE] Rastreamento fora de escala (bloqueado). Dormindo por {tempo_segundos}s para poupar bateria...")
    time.sleep(tempo_segundos)

def enviar_telemetria():
    print(f"Iniciando simulacao da rota da Van para o Motorista ID {ID_MOTORISTA}...")
    print(f"O trajeto contem {len(rota_van)} pontos de telemetria e levara aprox. 1.8 minutos para concluir.")
    indice = 0
    
    while indice < len(rota_van):
        ponto = rota_van[indice]
        try:
            print(f"\n[IOT] Enviando coordenadas ({indice+1}/{len(rota_van)}): Lat {ponto['latitude']}, Lng {ponto['longitude']}")
            resposta = requests.post(URL_SERVIDOR, json=ponto, timeout=5)
            
            if resposta.status_code == 200:
                print(f"[IOT] Sucesso. Resposta: {resposta.json()}")
                indice += 1
                time.sleep(3)
            elif resposta.status_code == 423:
                print(f"[IOT] Resposta do backend: {resposta.status_code} (Locked/Fora de Operacao).")
                modo_sleep()
            else:
                print(f"[IOT] Erro HTTP inesperado: {resposta.status_code}. Tentando novamente em 3 segundos.")
                time.sleep(3)
                
        except Exception as e:
            print(f"[IOT] Erro de conexao com o servidor: {e}. Tentando novamente em 5 segundos.")
            time.sleep(5)

    print("\nSimulacao de trajeto concluida com sucesso.")

if __name__ == "__main__":
    enviar_telemetria()
```

---

# 🧪 BLOCO 20 — SUÍTE DE TESTES (test_endpoints.py)

```python
import sys
import os
import unittest
import json
import time

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'backend'))

from app import app
from database import init_db, seed_db, get_db_connection

class TestAnteBackend(unittest.TestCase):
    
    def setUp(self):
        app.config['TESTING'] = True
        app.config['DEBUG'] = False
        self.client = app.test_client()
        init_db()
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM administradores;")
        cursor.execute("DELETE FROM motoristas;")
        cursor.execute("DELETE FROM alunos;")
        cursor.execute("DELETE FROM responsaveis;")
        cursor.execute("DELETE FROM canais_contato;")
        cursor.execute("DELETE FROM responsavel_aluno;")
        cursor.execute("DELETE FROM vinculos_transporte;")
        cursor.execute("DELETE FROM posicao_van;")
        cursor.execute("DELETE FROM historico_posicoes;")
        conn.commit()
        conn.close()
        seed_db()

    def test_01_localizacao_sucesso(self):
        """Testa o envio de coordenadas válidas da van."""
        payload = {"latitude": -23.570000, "longitude": -46.650000, "id_motorista": 1}
        res = self.client.post('/api/localizacao', json=payload)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()['status'], 'sucesso')

    def test_02_obter_posicao_e_historico(self):
        """Testa o resgate de posição atual e histórico de rotas."""
        self.client.post('/api/localizacao', json={"latitude": -23.560000, "longitude": -46.640000, "id_motorista": 1})
        res_pos = self.client.get('/api/posicao_van?id_motorista=1')
        self.assertEqual(res_pos.status_code, 200)
        data_pos = res_pos.get_json()
        self.assertEqual(data_pos['latitude'], -23.560000)
        res_hist = self.client.get('/api/historico?id_motorista=1')
        self.assertEqual(res_hist.status_code, 200)
        self.assertGreater(len(res_hist.get_json()), 0)

    def test_03_obter_alunos_distancia(self):
        """Testa a listagem de alunos e o cálculo da distância Haversine."""
        self.client.post('/api/localizacao', json={"latitude": -23.399500, "longitude": -46.320200, "id_motorista": 1})
        res = self.client.get('/api/alunos?id_motorista=1')
        self.assertEqual(res.status_code, 200)
        alunos = res.get_json()
        self.assertEqual(len(alunos), 2)
        self.assertEqual(alunos[0]['nome'], 'Pedro de Sousa Silva')
        self.assertIsNotNone(alunos[0]['distancia_km'])
        self.assertGreater(alunos[0]['distancia_km'], 1.0)

    def test_04_bloqueio_energia_iot_423(self):
        """Testa o bloqueio de telemetria (HTTP 423 Locked)."""
        res_block = self.client.post('/api/motoristas/bloquear', json={"id_motorista": 1, "bloqueado": True})
        self.assertEqual(res_block.status_code, 200)
        res_loc = self.client.post('/api/localizacao', json={"latitude": -23.570000, "longitude": -46.650000, "id_motorista": 1})
        self.assertEqual(res_loc.status_code, 423)
        res_unblock = self.client.post('/api/motoristas/bloquear', json={"id_motorista": 1, "bloqueado": False})
        self.assertEqual(res_unblock.status_code, 200)
        res_loc_ok = self.client.post('/api/localizacao', json={"latitude": -23.570000, "longitude": -46.650000, "id_motorista": 1})
        self.assertEqual(res_loc_ok.status_code, 200)

    def test_05_solicitar_e_confirmar_vinculo(self):
        """Testa a geração de token de vínculo e sua ativação."""
        res_sol = self.client.post('/api/vinculos/solicitar', json={"id_aluno": 1, "id_motorista": 1})
        self.assertEqual(res_sol.status_code, 200)
        token = res_sol.get_json()['token']
        self.assertTrue(len(token) > 0)
        res_conf = self.client.post('/api/vinculos/confirmar', json={"token": token})
        self.assertEqual(res_conf.status_code, 200)
        self.assertEqual(res_conf.get_json()['status'], 'confirmado')

    def test_06_resetar_status(self):
        """Testa a limpeza de histórico e reset do geofencing."""
        self.client.post('/api/localizacao', json={"latitude": -23.405500, "longitude": -46.328500, "id_motorista": 1})
        time.sleep(0.5)
        res_alunos = self.client.get('/api/alunos?id_motorista=1')
        self.assertEqual(res_alunos.get_json()[0]['status_aviso'], 1)
        res_reset = self.client.post('/api/resetar', json={"id_motorista": 1})
        self.assertEqual(res_reset.status_code, 200)
        res_alunos_pos = self.client.get('/api/alunos?id_motorista=1')
        self.assertEqual(res_alunos_pos.get_json()[0]['status_aviso'], 0)

    def test_07_admin_sessao_e_rbac(self):
        """Testa autenticação administrativa e RBAC."""
        res_crud = self.client.get('/admin/api/motoristas')
        self.assertEqual(res_crud.status_code, 401)
        res_login_fail = self.client.post('/admin/login', json={"usuario": "admin", "senha": "senha_errada"})
        self.assertEqual(res_login_fail.status_code, 401)
        res_login_ok = self.client.post('/admin/login', json={"usuario": "admin", "senha": "admin123"})
        self.assertEqual(res_login_ok.status_code, 200)
        res_crud_ok = self.client.get('/admin/api/motoristas')
        self.assertEqual(res_crud_ok.status_code, 200)

    def test_08_responsavel_sessao_e_rbac(self):
        """Testa autenticação de responsáveis e RBAC."""
        res = self.client.get('/api/responsavel/perfil')
        self.assertEqual(res.status_code, 401)
        res_fail = self.client.post('/api/responsavel/login', json={"email": "inexistente@email.com"})
        self.assertEqual(res_fail.status_code, 401)
        res_ok = self.client.post('/api/responsavel/login', json={"email": "henriquezk2020@gmail.com"})
        self.assertEqual(res_ok.status_code, 200)
        res_perf = self.client.get('/api/responsavel/perfil')
        self.assertEqual(res_perf.status_code, 200)
        data = res_perf.get_json()
        self.assertEqual(data['nome'], 'Henrique de Sousa Silva')
        self.assertEqual(len(data['filhos']), 1)
        self.assertEqual(data['filhos'][0]['nome'], 'Pedro de Sousa Silva')
        self.client.post('/api/responsavel/logout')
        res_post_logout = self.client.get('/api/responsavel/perfil')
        self.assertEqual(res_post_logout.status_code, 401)
        self.client.post('/admin/login', json={"usuario": "admin", "senha": "admin123"})
        res_forbidden = self.client.get('/api/responsavel/perfil')
        self.assertEqual(res_forbidden.status_code, 403)

    def test_09_responsavel_dados_e_atualizar(self):
        """Testa obtenção e modificação de contatos do responsável."""
        self.client.post('/api/responsavel/login', json={"email": "henriquezk2020@gmail.com"})
        res = self.client.get('/api/responsavel/dados')
        self.assertEqual(res.status_code, 200)
        dados = res.get_json()
        self.assertEqual(dados['nome'], 'Henrique de Sousa Silva')
        self.assertEqual(dados['telegram'], '6465208194')
        payload = {"nome": "Ana Oliveira Santos", "email": "ana.novo@responsavel.com", "telegram": "999999999", "whatsapp": "11988887777"}
        res_put = self.client.put('/api/responsavel/atualizar', json=payload)
        self.assertEqual(res_put.status_code, 200)
        res_verif = self.client.get('/api/responsavel/dados')
        dados_novos = res_verif.get_json()
        self.assertEqual(dados_novos['nome'], 'Ana Oliveira Santos')
        self.assertEqual(dados_novos['telegram'], '999999999')
        self.assertEqual(dados_novos['whatsapp'], '11988887777')

    def test_10_responsavel_alunos_vinculos_e_disponiveis(self):
        """Testa listagem de motoristas e status dos vínculos."""
        self.client.post('/api/responsavel/login', json={"email": "henriquezk2020@gmail.com"})
        res_motos = self.client.get('/api/motoristas/disponiveis')
        self.assertEqual(res_motos.status_code, 200)
        motos = res_motos.get_json()
        self.assertEqual(len(motos), 3)
        self.assertEqual(motos[0]['nome'], 'Carlos Alencar')
        res_vinc = self.client.get('/api/responsavel/alunos_vinculos')
        self.assertEqual(res_vinc.status_code, 200)
        vinculos = res_vinc.get_json()
        self.assertEqual(len(vinculos), 1)
        self.assertEqual(vinculos[0]['aluno_nome'], 'Pedro de Sousa Silva')
        self.assertEqual(vinculos[0]['status_vinculo'], 'confirmado')

    def test_11_telegram_webhook_reverso(self):
        """Testa o endpoint de recepção do Telegram."""
        payload = {
            "update_id": 1234567,
            "message": {
                "message_id": 99,
                "from": {"id": 6465208194, "first_name": "TestUser"},
                "chat": {"id": 6465208194, "type": "private"},
                "text": "onde esta a van?"
            }
        }
        res = self.client.post('/api/telegram/receber', json=payload)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()['status'], 'ok')

if __name__ == '__main__':
    unittest.main()
```

---

# 🔧 BLOCO 21 — CONFIGURAÇÃO DO N8N

## Como Instalar e Configurar o n8n

### 1. Instalação
O n8n é instalado como dependência Node.js do projeto (definido no `package.json`):
```bash
npm install
```

### 2. Inicialização do n8n
```bash
npx n8n start
```
O n8n estará acessível em `http://localhost:5678`.

### 3. Configuração Inicial (Owner Setup)
- Ao acessar pela primeira vez, o n8n pede a criação de uma conta de proprietário
- **E-mail usado:** `henriquezk2020@gmail.com`
- **Senha:** `123456`

### 4. Importação dos Workflows
Para importar os workflows no n8n:
1. Acesse `http://localhost:5678`
2. Vá em **Workflows → Importar de arquivo**
3. Importe os 3 JSONs da pasta `automation_n8n/`:
   - `chatbot_workflow.json` — Chatbot Cognitivo
   - `cron_workflow.json` — Regente Proativo (Escalas)
   - `geofencing_workflow.json` — Alertas de Geofencing
4. **Ative todos os workflows** (toggle ON)

### 5. Workflows e Webhooks Ativos

| Workflow | Webhook URL | Função |
|---|---|---|
| Chatbot Cognitivo | `POST /webhook/telegram-mensagem` | Recebe mensagens delegadas pelo Flask |
| Regente Proativo | Cron automático (06h, 09h, Dom 18h) | Gerencia escalas e feriados |
| Geofencing Alerts | `POST /webhook/alerta_van` | Recebe alertas do geofencing.py |

---

# 🤖 BLOCO 22 — CONFIGURAÇÃO DO CHATBOT TELEGRAM

## Como Configurar o Bot do Telegram

### 1. Criação do Bot
- Abra o Telegram e converse com o **@BotFather**
- Envie `/newbot` e siga as instruções
- **Token gerado:** `8215592047:AAGK_RM4PlWtjfyFHLzIh5ilIpas4PXRkkc`

### 2. Expor o Servidor Local (Ngrok)
O Telegram precisa de uma URL HTTPS pública para enviar webhooks. Usamos o Ngrok:
```bash
ngrok http 5000
```
- **URL gerada:** `https://casino-slinky-swore.ngrok-free.dev`

### 3. Registrar o Webhook no Telegram
```bash
python scripts_auxiliares/set_webhook.py https://casino-slinky-swore.ngrok-free.dev
```
Isso registra `https://casino-slinky-swore.ngrok-free.dev/api/telegram/receber` como o webhook do bot.

### 4. Fluxo de Mensagens
```
Usuário Telegram → API Telegram → Ngrok → Flask (/api/telegram/receber) → IA Local (TF-IDF)
                                                                           ↓
                                                        Intenção detectada? ─── ConsultarChegada → OSRM → Resposta direta
                                                                           ├── Saudacao → Resposta direta
                                                                           ├── CadastrarAluno → Resposta direta
                                                                           └── Outras → Delega ao n8n (webhook)
```

### 5. Identificadores Importantes
- **Bot Token:** `8215592047:AAGK_RM4PlWtjfyFHLzIh5ilIpas4PXRkkc`
- **Chat ID do Henrique:** `6465208194`
- **Ngrok URL:** `https://casino-slinky-swore.ngrok-free.dev`

---

# 🚀 BLOCO 23 — GUIA DE EXECUÇÃO COMPLETO

## Ordem de Inicialização

```bash
# 1. Instalar dependências Python
pip install -r requirements.txt

# 2. Instalar dependências Node.js (n8n)
npm install

# 3. Iniciar o n8n (em terminal separado)
npx n8n start

# 4. Iniciar o Ngrok (em terminal separado)
ngrok http 5000

# 5. Registrar webhook do Telegram (com a URL do ngrok)
python scripts_auxiliares/set_webhook.py <URL_NGROK>

# 6. Iniciar o servidor Flask (inicializa DB + treina IA)
python backend/app.py

# 7. (Opcional) Executar o simulador IoT
python simulador_iot.py

# 8. (Opcional) Rodar os testes
python scripts_auxiliares/test_endpoints.py
```

## URLs do Sistema

| Serviço | URL |
|---|---|
| Backend Flask | `http://localhost:5000` |
| n8n Dashboard | `http://localhost:5678` |
| Ngrok (HTTPS público) | `https://casino-slinky-swore.ngrok-free.dev` |
| Painel Admin | `http://localhost:5000/admin` |
| Área do Responsável | `http://localhost:5000/mapa` |
| Cadastro de Alunos | `http://localhost:5000/cadastro` |

## Credenciais de Teste

| Perfil | Credenciais |
|---|---|
| Admin | Usuário: `admin` / Senha: `admin123` |
| Responsável (Henrique) | E-mail: `henriquezk2020@gmail.com` |
| n8n Owner | E-mail: `henriquezk2020@gmail.com` / Senha: `123456` |

---

# FIM DO DOCUMENTO
