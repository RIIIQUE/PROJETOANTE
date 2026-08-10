"""
Serviço centralizado de integração com Google Maps Platform.
Substitui o OSRM e Nominatim por APIs oficiais do Google:
  - Directions API: cálculo de rota individual (van → aluno)
  - Distance Matrix API: cálculo batch de ETA (van → N alunos)
  - Geocoding API: conversão endereço ↔ coordenadas

Mantém fallback para OSRM em caso de falha da API Google.
"""

import os
import googlemaps
from dotenv import load_dotenv

# Carrega variáveis de ambiente
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '.env'))

GOOGLE_MAPS_KEY = os.environ.get('GOOGLE_MAPS_BACKEND_KEY') or os.environ.get('GOOGLE_MAPS_API_KEY', '')
gmaps = None
if GOOGLE_MAPS_KEY and not GOOGLE_MAPS_KEY.startswith("sua_chave"):
    try:
        gmaps = googlemaps.Client(key=GOOGLE_MAPS_KEY)
    except Exception as e:
        print(f"[GOOGLE MAPS] Aviso: Chave invalida ({e}). Fallback OSRM ativado.")
        gmaps = None

# ─── FALLBACK OSRM (resiliência) ────────────────────────────────────────────
import requests

def _calcular_rota_osrm_fallback(lat_van, lng_van, lat_aluno, lng_aluno):
    """Fallback usando OSRM público ou estimativa Haversine local para máxima estabilidade."""
    import math
    
    # Cálculo geométrico local (Haversine) para caso o OSRM falhe ou demore
    try:
        R = 6371000.0  # Raio da Terra em metros
        phi1 = math.radians(lat_van)
        phi2 = math.radians(lat_aluno)
        delta_phi = math.radians(lat_aluno - lat_van)
        delta_lambda = math.radians(lng_aluno - lng_van)
        
        a = math.sin(delta_phi / 2.0) ** 2 + \
            math.cos(phi1) * math.cos(phi2) * \
            math.sin(delta_lambda / 2.0) ** 2
        c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
        dist_metros = R * c
        
        # Fator de desvio de ruas (circuity factor) ~1.3
        dist_driving = dist_metros * 1.3
        # Velocidade média urbana da van escolar (36 km/h = 10 m/s)
        duracao_segundos = dist_driving / 10.0
        
        local_est = {
            "status": "success",
            "duration": duracao_segundos,
            "distance": dist_driving,
            "fonte": "local_haversine_fallback"
        }
    except Exception as e:
        local_est = {"status": "error", "duration": 0.0, "distance": 0.0, "fonte": "none"}

    # Tenta OSRM com timeout bem baixo (1.5 segundos) para não travar a simulação
    url = f"http://router.project-osrm.org/route/v1/driving/{lng_van},{lat_van};{lng_aluno},{lat_aluno}?overview=false"
    try:
        response = requests.get(url, timeout=1.5)
        if response.status_code == 200:
            data = response.json()
            if data.get("code") == "Ok" and data.get("routes"):
                route = data["routes"][0]
                # Evita durações nulas ou negativas
                dur = route.get("duration", 0.0)
                dist = route.get("distance", 0.0)
                if dur > 0 and dist > 0:
                    return {
                        "status": "success",
                        "duration": dur,
                        "distance": dist,
                        "fonte": "osrm_fallback"
                    }
    except Exception as e:
        pass
        
    return local_est


# ─── GOOGLE DIRECTIONS API (rota individual) ────────────────────────────────

