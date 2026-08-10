import math
import threading
import requests
import json
import os
from dotenv import load_dotenv
from database import get_db_connection
from services.google_maps_service import calcular_rota_google, calcular_distancias_batch

# Carrega as variaveis de ambiente do arquivo .env
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.env'))

# ─── CONFIG ─────────────────────────────────────────────────────────────────────
N8N_URL = os.environ.get('N8N_URL') or 'http://localhost:5678'
N8N_WEBHOOK_URL = f"{N8N_URL}/webhook/alerta_van"
TELEGRAM_TOKEN = os.environ.get('TELEGRAM_TOKEN')
TELEGRAM_API = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage" if TELEGRAM_TOKEN else ""
NGROK_URL = os.environ.get('NGROK_URL') or 'http://localhost:5000'
if NGROK_URL.endswith('/'):
    NGROK_URL = NGROK_URL[:-1]

# Limiar em segundos (5 minutos de viagem real pelas ruas)
LIMIAR_SEGUNDOS = 300

# ─── LOCK ANTI-DUPLICATAS ───────────────────────────────────────────────────────
# Impede que duas threads concorrentes processem o mesmo aluno simultaneamente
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

    # O lock é adquirido ANTES de qualquer leitura do banco, impedindo race conditions
    with _geofencing_lock:
        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            # Busca TODOS os alunos do motorista (incluindo já avisados)
            # para poder resetar a trava quando a van se afastar
            cursor.execute(
                "SELECT id, nome, lat_casa, lng_casa, status_aviso "
                "FROM alunos WHERE id_motorista_atual = ?;",
                (id_motorista,)
            )
            alunos = cursor.fetchall()

            if not alunos:
                print(f"[GEOFENCING] Nenhum aluno vinculado ao motorista {id_motorista}.")
                return

            # Prepara a lista para a chamada batch do Distance Matrix
            lista_alunos = [
                {"id": a["id"], "nome": a["nome"], "lat_casa": a["lat_casa"], "lng_casa": a["lng_casa"]}
                for a in alunos
            ]

            # Chamada batch: 1 request para todos os alunos (Google Distance Matrix API)
            resultados_batch = calcular_distancias_batch(van_lat, van_lng, lista_alunos)

            for aluno in alunos:
                aluno_id      = aluno["id"]
                aluno_nome    = aluno["nome"]
                lat_casa      = aluno["lat_casa"]
                lng_casa      = aluno["lng_casa"]
                status_aviso  = aluno["status_aviso"]

                # --- Busca resultado do batch ---
                res = resultados_batch.get(aluno_id)

                if not res or res["status"] != "success":
                    print(f"[GEOFENCING] [ERRO] Google Maps falhou para {aluno_nome}. Pulando.")
                    continue

                duration      = res["duration"]   # segundos
                distance      = res["distance"]   # metros
                fonte         = res.get("fonte", "google")

                # --- Algoritmo EWMA (Media Movel Exponencial Ponderada) para estimativa de ETA ---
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
                
                # Salva no banco o valor calculado do EWMA
                cursor.execute(
                    "INSERT INTO historico_etas (id_aluno, duracao_segundos) VALUES (?, ?);",
                    (aluno_id, duration_suavizada)
                )
                conn.commit()

                distancia_km  = round(distance / 1000.0, 1)
                tempo_minutos = math.ceil(duration_suavizada / 60.0)

                print(f"[GEOFENCING] [STATUS] {aluno_nome}: {distancia_km} km | {tempo_minutos} min (EWMA={usou_ewma}) | aviso={status_aviso} | fonte={fonte}")

                # --- CASO 1: Dentro do raio E ainda nao avisado -> DISPARA ---
                if duration_suavizada < LIMIAR_SEGUNDOS and not status_aviso:
                    print(f"[TRIGGER] [AVISO] {aluno_nome} - dentro de {tempo_minutos} min (suavizado)! Enviando alerta...")

                    # Trava ANTES de enviar para garantir atomicidade
                    cursor.execute(
                        "UPDATE alunos SET status_aviso = 1 WHERE id = ?;",
                        (aluno_id,)
                    )
                    conn.commit()

                    # Busca canais de contato do responsável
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

                    # Monta a mensagem formatada com km e minutos reais
                    mensagem = _formatar_mensagem_alerta(aluno_nome, distancia_km, tempo_minutos, usando_ewma=usou_ewma)
                    
                    keyboard = {
                        "inline_keyboard": [[
                            {"text": "Clique aqui 🗺️", "url": f"{NGROK_URL}/mapa"}
                        ]]
                    }

                    # --- Dispara webhook para o n8n (canal secundario / log) ---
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
                    # Carrega a config para verificar integracao_externa
                    try:
                        config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "central_config.json")
                        if os.path.exists(config_path):
                            with open(config_path, "r") as f_cfg:
                                config_data = json.load(f_cfg)
                        else:
                            config_data = {"integracao_externa": True}
                    except Exception:
                        config_data = {"integracao_externa": True}

                    if config_data.get("integracao_externa", True):
                        # 1. Envia para o webhook do n8n (caso o n8n esteja ativo)
                        try:
                            r = requests.post(N8N_WEBHOOK_URL, json=payload, timeout=5)
                            print(f"[N8N] Webhook enviado. Status: {r.status_code}")
                        except Exception as e:
                            print(f"[N8N Erro] {e}")

                        # 2. Envia direto para o Telegram dos pais (garantia de funcionamento)
                        import sys
                        is_testing = 'unittest' in sys.modules or os.environ.get('FLASK_ENV') == 'testing'
                        if TELEGRAM_API and not is_testing:
                            for c in canais:
                                if c["tipo_canal"] == "telegram":
                                    chat_id = c["identificador"]
                                    try:
                                        tg_payload = {
                                            "chat_id": chat_id,
                                            "text": mensagem,
                                            "parse_mode": "HTML",
                                            "reply_markup": keyboard
                                        }
                                        res_tg = requests.post(TELEGRAM_API, json=tg_payload, timeout=5)
                                        print(f"[TELEGRAM] Alerta enviado diretamente para chat_id {chat_id}. Status: {res_tg.status_code}")
                                    except Exception as e_tg:
                                        print(f"[TELEGRAM Erro] Falha ao enviar direto: {e_tg}")
                        elif is_testing:
                            print(f"[TELEGRAM MOCK] Modo teste ativo. Ignorando envio real para chat_id.")
                    else:
                        print(f"[N8N MOCK] Integracao externa desativada. Alerta simulado para {aluno_nome}: {distancia_km} km | {tempo_minutos} min")

                # --- CASO 2: Dentro do raio MAS ja avisado -> DEBOUNCE (ignora) ---
                elif duration_suavizada < LIMIAR_SEGUNDOS and status_aviso:
                    print(f"[DEBOUNCE] [INFO] {aluno_nome} - ja notificado. Ignorando duplicata.")

                # --- CASO 3: Fora do raio E avisado -> RESETA trava para proxima viagem ---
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
