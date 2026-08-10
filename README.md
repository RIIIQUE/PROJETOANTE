# 🚐 ANTE — Automação de Notificação de Transporte Escolar

![Python Version](https://img.shields.io/badge/python-3.10%2B-blue)
![Framework](https://img.shields.io/badge/framework-Flask-green)
![Database](https://img.shields.io/badge/database-SQLite-lightgrey)
![Orchestrator](https://img.shields.io/badge/orchestrator-n8n-orange)
![Machine Learning](https://img.shields.io/badge/ML-Scikit--Learn-yellow)
![License](https://img.shields.io/badge/license-MIT-blue)

O **ANTE** é um ecossistema inteligente de monitoramento em tempo real e envio automático de alertas proativos para transporte escolar. O sistema une telemetria IoT, cálculo de rotas reais, cercas virtuais inteligentes (Geofencing) e inteligência artificial (NLP) para manter os pais e responsáveis sempre informados sobre o trajeto dos seus filhos.

---

## 🎯 Objetivo do Projeto (Explicado de Forma Simples)

Muitas vezes, pais e alunos enfrentam a incerteza de não saber exatamente a que horas a van escolar vai passar ou se ela já está perto de casa. 

O **ANTE** resolve esse problema de forma **automática e proativa**:
1. **Rastreamento em Tempo Real:** O dispositivo IoT na van envia suas coordenadas de GPS durante o trajeto.
2. **Cerca Virtual Proativa (Geofencing):** Quando a van se aproxima da casa do aluno (ex: raio de 1 km ou ~5 minutos de distância), o sistema calcula a rota viária real e envia automaticamente uma notificação no **Telegram** ou **WhatsApp** do pai avisando que a van está chegando.
3. **Chatbot Cognitivo (IA Local + n8n):** O responsável pode conversar com o bot no Telegram a qualquer momento e perguntar *"Onde está a van?"*, *"Quanto tempo falta para chegar?"* ou *"Meu filho não vai hoje"*. A IA local (NLP) interpreta a dúvida e responde instantaneamente.
4. **Painel de Controle Central (HUD):** Permite acompanhar o mapa interativo em tempo real, simular o trajeto da van e administrar o cadastro de motoristas, responsáveis e alunos.

---

## 🏗️ Arquitetura do Sistema

O ecossistema ANTE é composto por 5 pilares integrados:

```mermaid
flowchart TD
    IoT[Dispositivo IoT / Van Escolar] -->|Coordenadas GPS| Flask[Backend Flask Core]
    Flask -->|Geofencing & OSRM / Google Maps| DB[(Banco SQLite)]
    Flask -->|Classificação NLP| IA[Motor de IA local Scikit-Learn]
    Flask -->|Notificação de Proximidade| n8n[Orquestrador n8n]
    Telegram[Bot do Telegram] <-->|Chatbot Conversacional| n8n
    n8n -->|Notificação no Celular| Resp[Responsável / Pai]
    Front[Frontend Web / Leaflet.js] <-->|Painel Admin & Mapa HUD| Flask
```

- **Backend (Python / Flask):** Gerencia as APIs RESTful, a modelagem do banco de dados e as regras de geofencing e rotas.
- **IA Local (Scikit-Learn - TF-IDF + Regressão Logística):** Classifica a intenção de mensagens dos pais em português sem depender de APIs pagas de IA.
- **Orquestrador de Fluxos (n8n):** Gerencia o envio de notificações, automações temporizadas (Cron) e os fluxos de mensagens do Telegram.
- **Frontend (HTML5 / CSS3 / Leaflet.js):** Interface com mapa dinâmico para acompanhamento ao vivo da van e dashboards administrativos.
- **Simulador IoT:** Script Python que simula a rota de uma van em movimento para testes de ponta a ponta.

---

## 🛠️ Requisitos do Sistema

- **Python:** 3.10 ou superior
- **Node.js / npx:** Para rodar o orquestrador n8n (opcional, para testes conversacionais via Telegram)
- **Docker & Docker Compose:** Opcional (para execução containerizada)

---

## 🚀 Passo a Passo de Instalação e Execução (Quick Start)

### 1️⃣ Clonar o Repositório
```bash
git clone https://github.com/seu-usuario/projeto-ante.git
cd projeto-ante
```

### 2️⃣ Instalar Dependências do Python
Recomendamos a criação de um ambiente virtual:
```bash
# Criar ambiente virtual
python -m venv venv

# Ativar no Windows (PowerShell)
.\venv\Scripts\Activate.ps1

# Ativar no Linux/Mac
source venv/bin/activate

# Instalar pacotes
pip install -r requirements.txt
```

### 3️⃣ Configurar as Variáveis de Ambiente
Copie o modelo de arquivo `.env.example` para criar o seu arquivo `.env`:
```bash
cp .env.example .env
```
Edite o arquivo `.env` preenchendo as chaves desejadas (como `TELEGRAM_TOKEN`, `GOOGLE_MAPS_API_KEY`, etc.).

> 🔒 **Nota de Segurança:** O arquivo `.env` contém chaves privadas e já está configurado no `.gitignore` para nunca ser enviado ao GitHub.

### 4️⃣ Inicializar e Popular o Banco de Dados
Execute o script para criar a estrutura das tabelas e popular o banco SQLite com a massa de dados inicial de teste:
```bash
python backend/database.py
```

### 5️⃣ Iniciar o Servidor Backend (Flask)
```bash
python backend/app.py
```
O servidor estará rodando em: `http://localhost:5000`

---

## 🎮 Testando a Aplicação Localmente

Com o backend Flask em execução, você pode abrir o navegador nos seguintes endereços:

| Painel / Recurso | URL Local | Descrição |
| :--- | :--- | :--- |
| **Painel Central HUD (Simulador)** | `http://localhost:5000/teste-central` | Mapa em tempo real e simulador visual de rota |
| **Dashboard do Administrador** | `http://localhost:5000/admin` | Gestão de alunos, motoristas e vínculos *(Login: admin / Senha: admin123)* |
| **Mapa do Responsável** | `http://localhost:5000/mapa` | Visão do pai acompanhando a chegada da van |
| **Formulário de Cadastro** | `http://localhost:5000/cadastro` | Cadastro de novos alunos e responsáveis |

### 🚐 Executando a Simulação IoT da Van
Para ver o sistema calculando rotas e disparando alertas dinamicamente, abra um novo terminal e execute:
```bash
python simulador_iot.py
```
O script enviará coordenadas de telemetria a cada 3 segundos simulando o movimento da van em direção à casa do aluno.

---

## 🤖 (Opcional) Inicializando o Orquestrador n8n

Para testar as automações de chat no Telegram:
```bash
$env:NODE_OPTIONS="--dns-result-order=ipv4first"
npx n8n start
```
O n8n iniciará na porta `5678` (`http://localhost:5678`). Os fluxos prontos para importação estão na pasta `automation_n8n/`.

---

## 🐳 Executando com Docker Compose

Se preferir rodar todo o ecossistema containerizado (Backend + n8n + Proxy Caddy):
```bash
docker-compose up -d --build
```

---

## 🧪 Testes Automatizados

Para validar todas as rotas da API, regras de geofencing, modelos de NLP e permissões de acesso:
```bash
python -m unittest scripts_auxiliares/test_endpoints.py
```

---

## 📂 Estrutura Completa do Repositório

```plaintext
projeto-ante/
│
├── backend/                    # Core da aplicação Python / Flask
│   ├── app.py                  # Servidor central e inicialização de rotas
│   ├── database.py             # Modelagem do banco SQLite e dados de seed
│   ├── geofencing.py           # Regras de cerca virtual, Haversine e EWMA
│   ├── ia_engine.py            # Motor de IA local (TF-IDF + Regressão Logística)
│   ├── dados_treino.json       # Dataset de treino do classificador NLP
│   ├── routes/                 # Rotas segregadas (admin, nlp, telegram)
│   └── services/               # Serviços externos (Google Maps API & OSRM)
│
├── frontend/                   # Interface web
│   ├── static/                 # Estilos CSS e scripts JS (Leaflet.js)
│   └── templates/              # HTMLs renderizados pelo Flask
│
├── automation_n8n/             # Workflows exportados do n8n
│   ├── chatbot_workflow.json   # Chatbot cognitivo do Telegram
│   ├── cron_workflow.json      # Disparador agendado
│   └── geofencing_workflow.json# Fluxo de alertas de proximidade
│
├── scripts_auxiliares/         # Utilitários e testes de integração
│   ├── set_webhook.py          # Script de registro de webhook no Telegram
│   ├── test_endpoints.py       # Suíte de testes unitários e de integração
│   └── update_chatbot_workflow.py # Script de atualização do n8n
│
├── .env.example                # Modelo seguro de variáveis de ambiente
├── .gitignore                  # Regras de exclusão para o Git
├── docker-compose.yml          # Configuração de orquestração Docker
├── Dockerfile                  # Containerização do Backend Flask
├── requirements.txt            # Dependências do projeto em Python
├── simulador_iot.py            # Simulador de telemetria da van escolar
└── README.md                   # Documentação oficial do projeto
```

---

## 🔒 Segurança e Privacidade

- **Isolamento de Segredos:** Nenhuma chave de API privada, token de bot ou e-mail pessoal é mantido neste repositório.
- **RBAC (Role-Based Access Control):** Rotas administrativas exigem autenticação de sessão protegida por hash.
- **Fallback Resiliente:** Em caso de indisponibilidade de serviços de mapas pagos, o sistema utiliza o motor OSRM e cálculos trigonométricos locais de forma transparente.

---

## 📄 Licença

Este projeto está sob a licença **MIT**. Sinta-se à vontade para utilizar, estudar e aprimorar a solução.