def calcular_rota_google(lat_van, lng_van, lat_aluno, lng_aluno):
    """
    Calcula a rota viária real entre a van e a casa do aluno usando Google Directions API.
    
    Retorna dicionário compatível com o formato antigo do OSRM:
        - status: 'success' ou 'error'
        - duration: tempo em segundos
        - distance: distância em metros
        - fonte: 'google_directions' ou 'osrm_fallback'
    """
    if not gmaps:
        print("[GOOGLE MAPS] Chave nao configurada. Usando fallback OSRM.")
        return _calcular_rota_osrm_fallback(lat_van, lng_van, lat_aluno, lng_aluno)
    
    try:
        result = gmaps.directions(
            origin=(lat_van, lng_van),
            destination=(lat_aluno, lng_aluno),
            mode="driving",
            departure_time="now"
        )
        
        if result and len(result) > 0:
            leg = result[0]["legs"][0]
            return {
                "status": "success",
                "duration": leg["duration"].get("value", 0.0),        # segundos
                "distance": leg["distance"].get("value", 0.0),        # metros
                "fonte": "google_directions"
            }
        
        print("[GOOGLE DIRECTIONS] Nenhuma rota encontrada. Usando fallback OSRM.")
        return _calcular_rota_osrm_fallback(lat_van, lng_van, lat_aluno, lng_aluno)
        
    except googlemaps.exceptions.ApiError as e:
        print(f"[GOOGLE DIRECTIONS] Erro de API: {e}. Usando fallback OSRM.")
        return _calcular_rota_osrm_fallback(lat_van, lng_van, lat_aluno, lng_aluno)
    except Exception as e:
        print(f"[GOOGLE DIRECTIONS] Erro inesperado: {e}. Usando fallback OSRM.")
        return _calcular_rota_osrm_fallback(lat_van, lng_van, lat_aluno, lng_aluno)


# ─── GOOGLE DISTANCE MATRIX API (batch: van → N alunos) ─────────────────────

def calcular_distancias_batch(lat_van, lng_van, lista_alunos):
    """
    Calcula distância e tempo de viagem entre a van e TODOS os alunos de uma vez.
    
    Parâmetros:
        lat_van, lng_van: coordenadas atuais da van
        lista_alunos: lista de dicts com keys 'id', 'nome', 'lat_casa', 'lng_casa'
    
    Retorna:
        dict com id_aluno como chave: {
            id_aluno: {
                "status": "success" | "error",
                "duration": float (segundos),
                "distance": float (metros),
                "fonte": "google_distance_matrix"
            }
        }
    """
    if not gmaps or not lista_alunos:
        # Fallback: calcular individualmente via OSRM
        resultados = {}
        for aluno in lista_alunos:
            res = _calcular_rota_osrm_fallback(lat_van, lng_van, aluno['lat_casa'], aluno['lng_casa'])
            resultados[aluno['id']] = res
        return resultados
    
    try:
        origin = (lat_van, lng_van)
        destinations = [(a['lat_casa'], a['lng_casa']) for a in lista_alunos]
        
        result = gmaps.distance_matrix(
            origins=[origin],
            destinations=destinations,
            mode="driving",
            departure_time="now"
        )
        
        resultados = {}
        
        if result and result.get("rows"):
            elements = result["rows"][0].get("elements", [])
            
            for i, aluno in enumerate(lista_alunos):
                if i < len(elements):
                    elem = elements[i]
                    if elem.get("status") == "OK":
                        resultados[aluno['id']] = {
                            "status": "success",
                            "duration": elem["duration"].get("value", 0.0),
                            "distance": elem["distance"].get("value", 0.0),
                            "fonte": "google_distance_matrix"
                        }
                    else:
                        print(f"[DISTANCE MATRIX] Status '{elem.get('status')}' para {aluno['nome']}. Usando fallback.")
                        resultados[aluno['id']] = _calcular_rota_osrm_fallback(
                            lat_van, lng_van, aluno['lat_casa'], aluno['lng_casa']
                        )
                else:
                    resultados[aluno['id']] = _calcular_rota_osrm_fallback(
                        lat_van, lng_van, aluno['lat_casa'], aluno['lng_casa']
                    )
        
        return resultados
        
    except Exception as e:
        print(f"[DISTANCE MATRIX] Erro: {e}. Usando fallback OSRM individual.")
        resultados = {}
        for aluno in lista_alunos:
            res = _calcular_rota_osrm_fallback(lat_van, lng_van, aluno['lat_casa'], aluno['lng_casa'])
            resultados[aluno['id']] = res
        return resultados


# ─── GOOGLE GEOCODING API ───────────────────────────────────────────────────

