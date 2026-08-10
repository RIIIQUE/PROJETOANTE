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
    # Query refatorada com JOINs para listar alunos (nome, escola/destino, responsável e telefone)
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
    
    if nome is not None:
        campos.append("nome = ?")
        valores.append(nome)
    if email is not None:
        campos.append("email = ?")
        valores.append(email)
    if telefone is not None:
        campos.append("telefone = ?")
        valores.append(telefone)
    if status_cadastro is not None:
        campos.append("status_cadastro = ?")
        valores.append(status_cadastro)
    if rastreamento_bloqueado is not None:
        campos.append("rastreamento_bloqueado = ?")
        valores.append(rastreamento_bloqueado)
    if placa_van is not None:
        campos.append("placa_van = ?")
        valores.append(placa_van)
        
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
    # Query com LEFT JOIN entre responsáveis, alunos e motoristas
    cursor.execute("""
        SELECT 
            r.id, 
            r.nome, 
            r.email, 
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
        cursor.execute(
            "INSERT INTO responsaveis (nome, email) VALUES (?, ?);",
            (nome, email)
        )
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
    
    if nome is not None:
        campos.append("nome = ?")
        valores.append(nome)
    if email is not None:
        campos.append("email = ?")
        valores.append(email)
        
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

@admin_bp.route('/api/motoristas/<int:id>/rota', methods=['GET'])
@admin_required
def obter_rota_motorista(id):
    from app import obter_rota_planejada
    try:
        rota = obter_rota_planejada(id)
        return jsonify(rota), 200
    except Exception as e:
        return jsonify({"erro": f"Erro ao obter rota: {e}"}), 500

# ==================== GESTÃO DE ALUNOS E VÍNCULOS PENDENTES ====================

@admin_bp.route('/api/alunos', methods=['GET'])
@admin_required
def listar_alunos():
    """Retorna todos os alunos com informações de seus responsáveis e motoristas."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT a.id, a.nome, a.escola, a.lat_casa, a.lng_casa,
               m.nome AS nome_motorista,
               r.nome AS nome_responsavel, r.id AS id_responsavel
        FROM alunos a
        LEFT JOIN motoristas m ON a.id_motorista_atual = m.id
        LEFT JOIN responsavel_aluno ra ON a.id = ra.id_aluno
        LEFT JOIN responsaveis r ON ra.id_responsavel = r.id;
    """)
    alunos = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return jsonify(alunos), 200

@admin_bp.route('/api/alunos/<int:id>', methods=['DELETE'])
@admin_required
def deletar_aluno(id):
    """Deleta um aluno do banco de dados (exclusão em cascata configurada no SQLite)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM alunos WHERE id = ?;", (id,))
        conn.commit()
        return jsonify({"status": "sucesso", "mensagem": "Aluno removido com sucesso."}), 200
    except Exception as e:
        return jsonify({"erro": f"Erro ao deletar aluno: {e}"}), 400
    finally:
        conn.close()

@admin_bp.route('/api/vinculos/<int:id>/aceitar', methods=['POST'])
@admin_required
def aceitar_vinculo(id):
    """Aceita um vínculo de transporte solicitado, atrelando o motorista ao aluno."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id_aluno, id_motorista FROM vinculos_transporte WHERE id = ?;", (id,))
        vinculo = cursor.fetchone()
        if not vinculo:
            return jsonify({"erro": "Solicitacao de vinculo nao encontrada."}), 404
        
        # Atualiza o status do vínculo
        cursor.execute("UPDATE vinculos_transporte SET status_vinculo = 'confirmado' WHERE id = ?;", (id,))
        
        # Atualiza o motorista atual do aluno
        cursor.execute("UPDATE alunos SET id_motorista_atual = ? WHERE id = ?;", (vinculo['id_motorista'], vinculo['id_aluno']))
        
        conn.commit()
        return jsonify({"status": "sucesso", "mensagem": "Vinculo de transporte confirmado e motorista associado ao aluno."}), 200
    except Exception as e:
        return jsonify({"erro": f"Erro ao confirmar vinculo: {e}"}), 400
    finally:
        conn.close()

@admin_bp.route('/api/vinculos/<int:id>/recusar', methods=['POST'])
@admin_required
def recusar_vinculo(id):
    """Recusa um vínculo de transporte solicitado."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id_aluno, id_motorista FROM vinculos_transporte WHERE id = ?;", (id,))
        vinculo = cursor.fetchone()
        if not vinculo:
            return jsonify({"erro": "Solicitacao de vinculo nao encontrada."}), 404
        
        # Atualiza o status do vínculo para rejeitado
        cursor.execute("UPDATE vinculos_transporte SET status_vinculo = 'rejeitado' WHERE id = ?;", (id,))
        
        # Se o motorista atual do aluno coincidir com o rejeitado, remove a associação
        cursor.execute("""
            UPDATE alunos 
            SET id_motorista_atual = NULL 
            WHERE id = ? AND id_motorista_atual = ?;
        """, (vinculo['id_aluno'], vinculo['id_motorista']))
        
        conn.commit()
        return jsonify({"status": "sucesso", "mensagem": "Solicitacao de vinculo rejeitada com sucesso."}), 200
    except Exception as e:
        return jsonify({"erro": f"Erro ao rejeitar vinculo: {e}"}), 400
    finally:
        conn.close()
