# 🌐 Guia de Acesso Remoto via Internet — Ecossistema ANTE

Este guia prático ensina passo a passo como iniciar todos os serviços do sistema ANTE em sua máquina local e expô-los com segurança para acesso a partir de qualquer dispositivo conectado à internet (outros computadores, celulares, etc.).

Para que o sistema completo funcione perfeitamente na internet, você precisará abrir **4 abas de terminal** no seu computador (no VS Code ou no Prompt de Comando/PowerShell do Windows).

---

## 🚀 Passo a Passo para Inicializar o Sistema

### 1️⃣ Terminal 1: Servidor Backend (Flask)
Este terminal rodará a lógica em Python, a IA (NLP) local e as APIs de geofencing/rotas.
1. Abra um terminal na pasta raiz do projeto.
2. Execute o comando:
   ```powershell
   python backend/app.py
   ```
3. O servidor backend iniciará e ficará disponível localmente em: `http://localhost:5000`

---

## 2️⃣ Terminal 2: Orquestrador de Fluxos (n8n)
Este terminal executará o n8n para rodar o chatbot inteligente e as integrações automáticas.
1. Abra um segundo terminal na pasta raiz do projeto.
2. Configure a rede para priorizar IPv4 e execute o comando:
   ```powershell
   $env:NODE_OPTIONS="--dns-result-order=ipv4first"
   npx n8n start
   ```
3. O n8n iniciará e ficará disponível localmente em: `http://localhost:5678`

---

## 3️⃣ Terminal 3: Túnel do Backend (ngrok)
Este terminal expõe o Flask na internet usando o seu domínio gratuito do ngrok.
1. Abra um terceiro terminal na pasta raiz do projeto.
2. Execute o comando (substituindo pelo seu subdomínio do ngrok registrado no arquivo `.env`):
   ```powershell
   ngrok http 127.0.0.1:5000 --domain=seu-subdominio.ngrok-free.dev
   ```
3. O túnel ficará ativo, expondo seu backend de forma segura em:
   👉 **`https://seu-subdominio.ngrok-free.dev`**

---

## 4️⃣ Terminal 4: Túnel do n8n (Tunnelmole)
Este terminal expõe a interface do n8n para que você possa criar/editar workflows da internet sem bloqueios ou páginas de aviso de segurança.
1. Abra um quarto terminal na pasta raiz do projeto.
2. Execute o comando:
   ```powershell
   npx -y tunnelmole 5678
   ```
3. O Tunnelmole gerará uma URL segura (com HTTPS). Copie a URL gerada no terminal.

---

## 🔗 Links de Acesso via Internet

Uma vez que todos os 4 terminais estejam rodando, você poderá acessar o sistema de qualquer lugar pelos seguintes links seguros (substituindo pela sua URL pública):

| Interface / Funcionalidade | Link Seguro de Acesso Público |
| :--- | :--- |
| **Painel Central HUD (Simulador/Status)** | `https://seu-subdominio.ngrok-free.dev/teste-central` |
| **Painel do Administrador (Gestão)** | `https://seu-subdominio.ngrok-free.dev/admin` |
| **Mapa em Tempo Real do Responsável** | `https://seu-subdominio.ngrok-free.dev/mapa` |
| **Formulário de Cadastro Integrado** | `https://seu-subdominio.ngrok-free.dev/cadastro` |
| **Painel de Workflows do n8n** | *Acesse a URL segura gerada pelo Tunnelmole no **Terminal 4*** |

> 🔑 **Credenciais do Administrador Padrão (Ambiente de Teste):**
> - **Usuário:** `admin`
> - **Senha:** `admin123`

---

## ⚠️ Dicas Importantes e Resolução de Problemas

- **Webhook do Telegram:** Registre a URL do seu webhook executando:
  ```powershell
  python scripts_auxiliares/set_webhook.py https://seu-subdominio.ngrok-free.dev
  ```
- **Manter Terminais Abertos:** Se você fechar qualquer um dos terminais, a parte correspondente do sistema (ou o acesso a ela via internet) parará de funcionar imediatamente.
