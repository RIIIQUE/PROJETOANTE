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
