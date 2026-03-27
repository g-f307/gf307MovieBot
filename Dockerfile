FROM python:3.11-slim-bookworm

# Dependências do sistema + cron
RUN apt-get update && apt-get install -y \
    cron \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Instala dependências Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Instala o Chromium via Playwright
RUN playwright install chromium
RUN playwright install-deps chromium

# Copia o projeto
COPY . .

# Configura o crontab
COPY crontab.txt /etc/cron.d/bots
RUN chmod 0644 /etc/cron.d/bots && crontab /etc/cron.d/bots

# Cria arquivo de log do cron
RUN touch /var/log/cron.log

# Permissão de execução no entrypoint
RUN chmod +x entrypoint.sh

CMD ["./entrypoint.sh"]