import sqlite3
import os
from werkzeug.security import generate_password_hash

DATABASE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database.db")

def get_db_connection():
    """Retorna uma conexão ativa com o banco SQLite com suporte a Foreign Keys."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def init_db(force=False):
    """Cria as tabelas do ecossistema ANTE. Se force=True, recria o banco do zero."""
    if force and os.path.exists(DATABASE_PATH):
        try:
            os.remove(DATABASE_PATH)
            print("Database file database.db deleted for a clean setup.")
        except Exception as e:
            print(f"Could not delete database file: {e}")

    conn = get_db_connection()
    cursor = conn.cursor()

    # Tabela de Administradores
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS administradores (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario TEXT NOT NULL UNIQUE,
        senha_hash TEXT NOT NULL
    );
    """)

    # Tabela de Motoristas
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS motoristas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        telefone TEXT NOT NULL,
        status_cadastro TEXT DEFAULT 'ativo',
        rastreamento_bloqueado INTEGER DEFAULT 0,
        placa_van TEXT NULL
    );
    """)

    # Tabela de Alunos
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS alunos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        lat_casa REAL NOT NULL,
        lng_casa REAL NOT NULL,
        raio_aviso_km REAL NOT NULL DEFAULT 1.0,
        status_aviso INTEGER NOT NULL DEFAULT 0,
        id_motorista_atual INTEGER NULL,
        escola TEXT NOT NULL DEFAULT 'Colégio Guarulhos',
        FOREIGN KEY (id_motorista_atual) REFERENCES motoristas(id) ON DELETE SET NULL
    );
    """)
    # Tabela de Escolas (nova)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS escolas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        endereco TEXT NOT NULL,
        lat REAL NOT NULL,
        lng REAL NOT NULL
    );
    """)

    # Tabela de Responsáveis (Pais)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS responsaveis (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE
    );
    """)

    # Tabela de Canais de Contato
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS canais_contato (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_responsavel INTEGER NOT NULL,
        tipo_canal TEXT NOT NULL CHECK(tipo_canal IN ('telegram', 'whatsapp')),
        identificador TEXT NOT NULL,
        FOREIGN KEY (id_responsavel) REFERENCES responsaveis(id) ON DELETE CASCADE
    );
    """)

    # Tabela de Junção (M:N) Responsável <-> Aluno
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS responsavel_aluno (
        id_responsavel INTEGER NOT NULL,
        id_aluno INTEGER NOT NULL,
        PRIMARY KEY (id_responsavel, id_aluno),
        FOREIGN KEY (id_responsavel) REFERENCES responsaveis(id) ON DELETE CASCADE,
        FOREIGN KEY (id_aluno) REFERENCES alunos(id) ON DELETE CASCADE
    );
    """)

    # Tabela de Vínculos de Transporte
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS vinculos_transporte (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_aluno INTEGER NOT NULL,
        id_motorista INTEGER NOT NULL,
        status_vinculo TEXT NOT NULL DEFAULT 'solicitado' CHECK(status_vinculo IN ('solicitado', 'confirmado', 'rejeitado')),
        data_solicitacao TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        token_validacao TEXT NOT NULL UNIQUE,
        FOREIGN KEY (id_aluno) REFERENCES alunos(id) ON DELETE CASCADE,
        FOREIGN KEY (id_motorista) REFERENCES motoristas(id) ON DELETE CASCADE
    );
    """)

    # Tabela de Posição Atual da Van
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS posicao_van (
        id INTEGER PRIMARY KEY CHECK(id = 1),
        id_motorista INTEGER,
        latitude REAL,
        longitude REAL,
        timestamp TEXT
    );
    """)

    # Tabela de Histórico de Posições (Alta Volatilidade)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS historico_posicoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_motorista INTEGER,
        latitude REAL,
        longitude REAL,
        timestamp TEXT
    );
    """)

    # Tabela de Histórico de ETAs calculados (para EWMA)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS historico_etas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_aluno INTEGER NOT NULL,
        duracao_segundos REAL NOT NULL,
        timestamp TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
        FOREIGN KEY (id_aluno) REFERENCES alunos(id) ON DELETE CASCADE
    );
    """)

    conn.commit()
    conn.close()
    print("Database tables initialized successfully.")

