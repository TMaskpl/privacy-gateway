#!/usr/bin/env bash
# Test dymny obrazu: build, start z hardeningiem, anonimizacja, praca bez sieci, brak treści w logach.
set -euo pipefail
cd "$(dirname "$0")/.."
export PG_PORT="${PG_PORT:-18088}" PG_PROFILE=logs
P=pgsmoke
cleanup() { docker compose -p $P down -v >/dev/null 2>&1 || true; docker rm -f ${P}-nonet >/dev/null 2>&1 || true; }
trap cleanup EXIT

docker compose -p $P build
docker compose -p $P up -d
for i in $(seq 1 40); do curl -sf "http://127.0.0.1:$PG_PORT/health" >/dev/null && break; sleep 1; done
curl -sf "http://127.0.0.1:$PG_PORT/health" | grep -q '"ner":"on"' || { echo "FAIL health"; exit 1; }

OUT=$(curl -sf -X POST "http://127.0.0.1:$PG_PORT/anonymize" -H 'content-type: application/json' \
  -d '{"text":"Jan Kowalski, PESEL 44051401359, tel. 600 100 200, ul. Kwiatowa 15/3, Katowice"}')
echo "$OUT"
LOGS=$(curl -sf -X POST "http://127.0.0.1:$PG_PORT/anonymize" -H 'content-type: application/json' \
  -d '{"text":"Dec 24 05:02:44 srv-app01 sshd[1]: Failed password for jkowalski from 203.0.113.9"}')
echo "$LOGS"
for secret in srv-app01 jkowalski 203.0.113.9; do echo "$LOGS" | grep -q "$secret" && { echo "FAIL: logs zawiera '$secret'"; exit 1; }; done
curl -sf "http://127.0.0.1:$PG_PORT/" | grep -q "Privacy Gateway" || { echo "FAIL: brak strony podglądu"; exit 1; }
curl -sf "http://127.0.0.1:$PG_PORT/health" | grep -q '"profile":"logs"' || { echo "FAIL: profil"; exit 1; }
for secret in 44051401359 "Kowalski" "600 100 200" "Kwiatowa"; do
  echo "$OUT" | grep -q "$secret" && { echo "FAIL: odpowiedź zawiera '$secret'"; exit 1; }
done

if docker compose -p $P logs 2>&1 | grep -E '44051401359|Kowalski|Kwiatowa'; then echo "FAIL: logi zawierają treść"; exit 1; fi

# praca bez sieci: kontener z --network none, zapytanie od środka
docker run -d --name ${P}-nonet --network none --read-only --tmpfs /tmp --cap-drop ALL \
  --security-opt no-new-privileges:true privacy-gateway:dev >/dev/null
for i in $(seq 1 40); do
  docker exec ${P}-nonet python -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8088/health').read().decode())" 2>/dev/null | grep -q '"ner":"on"' && break
  sleep 1
done
docker exec ${P}-nonet python -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8088/health').read().decode())" | grep -q '"ner":"on"' \
  || { echo "FAIL: brak działania bez sieci"; exit 1; }
docker exec ${P}-nonet id -u | grep -qx 10001 || { echo "FAIL: nie działa jako uid 10001"; exit 1; }

docker images privacy-gateway:dev --format 'rozmiar obrazu: {{.Size}}'
docker stats --no-stream --format 'RAM: {{.MemUsage}}' ${P}-nonet || true
echo "SMOKE OK"
