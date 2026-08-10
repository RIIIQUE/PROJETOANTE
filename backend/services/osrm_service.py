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
