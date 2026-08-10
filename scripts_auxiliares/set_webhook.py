import os
import sys
import requests
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.env'))

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
API_URL = f"https://api.telegram.org/bot{TOKEN}" if TOKEN else ""

def main():
    if len(sys.argv) > 1:
        ngrok_url = sys.argv[1].strip()
    else:
        print("--- CONFIGURAÇÃO DE WEBHOOK REVERSO DO TELEGRAM ---")
        ngrok_url = input("Digite a URL do seu Ngrok (ex: https://xxx.ngrok-free.app): ").strip()

    if not ngrok_url:
        print("URL do Ngrok vazia. Operação cancelada.")
        return

    # Garante que a URL não termine com barra e tenha o caminho completo do endpoint do Flask
    if ngrok_url.endswith("/"):
        ngrok_url = ngrok_url[:-1]
    
    if not ngrok_url.endswith("/api/telegram/receber"):
        webhook_url = f"{ngrok_url}/api/telegram/receber"
    else:
        webhook_url = ngrok_url

    print(f"\n[Telegram] Registrando webhook para: {webhook_url}...")
    
    try:
        # Chama a API do Telegram para registrar o Webhook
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