def geocodificar_endereco(endereco, regiao="br"):
    """
    Converte um endereço de texto em coordenadas lat/lng usando Google Geocoding API.
    
    Retorna:
        {
            "status": "success" | "error",
            "resultados": [
                {
                    "lat": float,
                    "lng": float,
                    "endereco_completo": str,
                    "tipo": str
                }
            ],
            "melhor": { "lat": ..., "lng": ..., "endereco_completo": ... }
        }
    """
    if not gmaps:
        print("[GOOGLE GEOCODING] Chave nao configurada.")
        return {"status": "error", "erro": "Chave Google Maps nao configurada.", "resultados": []}
    
    try:
        # Adiciona contexto geográfico para melhorar a precisão
        busca = f"{endereco}, Arujá, São Paulo, Brasil"
        
        results = gmaps.geocode(
            busca,
            region=regiao,
            language="pt-BR"
        )
        
        if not results:
            # Tenta sem o contexto de Arujá (busca mais ampla)
            results = gmaps.geocode(
                f"{endereco}, São Paulo, Brasil",
                region=regiao,
                language="pt-BR"
            )
        
        if not results:
            return {
                "status": "error",
                "erro": "Endereco nao encontrado. Tente ser mais especifico.",
                "resultados": []
            }
        
        opcoes = []
        for res in results[:5]:  # Limita a 5 resultados
            location = res["geometry"]["location"]
            opcoes.append({
                "lat": location["lat"],
                "lng": location["lng"],
                "endereco_completo": res.get("formatted_address", endereco),
                "tipo": res.get("types", ["unknown"])[0]
            })
        
        return {
            "status": "success",
            "resultados": opcoes,
            "melhor": opcoes[0]
        }
        
    except googlemaps.exceptions.ApiError as e:
        print(f"[GOOGLE GEOCODING] Erro de API: {e}")
        return {"status": "error", "erro": f"Erro na API Google: {e}", "resultados": []}
    except Exception as e:
        print(f"[GOOGLE GEOCODING] Erro inesperado: {e}")
        return {"status": "error", "erro": f"Erro ao geocodificar: {e}", "resultados": []}


# ─── GOOGLE GEOCODING REVERSO ───────────────────────────────────────────────

def geocodificar_reverso(lat, lng):
    """
    Converte coordenadas lat/lng em um endereço legível usando Google Geocoding API.
    
    Retorna:
        {
            "status": "success" | "error",
            "endereco": str
        }
    """
    if not gmaps:
        return {"status": "error", "endereco": "Chave nao configurada."}
    
    try:
        results = gmaps.reverse_geocode((lat, lng), language="pt-BR")
        if results:
            return {
                "status": "success",
                "endereco": results[0].get("formatted_address", f"{lat}, {lng}")
            }
        return {"status": "error", "endereco": f"{lat}, {lng}"}
    except Exception as e:
        print(f"[GEOCODING REVERSO] Erro: {e}")
        return {"status": "error", "endereco": f"{lat}, {lng}"}

def obter_caminho_ruas(lat_start, lng_start, lat_end, lng_end):
    """Obtém a lista de coordenadas da rua entre dois pontos geográficos.
    Usa Google Directions API (se configurado) ou OSRM Fallback.
    """
    # 1. Tenta Google Directions API
    if gmaps:
        try:
            result = gmaps.directions(
                origin=(lat_start, lng_start),
                destination=(lat_end, lng_end),
                mode="driving"
            )
            if result and len(result) > 0:
                points_str = result[0].get("overview_polyline", {}).get("points", "")
                if points_str:
                    decoded = googlemaps.convert.decode_polyline(points_str)
                    return [{"latitude": pt["lat"], "longitude": pt["lng"]} for pt in decoded]
        except Exception as e:
            print(f"[GOOGLE DIRECTIONS PATH] Erro: {e}")

    # 2. Fallback: OSRM público (obtem geometria de rua real)
    url = f"http://router.project-osrm.org/route/v1/driving/{lng_start},{lat_start};{lng_end},{lat_end}?overview=full&geometries=geojson"
    try:
        response = requests.get(url, timeout=3)
        if response.status_code == 200:
            data = response.json()
            if data.get("code") == "Ok" and data.get("routes"):
                geom = data["routes"][0].get("geometry", {})
                coords = geom.get("coordinates", [])
                if coords:
                    # OSRM retorna [longitude, latitude]
                    return [{"latitude": pt[1], "longitude": pt[0]} for pt in coords]
    except Exception as e:
        print(f"[OSRM PATH] Erro: {e}")

    # 3. Se tudo falhar, retorna os dois pontos em linha reta
    return [
        {"latitude": lat_start, "longitude": lng_start},
        {"latitude": lat_end, "longitude": lng_end}
    ]
