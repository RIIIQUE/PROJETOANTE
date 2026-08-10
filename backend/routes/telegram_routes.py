import os
import requests
import math
from flask import Blueprint, request, jsonify
from dotenv import load_dotenv
from database import get_db_connection

telegram_bp = Blueprint('telegram', __name__)

# Carrega variáveis de ambiente do arquivo .env
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '.env'))

TOKEN = os.environ.get('TELEGRAM_TOKEN')
API_URL = f"https://api.telegram.org/bot{TOKEN}" if TOKEN else ""
NGROK_URL = os.environ.get('NGROK_URL') or 'http://localhost:5000'
if NGROK_URL.endswith('/'):
    NGROK_URL = NGROK_URL[:-1]
N8N_URL = os.environ.get('N8N_URL') or 'http://localhost:5678'

# ── URLs do n8n ──────────────────────────────────────────────────────────────
N8N_TELEGRAM_WEBHOOK_URL_PROD = f"{N8N_URL}/webhook/telegram-mensagem"
N8N_TELEGRAM_WEBHOOK_URL_TEST = f"{N8N_URL}/webhook-test/telegram-mensagem"


@telegram_bp.route('/api/telegram/receber', methods=['POST'])
def receber_telegram():
    """Recebe mensagens do Telegram e encaminha diretamente para o n8n,
    que orquestrará todo o fluxo conversacional de ponta a ponta.
    
    Flask agora atua apenas como receptor e proxy para o n8n, processando
    a delegação em background para evitar timeouts e duplicatas do Telegram.
    """
    import threading
    dados = request.get_json() or {}
    
    if 'message' not in dados or 'text' not in dados.get('message', {}):
        return jsonify({"status": "ok"}), 200
    
    chat_id = dados['message']['chat']['id']
    texto = dados['message']['text']
    from_name = dados['message'].get('from', {}).get('first_name', 'Usuario')
    
    print(f"[TELEGRAM-PROXY] Mensagem recebida: '{texto}' de {from_name} (chat_id={chat_id})")
    
    # Encaminha o payload recebido do Telegram diretamente ao n8n
    payload_para_n8n = {
        "update_id": dados.get("update_id", 0),
        "message": {
            "text": texto,
            "chat": {"id": chat_id},
            "from": {"first_name": from_name}
        }
    }
    
    def delegar_n8n_background():
        n8n_ok = False
        for label, url in [("prod", N8N_TELEGRAM_WEBHOOK_URL_PROD), ("test", N8N_TELEGRAM_WEBHOOK_URL_TEST)]:
            try:
                print(f"[TELEGRAM-PROXY] Delegando ao n8n {label} em background...")
                r = requests.post(url, json=payload_para_n8n, timeout=25)
                if r.status_code == 200:
                    print(f"[TELEGRAM-PROXY] Sucesso no n8n {label}.")
                    n8n_ok = True
                    break
                print(f"[TELEGRAM-PROXY] n8n {label} retornou {r.status_code}.")
            except requests.exceptions.RequestException as e:
                print(f"[TELEGRAM-PROXY] Erro ou timeout no n8n {label}: {e}")
                
        if not n8n_ok:
            # Fallback local: Se o n8n estiver fora do ar, responde diretamente usando o processamento NLP local do Flask!
            print("[TELEGRAM-PROXY] n8n offline ou inacessível. Ativando fallback local NLP...")
            try:
                from ia_engine import ia_ante
                intencao = ia_ante.predizer(texto)
                print(f"[TELEGRAM-PROXY] NLP Local Classificou: '{texto}' -> '{intencao}'")
                
                resposta = "Desculpe, não entendi. Tente perguntar 'onde esta a van?' ou peça 'ajuda'."
                
                if intencao == "localizacao":
                    conn = get_db_connection()
                    cursor = conn.cursor()
                    cursor.execute("SELECT latitude, longitude, timestamp FROM posicao_van WHERE id = 1;")
                    van = cursor.fetchone()
                    
                    cursor.execute(
                        """
                        SELECT a.nome, a.lat_casa, a.lng_casa, m.nome as motorista_nome, m.placa_van
                        FROM canais_contato cc
                        JOIN responsavel_aluno ra ON cc.id_responsavel = ra.id_responsavel
                        JOIN alunos a ON ra.id_aluno = a.id
                        LEFT JOIN motoristas m ON a.id_motorista_atual = m.id
                        WHERE cc.identificador = ?;
                        """,
                        (str(chat_id),)
                    )
                    responsavel_info = cursor.fetchone()
                    conn.close()
                    
                    if van and responsavel_info:
                        from geofencing import haversine
                        dist = haversine(van["latitude"], van["longitude"], responsavel_info["lat_casa"], responsavel_info["lng_casa"])
                        tempo_min = math.ceil((dist * 1.3) / 10.0 * 60.0) if dist else 0  # 10m/s = 36km/h
                        
                        resposta = (
                            f"📍 <b>Rastreamento da Van</b>\n\n"
                            f"Olá! O veículo de <b>{responsavel_info['motorista_nome']}</b> (Placa: <code>{responsavel_info['placa_van'] or 'Sem Placa'}</code>) está a caminho de sua residência para buscar/deixar <b>{responsavel_info['nome']}</b>.\n\n"
                            f"Distância estimada: <b>{round(dist, 1)} km</b>\n"
                            f"Tempo de chegada: ~<b>{tempo_min} min</b>."
                        )
                    elif van:
                        resposta = f"🚐 A van está operando nas coordenadas: ({van['latitude']}, {van['longitude']})."
                    else:
                        resposta = "🚐 A van não iniciou o rastreamento ou está fora de operação no momento."
                        
                elif intencao == "ajuda":
                    resposta = (
                        "💡 <b>Central de Ajuda ANTE</b>\n\n"
                        "Você pode me perguntar as seguintes coisas:\n"
                        "• <i>'Onde está a van?'</i> ou <i>'Rastrear veículo'</i>\n"
                        "• <i>'Quais são os meus dados?'</i>\n"
                        "• <i>'Estou com problemas'</i>"
                    )
                elif intencao == "problemas":
                    resposta = "⚠️ Recebemos seu alerta de problema. Se necessário, entre em contato direto com o motorista pelo telefone cadastrado na Área do Responsável."
                
                requests.post(
                    API_URL + "/sendMessage",
                    json={
                        "chat_id": chat_id,
                        "text": resposta,
                        "parse_mode": "HTML",
                        "reply_markup": {
                            "inline_keyboard": [[
                                {"text": "Ver no Mapa 🗺️", "url": f"{NGROK_URL}/mapa"}
                            ]]
                        }
                    },
                    timeout=10
                )
                print(f"[TELEGRAM-PROXY] Resposta de fallback enviada com sucesso para chat_id {chat_id}.")
            except Exception as e_fallback:
                print(f"[TELEGRAM-PROXY ERRO] Falha no fallback local: {e_fallback}")

    # Dispara a delegação em segundo plano e responde imediatamente ao Telegram
    threading.Thread(target=delegar_n8n_background, daemon=True).start()
    return jsonify({"status": "ok"}), 200