def seed_db():
    """Popula o banco de dados com dados iniciais de teste caso esteja vazio."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Verifica se já está populado
    cursor.execute("SELECT COUNT(*) FROM administradores;")
    if cursor.fetchone()[0] > 0:
        print("Database already contains seed data. Skipping seed.")
        conn.close()
        return

    # 1. Administrador padrão (usuario: admin, senha: admin123)
    senha_hash = generate_password_hash("admin123")
    cursor.execute(
        "INSERT INTO administradores (usuario, senha_hash) VALUES (?, ?);",
        ("admin", senha_hash)
    )

    # 2. Motoristas (3 Perfis)
    cursor.execute(
        "INSERT INTO motoristas (id, nome, email, telefone, status_cadastro, rastreamento_bloqueado, placa_van) VALUES (?, ?, ?, ?, ?, ?, ?);",
        (1, "Carlos Alencar", "carlos@van.com", "11999998888", "ativo", 0, "ABC-1234")
    )
    cursor.execute(
        "INSERT INTO motoristas (id, nome, email, telefone, status_cadastro, rastreamento_bloqueado, placa_van) VALUES (?, ?, ?, ?, ?, ?, ?);",
        (2, "Marcos Rocha", "marcos@van.com", "11988887777", "ativo", 0, "DEF-5678")
    )
    cursor.execute(
        "INSERT INTO motoristas (id, nome, email, telefone, status_cadastro, rastreamento_bloqueado, placa_van) VALUES (?, ?, ?, ?, ?, ?, ?);",
        (3, "Fernando Costa", "fernando@van.com", "11977776666", "ativo", 0, "GHI-9012")
    )

    # 3. Responsáveis (5 Perfis)
    cursor.execute(
        "INSERT INTO responsaveis (id, nome, email) VALUES (?, ?, ?);",
        (1, "Henrique de Sousa Silva", "henrique@exemplo.com")
    )
    cursor.execute(
        "INSERT INTO responsaveis (id, nome, email) VALUES (?, ?, ?);",
        (2, "Mariana Sousa Silva", "mariana@responsavel.com")
    )
    cursor.execute(
        "INSERT INTO responsaveis (id, nome, email) VALUES (?, ?, ?);",
        (3, "Roberto Souza", "roberto@responsavel.com")
    )
    cursor.execute(
        "INSERT INTO responsaveis (id, nome, email) VALUES (?, ?, ?);",
        (4, "Juliana Ramos", "juliana@responsavel.com")
    )
    cursor.execute(
        "INSERT INTO responsaveis (id, nome, email) VALUES (?, ?, ?);",
        (5, "André Santos", "andre@responsavel.com")
    )

    # Nova inserção de Escolas (região Arujá / Guarulhos / Santa Isabel)
    escolas_seed = [
        ("Colégio Guarulhos", "Av. Tiradentes, 1000 - Guarulhos", -23.4627, -46.5339),
        ("Escola Estadual Arujá", "Rua São Paulo, 200 - Arujá", -23.3965, -46.3210),
        ("EMEF Monteiro Lobato", "Rua Monteiro Lobato, 300 - Arujá", -23.3940, -46.3180),
        ("Colégio Objetivo Arujá", "Av. Brasil, 450 - Arujá", -23.3930, -46.3150),
        ("Escola Municipal Professora Renata", "Rua das Flores, 80 - Arujá", -23.3980, -46.3250),
        ("EMEF Professor Renato Silva", "Rua Arujá, 150 - Arujá", -23.3990, -46.3270),
        ("Colégio Dom Bosco", "Av. Dom Pedro II, 600 - Guarulhos", -23.4500, -46.5200),
        ("EE Professor Carlos Alberto", "Rua XV de Novembro, 100 - Santa Isabel", -23.3170, -46.2230),
        ("Escola Adventista de Arujá", "Rua Esperança, 55 - Arujá", -23.3950, -46.3190),
        ("EMEF Presidente Tancredo Neves", "Rua Tancredo Neves, 400 - Arujá", -23.4010, -46.3300),
        ("Colégio Anglo Arujá", "Av. Santos Dumont, 700 - Arujá", -23.3920, -46.3140),
        ("Escola Técnica Estadual de Guarulhos", "Rua Barão de Mauá, 850 - Guarulhos", -23.4650, -46.5400),
        ("CEI Criança Feliz", "Rua Alegria, 30 - Arujá", -23.3970, -46.3220),
        ("Colégio Renascença", "Av. Renascença, 500 - Arujá", -23.3935, -46.3165),
        ("EMEF Zumbi dos Palmares", "Rua Palmares, 200 - Arujá", -23.4000, -46.3290),
    ]
    for nome, endereco, lat, lng in escolas_seed:
        cursor.execute("INSERT INTO escolas (nome, endereco, lat, lng) VALUES (?, ?, ?, ?);", (nome, endereco, lat, lng))

    # 4. Alunos (5 Perfis - Pedro de Sousa Silva em Arujá e outros)
    cursor.execute(
        "INSERT INTO alunos (id, nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, id_motorista_atual, escola) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
        (1, "Pedro de Sousa Silva", -23.405500, -46.328500, 1.0, 0, 1, "Colégio Guarulhos")
    )
    cursor.execute(
        "INSERT INTO alunos (id, nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, id_motorista_atual, escola) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
        (2, "Lucas Sousa Silva", -23.403000, -46.324500, 1.0, 0, 1, "Colégio Guarulhos")
    )
    cursor.execute(
        "INSERT INTO alunos (id, nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, id_motorista_atual, escola) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
        (3, "Camila Souza", -23.401000, -46.321000, 1.0, 0, 2, "Escola Estadual Arujá")
    )
    cursor.execute(
        "INSERT INTO alunos (id, nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, id_motorista_atual, escola) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
        (4, "Gustavo Ramos", -23.408000, -46.331000, 1.0, 0, 2, "Escola Estadual Arujá")
    )
    cursor.execute(
        "INSERT INTO alunos (id, nome, lat_casa, lng_casa, raio_aviso_km, status_aviso, id_motorista_atual, escola) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
        (5, "Beatriz Santos", -23.409000, -46.332000, 1.0, 0, 3, "EMEF Monteiro Lobato")
    )

    # 5. Canais de Contato (Para notificação Telegram/WhatsApp)
    cursor.execute(
        "INSERT INTO canais_contato (id_responsavel, tipo_canal, identificador) VALUES (?, ?, ?);",
        (1, "telegram", "987654321")
    )
    cursor.execute(
        "INSERT INTO canais_contato (id_responsavel, tipo_canal, identificador) VALUES (?, ?, ?);",
        (2, "telegram", "123456789")
    )
    cursor.execute(
        "INSERT INTO canais_contato (id_responsavel, tipo_canal, identificador) VALUES (?, ?, ?);",
        (3, "whatsapp", "11966665555")
    )

    # 6. Relacionamento Responsável <-> Aluno (M:N)
    cursor.execute("INSERT INTO responsavel_aluno (id_responsavel, id_aluno) VALUES (?, ?);", (1, 1))
    cursor.execute("INSERT INTO responsavel_aluno (id_responsavel, id_aluno) VALUES (?, ?);", (2, 2))
    cursor.execute("INSERT INTO responsavel_aluno (id_responsavel, id_aluno) VALUES (?, ?);", (3, 3))
    cursor.execute("INSERT INTO responsavel_aluno (id_responsavel, id_aluno) VALUES (?, ?);", (4, 4))
    cursor.execute("INSERT INTO responsavel_aluno (id_responsavel, id_aluno) VALUES (?, ?);", (5, 5))

    # 7. Posição Inicial da Van (Em Arujá, longe da casa do Pedro)
    cursor.execute(
        "INSERT OR REPLACE INTO posicao_van (id, id_motorista, latitude, longitude, timestamp) VALUES (?, ?, ?, ?, datetime('now', 'localtime'));",
        (1, 1, -23.3995, -46.3202)
    )

    # 8. Vínculos de Transporte Confirmados
    cursor.execute(
        "INSERT INTO vinculos_transporte (id_aluno, id_motorista, status_vinculo, token_validacao) VALUES (?, ?, ?, ?);",
        (1, 1, 'confirmado', 'seed_token_pedro_123')
    )
    cursor.execute(
        "INSERT INTO vinculos_transporte (id_aluno, id_motorista, status_vinculo, token_validacao) VALUES (?, ?, ?, ?);",
        (2, 1, 'confirmado', 'seed_token_lucas_123')
    )
    cursor.execute(
        "INSERT INTO vinculos_transporte (id_aluno, id_motorista, status_vinculo, token_validacao) VALUES (?, ?, ?, ?);",
        (3, 2, 'confirmado', 'seed_token_camila_123')
    )
    cursor.execute(
        "INSERT INTO vinculos_transporte (id_aluno, id_motorista, status_vinculo, token_validacao) VALUES (?, ?, ?, ?);",
        (4, 2, 'confirmado', 'seed_token_gustavo_123')
    )
    cursor.execute(
        "INSERT INTO vinculos_transporte (id_aluno, id_motorista, status_vinculo, token_validacao) VALUES (?, ?, ?, ?);",
        (5, 3, 'confirmado', 'seed_token_beatriz_123')
    )

    conn.commit()
    conn.close()
    print("Database seeded with test data successfully.")

if __name__ == "__main__":
    init_db(force=True)
    seed_db()
