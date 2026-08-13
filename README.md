# 💬 MSN Revival

**Recriação nostálgica do MSN Messenger / Windows Live Messenger** feita 100% em Python.

Funciona de verdade: pessoas podem se cadastrar, ficar online, conversar em tempo real, mandar cutucada e mudar status — igual antigamente.

### Plataformas suportadas
- Windows / Linux / macOS (desktop)
- Android
- **iPhone / iPad**
- Web (pode ser instalado como PWA)

Tudo com **um único código Python** no cliente (graças ao Flet).

---

## 🚀 Como rodar localmente

### 1. Clone o repositório

```bash
git clone https://github.com/nexusmcfbr/msn-revival.git
cd msn-revival
```

### 2. Crie o ambiente virtual

```bash
python -m venv venv
source venv/bin/activate          # Linux/macOS
# ou
venv\Scripts\activate             # Windows
```

### 3. Instale as dependências

```bash
pip install -r requirements.txt
```

### 4. Suba o servidor

```bash
cd server
uvicorn main:socket_app --host 0.0.0.0 --port 8000 --reload
```

O servidor vai ficar disponível em `http://localhost:8000`

### 5. Rode o cliente (em outro terminal)

```bash
cd client
python main.py
```

Ou para web:

```bash
flet run main.py --web
```

> **Dica:** Se o servidor estiver em outro computador da rede, edite a variável `SERVER_URL` no arquivo `client/main.py`.

---

## ☁️ Deploy (Produção)

### Opção 1 — Render.com (mais fácil e gratuita)

1. Crie uma conta em [https://render.com](https://render.com)
2. Clique em **New → Web Service**
3. Conecte o repositório `msn-revival`
4. Configure assim:

| Campo              | Valor                                      |
|--------------------|--------------------------------------------|
| Name               | `msn-revival`                              |
| Region             | Oregon (ou o mais próximo)                 |
| Runtime            | Python 3                                   |
| Build Command      | `pip install -r requirements.txt`          |
| Start Command      | `cd server && uvicorn main:socket_app --host 0.0.0.0 --port $PORT` |
| Instance Type      | Free                                       |

5. Em **Environment Variables** adicione (opcional):

```
SECRET_KEY=uma-chave-bem-secreta-qualquer
```

6. Clique em **Create Web Service**

Depois que subir, você vai receber uma URL tipo:
`https://msn-revival.onrender.com`

Agora é só alterar no cliente:

```python
SERVER_URL = "https://msn-revival.onrender.com"
```

---

### Opção 2 — Railway.app

1. Acesse [https://railway.app](https://railway.app)
2. New Project → Deploy from GitHub repo
3. Selecione `msn-revival`
4. Adicione a variável de ambiente `PORT` (Railway já fornece)
5. Start Command:

```bash
cd server && uvicorn main:socket_app --host 0.0.0.0 --port $PORT
```

---

### Opção 3 — VPS (DigitalOcean, Contabo, Oracle Free Tier, etc.)

```bash
# No servidor
git clone https://github.com/nexusmcfbr/msn-revival.git
cd msn-revival
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Rodar em background com nohup ou screen
cd server
nohup uvicorn main:socket_app --host 0.0.0.0 --port 8000 > server.log 2>&1 &
```

Recomendado usar **Nginx** como proxy reverso + HTTPS (Let's Encrypt):

```nginx
server {
    listen 80;
    server_name seu-dominio.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

---

### Opção 4 — Docker (recomendado para produção)

Crie um arquivo `Dockerfile` na raiz:

```dockerfile
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server/ ./server/
WORKDIR /app/server

EXPOSE 8000
CMD ["uvicorn", "main:socket_app", "--host", "0.0.0.0", "--port", "8000"]
```

Depois:

```bash
docker build -t msn-revival .
docker run -d -p 8000:8000 --name msn msn-revival
```

Ou use `docker-compose.yml`:

```yaml
version: "3.8"
services:
  msn:
    build: .
    ports:
      - "8000:8000"
    environment:
      - SECRET_KEY=sua-chave-secreta
    restart: unless-stopped
```

---

## 📱 Build para celular

### Android (APK)

```bash
cd client
flet build apk
```

O APK fica em `build/apk/`.

> Lembre de mudar o `SERVER_URL` no `main.py` para a URL de produção **antes** de gerar o APK.

### iOS (precisa de Mac + conta Apple Developer)

```bash
cd client
flet build ipa
```

---

## 🔧 Configurando o cliente para produção

Abra o arquivo `client/main.py` e altere estas linhas no topo:

```python
SERVER_URL = "https://sua-url-de-producao.com"   # ex: https://msn-revival.onrender.com
SOCKET_URL = SERVER_URL
```

Você também pode usar variável de ambiente:

```bash
export MSN_SERVER_URL=https://msn-revival.onrender.com
python main.py
```

---

## ✨ Funcionalidades (v0.1)

- [x] Cadastro e Login
- [x] Lista de usuários online em tempo real
- [x] Chat privado 1:1
- [x] **Cutucada** (nudge)
- [x] Status: Online / Ausente / Ocupado / Offline
- [x] Indicador de digitando...
- [x] Histórico de mensagens (últimas 50)
- [x] Tema nostálgico inspirado no MSN clássico

### Próximas versões
- Grupos
- Emoticons / Winks animados
- Transferência de arquivo
- Sons clássicos do MSN
- Avatar personalizado
- Notificações push (mobile)

---

## 🏗️ Arquitetura

```
msn-revival/
├── server/          → FastAPI + Socket.IO (backend)
├── client/          → Flet (frontend multiplataforma)
├── assets/          → Imagens e sons
└── README.md
```

- **Backend**: FastAPI + `python-socketio` + SQLite
- **Frontend**: Flet (Flutter under the hood)
- **Comunicação**: WebSocket via Socket.IO

---

## 🤝 Contribuindo

Pull requests são bem-vindos! Vamos matar a saudade do MSN juntos.

---

Feito com ❤️ e muita nostalgia por [nexusmcfbr](https://github.com/nexusmcfbr)
