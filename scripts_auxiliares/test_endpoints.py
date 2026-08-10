import sys
import os
import unittest
import json
import time

# Permite importar do backend
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'backend'))

from app import app
from database import init_db, seed_db, get_db_connection

class TestAnteBackend(unittest.TestCase):
    
    def setUp(self):
        """Executa antes de cada teste. Configura o app para modo de teste e reinicia o banco de dados."""
        app.config['TESTING'] = True
        app.config['DEBUG'] = False
        self.client = app.test_client()
        
        # Reinicia e popula o banco de dados de teste
        init_db()
        # Limpa dados anteriores para garantir isolamento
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

        # Inicia mock para evitar chamadas reais à API do Google Distance Matrix
        from unittest.mock import patch
        self.patcher_batch = patch('geofencing.calcular_distancias_batch')
        self.mock_batch = self.patcher_batch.start()
        
        # Retorno padrão mockado: Pedro (id 1) está perto (< 300s), Lucas (id 2) está longe (> 300s)
        self.mock_batch.return_value = {
            1: {
                "status": "success",
                "duration": 50,  # 50 segundos (dentro de 300s do geofencing)
                "distance": 100, # 100 metros
                "fonte": "mocked_google_distance_matrix"
            },
            2: {
                "status": "success",
                "duration": 600, # 600 segundos (fora do raio de aviso)
                "distance": 5000,
                "fonte": "mocked_google_distance_matrix"
            }
        }

    def tearDown(self):
        """Finaliza e desfaz os patches de mock."""
        self.patcher_batch.stop()

    def test_01_localizacao_sucesso(self):
        """Testa o envio de coordenadas válidas da van."""
        payload = {
            "latitude": -23.570000,
            "longitude": -46.650000,
            "id_motorista": 1
        }
        res = self.client.post('/api/localizacao', json=payload)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()['status'], 'sucesso')

    def test_02_obter_posicao_e_historico(self):
        """Testa o resgate de posição atual e histórico de rotas."""
        # Envia localização
        self.client.post('/api/localizacao', json={
            "latitude": -23.560000,
            "longitude": -46.640000,
            "id_motorista": 1
        })
        
        # Consulta atual
        res_pos = self.client.get('/api/posicao_van?id_motorista=1')
        self.assertEqual(res_pos.status_code, 200)
        data_pos = res_pos.get_json()
        self.assertEqual(data_pos['latitude'], -23.560000)
        
        # Consulta histórico
        res_hist = self.client.get('/api/historico?id_motorista=1')
        self.assertEqual(res_hist.status_code, 200)
        self.assertGreater(len(res_hist.get_json()), 0)

    def test_03_obter_alunos_distancia(self):
        """Testa a listagem de alunos e o cálculo da distância Haversine em tempo real."""
        # Envia posição longe do aluno Pedro de Sousa Silva (-23.4055, -46.3285)
        self.client.post('/api/localizacao', json={
            "latitude": -23.399500,
            "longitude": -46.320200,
            "id_motorista": 1
        })
        
        res = self.client.get('/api/alunos?id_motorista=1')
        self.assertEqual(res.status_code, 200)
        alunos = res.get_json()
        self.assertEqual(len(alunos), 2)  # Pedro e Lucas
        self.assertEqual(alunos[0]['nome'], 'Pedro de Sousa Silva')
        self.assertIsNotNone(alunos[0]['distancia_km'])
        self.assertGreater(alunos[0]['distancia_km'], 1.0) # Esperado ~1.08km

    def test_04_bloqueio_energia_iot_423(self):
        """Testa o bloqueio de telemetria por horário de escala (Retorno 423 Locked)."""
        # Bloqueia rastreamento para o motorista 1
        res_block = self.client.post('/api/motoristas/bloquear', json={
            "id_motorista": 1,
            "bloqueado": True
        })
        self.assertEqual(res_block.status_code, 200)
        
        # Tenta enviar localização
        res_loc = self.client.post('/api/localizacao', json={
            "latitude": -23.570000,
            "longitude": -46.650000,
            "id_motorista": 1
        })
        self.assertEqual(res_loc.status_code, 423) # HTTP Locked/Fora de Operação

        # Desbloqueia rastreamento
        res_unblock = self.client.post('/api/motoristas/bloquear', json={
            "id_motorista": 1,
            "bloqueado": False
        })
        self.assertEqual(res_unblock.status_code, 200)
        
        # Envia localização novamente
        res_loc_ok = self.client.post('/api/localizacao', json={
            "latitude": -23.570000,
            "longitude": -46.650000,
            "id_motorista": 1
        })
        self.assertEqual(res_loc_ok.status_code, 200)

    def test_05_solicitar_e_confirmar_vinculo(self):
        """Testa a geração de token de vínculo e sua posterior ativação."""
        # Solicita vínculo entre Aluno ID 1 e Motorista ID 1
        res_sol = self.client.post('/api/vinculos/solicitar', json={
            "id_aluno": 1,
            "id_motorista": 1
        })
        self.assertEqual(res_sol.status_code, 200)
        token = res_sol.get_json()['token']
        self.assertTrue(len(token) > 0)
        
        # Confirma vínculo usando o token gerado
        res_conf = self.client.post('/api/vinculos/confirmar', json={
            "token": token
        })
        self.assertEqual(res_conf.status_code, 200)
        self.assertEqual(res_conf.get_json()['status'], 'confirmado')

    def test_06_resetar_status(self):
        """Testa a limpeza de histórico e reset do geofencing (status_aviso para 0)."""
        # Faz a van entrar no raio de aviso de Pedro (raio = 1km)
        self.client.post('/api/localizacao', json={
            "latitude": -23.405500, # Em cima da casa
            "longitude": -46.328500,
            "id_motorista": 1
        })
        
        # Aguarda a thread de geofencing terminar de gravar no banco (polling com timeout)
        aviso_disparado = False
        for _ in range(30):
            res_alunos = self.client.get('/api/alunos?id_motorista=1')
            if res_alunos.get_json()[0]['status_aviso'] == 1:
                aviso_disparado = True
                break
            time.sleep(0.2)
        
        self.assertTrue(aviso_disparado, "O alerta de geofencing nao foi disparado no tempo limite.")
        
        # Aciona reset
        res_reset = self.client.post('/api/resetar', json={"id_motorista": 1})
        self.assertEqual(res_reset.status_code, 200)
        
        # Confirma que voltou para 0
        res_alunos_pos = self.client.get('/api/alunos?id_motorista=1')
        self.assertEqual(res_alunos_pos.get_json()[0]['status_aviso'], 0)

    def test_07_admin_sessao_e_rbac(self):
        """Testa autenticação administrativa e restrição de acesso nas rotas CRUD."""
        # Acesso negado sem login
        res_crud = self.client.get('/admin/api/motoristas')
        self.assertEqual(res_crud.status_code, 401)
        
        # Login incorreto
        res_login_fail = self.client.post('/admin/login', json={
            "usuario": "admin",
            "senha": "senha_errada"
        })
        self.assertEqual(res_login_fail.status_code, 401)
        
        # Login correto
        res_login_ok = self.client.post('/admin/login', json={
            "usuario": "admin",
            "senha": "admin123"
        })
        self.assertEqual(res_login_ok.status_code, 200)
        
        # Acesso autorizado após login
        res_crud_ok = self.client.get('/admin/api/motoristas')
        self.assertEqual(res_crud_ok.status_code, 200)

    def test_08_responsavel_sessao_e_rbac(self):
        """Testa autenticação de responsáveis e barreiras de contexto (RBAC)."""
        # 1. Sem login: Retorna 401
        res = self.client.get('/api/responsavel/perfil')
        self.assertEqual(res.status_code, 401)
        
        # 2. Login inválido
        res_fail = self.client.post('/api/responsavel/login', json={"email": "inexistente@email.com"})
        self.assertEqual(res_fail.status_code, 401)
        
        # 3. Login com sucesso
        res_ok = self.client.post('/api/responsavel/login', json={"email": "henrique@exemplo.com"})
        self.assertEqual(res_ok.status_code, 200)
        
        # 4. Acesso autorizado ao perfil
        res_perf = self.client.get('/api/responsavel/perfil')
        self.assertEqual(res_perf.status_code, 200)
        data = res_perf.get_json()
        self.assertEqual(data['nome'], 'Henrique de Sousa Silva')
        self.assertEqual(len(data['filhos']), 1)
        self.assertEqual(data['filhos'][0]['nome'], 'Pedro de Sousa Silva')

        # 5. Logout
        self.client.post('/api/responsavel/logout')
        res_post_logout = self.client.get('/api/responsavel/perfil')
        self.assertEqual(res_post_logout.status_code, 401)

        # 6. Admin tentando acessar recursos de responsável (Retorna 403 Forbidden)
        # Loga como admin
        self.client.post('/admin/login', json={"usuario": "admin", "senha": "admin123"})
        res_forbidden = self.client.get('/api/responsavel/perfil')
        self.assertEqual(res_forbidden.status_code, 403)

    def test_09_responsavel_dados_e_atualizar(self):
        """Testa a rota de obtenção e modificação de contatos do responsável."""
        self.client.post('/api/responsavel/login', json={"email": "henrique@exemplo.com"})
        
        # Obtém dados
        res = self.client.get('/api/responsavel/dados')
        self.assertEqual(res.status_code, 200)
        dados = res.get_json()
        self.assertEqual(dados['nome'], 'Henrique de Sousa Silva')
        self.assertEqual(dados['telegram'], '987654321')
        
        # Atualiza dados (adiciona Whatsapp e muda o ID Telegram)
        payload = {
            "nome": "Ana Oliveira Santos",
            "email": "ana.novo@responsavel.com",
            "telegram": "999999999",
            "whatsapp": "11988887777"
        }
        res_put = self.client.put('/api/responsavel/atualizar', json=payload)
        self.assertEqual(res_put.status_code, 200)
        
        # Confirma a atualização
        res_verif = self.client.get('/api/responsavel/dados')
        dados_novos = res_verif.get_json()
        self.assertEqual(dados_novos['nome'], 'Ana Oliveira Santos')
        self.assertEqual(dados_novos['email'], 'ana.novo@responsavel.com')
        self.assertEqual(dados_novos['telegram'], '999999999')
        self.assertEqual(dados_novos['whatsapp'], '11988887777')

    def test_10_responsavel_alunos_vinculos_e_disponiveis(self):
        """Testa listagem de motoristas ativos e status detalhado dos vínculos dos filhos."""
        self.client.post('/api/responsavel/login', json={"email": "henrique@exemplo.com"})
        
        # Consulta motoristas disponíveis
        res_motos = self.client.get('/api/motoristas/disponiveis')
        self.assertEqual(res_motos.status_code, 200)
        motos = res_motos.get_json()
        self.assertEqual(len(motos), 3)  # Carlos, Marcos, Fernando
        self.assertEqual(motos[0]['nome'], 'Carlos Alencar')
        
        # Consulta alunos vínculos
        res_vinc = self.client.get('/api/responsavel/alunos_vinculos')
        self.assertEqual(res_vinc.status_code, 200)
        vinculos = res_vinc.get_json()
        self.assertEqual(len(vinculos), 1)
        self.assertEqual(vinculos[0]['aluno_nome'], 'Pedro de Sousa Silva')
        self.assertEqual(vinculos[0]['status_vinculo'], 'confirmado') # Populado no seed como associado ao driver 1

    def test_11_telegram_webhook_reverso(self):
        """Testa o endpoint de recepção do Telegram (Webhook Reverso)."""
        payload = {
            "update_id": 1234567,
            "message": {
                "message_id": 99,
                "from": {
                    "id": 6465208194,
                    "first_name": "TestUser"
                },
                "chat": {
                    "id": 6465208194,
                    "type": "private"
                },
                "text": "onde esta a van?"
            }
        }
        res = self.client.post('/api/telegram/receber', json=payload)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()['status'], 'ok')

    def test_12_pagina_teste_central_render(self):
        """Testa a renderizacao da Pagina de Teste Central."""
        res = self.client.get('/teste-central')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Pagina de Teste Central', res.data.replace(b'\xc3\xa1', b'a'))

    def test_13_api_central_status(self):
        """Testa o endpoint de status do painel central."""
        res = self.client.get('/api/central/status')
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn('config', data)
        self.assertIn('stats', data)
        self.assertIn('geofencing_ativo', data['config'])
        self.assertEqual(data['stats']['total_alunos'], 5)

    def test_14_api_central_toggle(self):
        """Testa a ativacao/desativacao de componentes de backend."""
        res = self.client.post('/api/central/toggle', json={
            "component": "geofencing_ativo",
            "value": False
        })
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertFalse(data['config']['geofencing_ativo'])

        res_restore = self.client.post('/api/central/toggle', json={
            "component": "geofencing_ativo",
            "value": True
        })
        self.assertEqual(res_restore.status_code, 200)
        self.assertTrue(res_restore.get_json()['config']['geofencing_ativo'])

    def test_15_api_central_db_reset(self):
        """Testa o endpoint de reset/seed do banco pelo painel central."""
        res = self.client.post('/api/central/db-reset')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()['status'], 'sucesso')

    def test_16_api_central_simular_passo(self):
        """Testa o avanco manual do simulador de telemetria."""
        res = self.client.post('/api/central/simular-passo')
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data['status'], 'sucesso')
        self.assertIn('ponto', data)
        self.assertIn('latitude', data['ponto'])


if __name__ == '__main__':
    unittest.main()
