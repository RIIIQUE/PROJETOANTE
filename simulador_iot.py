import requests
import time
import sys

URL_SERVIDOR = "http://127.0.0.1:5000/api/localizacao"
ID_MOTORISTA = 1  # ID do motorista associado ao dispositivo IoT

# Pontos de controle da rota original da van indo em direção à casa do aluno (Arujá, SP)
pontos_controle = [
    {"latitude": -23.399500, "longitude": -46.320200},  # Centro - Início (Longe: Aprox 1.08 km)
    {"latitude": -23.401800, "longitude": -46.321800},  # Av. Expedicionários (Entrou no raio: Aprox 0.80 km -> Dispara Alerta)
    {"latitude": -23.404500, "longitude": -46.324200},  # Expedicionários/Dutra (Aprox 0.45 km)
    {"latitude": -23.405000, "longitude": -46.327200},  # Av. João Manoel (Aprox 0.14 km)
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
            
    # Adiciona o ponto de destino exato no final
    rota_final.append({"latitude": pontos[-1]["latitude"], "longitude": pontos[-1]["longitude"], "id_motorista": ID_MOTORISTA})
    return rota_final

# Gera 36 trechos intermediários. Com 3 segundos de intervalo entre envios,
# o trajeto completo levará exatamente 108 segundos (aprox. 1.8 minutos)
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
                time.sleep(3)  # Envia telemetria a cada 3 segundos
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
