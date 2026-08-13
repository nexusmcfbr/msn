FROM python:3.12-slim

WORKDIR /app

# Instala dependências
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia apenas o servidor (cliente é separado)
COPY server/ ./server/

WORKDIR /app/server

EXPOSE 8000

# Usa a variável PORT se existir (Render/Railway), senão 8000
CMD uvicorn main:socket_app --host 0.0.0.0 --port ${PORT:-8000}
