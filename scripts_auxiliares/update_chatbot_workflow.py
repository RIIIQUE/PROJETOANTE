"""
Atualiza o workflow ANTE-Chatbot no n8n usando login de sessão.
"""
import requests
import json

N8N = "http://127.0.0.1:5678"
s = requests.Session()

import os

N8N_USER_EMAIL = os.environ.get("N8N_USER_EMAIL", "admin@exemplo.com")
N8N_USER_PASSWORD = os.environ.get("N8N_USER_PASSWORD", "admin123")

# Tenta fazer login com credenciais padrão do n8n
login_combos = [
    {"email": N8N_USER_EMAIL, "password": N8N_USER_PASSWORD},
    {"email": "admin@admin.com", "password": "admin"},
    {"email": "admin@exemplo.com", "password": "123456"},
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

# Lista workflows
r = s.get(f"{N8N}/rest/workflows", timeout=5)
print(f"\nWorkflows: {r.status_code}")
data = r.json()
workflows = data.get("data", data)
if isinstance(workflows, list):
    for w in workflows:
        print(f"  ID={w['id']} | {w['name']}")

# Carrega e atualiza o workflow do chatbot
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
            # Ativa o workflow
            r2 = s.patch(f"{N8N}/rest/workflows/{wid}", json={"active": True}, timeout=5)
            print(f"  Ativação -> {r2.status_code}")
        else:
            print(f"  ❌ {r.text[:300]}")
        break
