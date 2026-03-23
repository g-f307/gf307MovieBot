#!/bin/bash

# Exporta as variáveis de ambiente para o cron enxergar
printenv | grep -v "no_proxy" >> /etc/environment

# Inicia o cron em segundo plano
service cron start

# Inicia o bot_telegram.py como processo principal
/usr/local/bin/python /app/bots/bot_telegram.py