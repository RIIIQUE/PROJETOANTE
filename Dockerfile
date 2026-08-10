FROM python:3.11-slim

WORKDIR /app

# Instala as dependências necessárias do Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia todo o código-fonte do projeto
COPY . .

# Expõe a porta 5000 do Flask
EXPOSE 5000

# Executa o servidor Flask
CMD ["python", "backend/app.py"]
