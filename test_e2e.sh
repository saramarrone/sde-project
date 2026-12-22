#!/usr/bin/env bash
set -e

echo "=== 1. Login Admin ==="
ADMIN_TOKEN=$(curl -s -X POST http://localhost:8001/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "admin123", "role": "admin"}' | python3 -c "import sys, json; print(json.load(sys.stdin)['access_token'])")
echo "Token ottenuto: ${ADMIN_TOKEN:0:20}..."

echo -e "\n=== 2. Invio messaggio valido (Anonimo) ==="
curl -s -X POST http://localhost:8001/api/v1/submit \
  -H "Content-Type: application/json" \
  -d '{"author": "Sara Marrone", "message_text": "Ottima presentazione sull architettura a microservizi!"}' | python3 -m json.tool

echo -e "\n=== 3. Invio messaggio tossico / spam (Atteso 422) ==="
REJECTION_STATUS=$(curl -s -o /tmp/rej.json -w "%{http_code}" -X POST http://localhost:8001/api/v1/submit \
  -H "Content-Type: application/json" \
  -d '{"author": "BotSpam", "message_text": "Visita subito http://malicious-spam.xyz per vincere soldi gratis!"}')
echo "HTTP Status: $REJECTION_STATUS"
cat /tmp/rej.json | python3 -m json.tool

echo -e "\n=== 4. Lettura Bacheca + KPI Admin ==="
curl -s -X GET http://localhost:8002/api/v1/board \
  -H "Authorization: Bearer $ADMIN_TOKEN" | python3 -m json.tool
