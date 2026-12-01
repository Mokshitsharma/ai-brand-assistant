#!/usr/bin/env bash
# cURL walkthrough: two brands, chat in each, switch back, fetch context.
# Usage: BASE_URL=https://your-app.vercel.app ./scripts/demo.sh   (default http://localhost:8000)
set -euo pipefail
BASE_URL="${BASE_URL:-http://localhost:8000}"
J='Content-Type: application/json'
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1

py_get() { python -c "import sys,json; print(json.load(sys.stdin)$1)"; }
chat() {
  echo; echo ">>> [$1] $3"
  curl -sS --max-time 120 -X POST "$BASE_URL/chat" -H "$J" \
    -d "$(python -c 'import json,sys; print(json.dumps({"brand_id": sys.argv[1], "message": sys.argv[2]}))' "$2" "$3")" \
    | python -c "import sys,json; d=json.load(sys.stdin); print(d.get('response', d)); s=d.get('state',{}); print('--- state v%s | name: %s | tagline: %s | audience: %s | constraints: %s' % (s.get('version'), s.get('selected_name'), s.get('tagline'), s.get('target_audience'), s.get('constraints')))"
}

echo "== health"; curl -sS --max-time 120 "$BASE_URL/health"; echo

echo "== create brands"
A=$(curl -sS --max-time 120 -X POST "$BASE_URL/brands" -H "$J" -d '{"name": "Fitness Brand"}' | py_get "['id']")
B=$(curl -sS --max-time 120 -X POST "$BASE_URL/brands" -H "$J" -d '{"name": "Kids Toys Brand", "description": "Wooden toys"}' | py_get "['id']")
echo "A=$A"; echo "B=$B"

chat A "$A" "I want a fitness brand"
chat A "$A" "Make it more premium"
chat B "$B" "I want a brand for eco-friendly wooden toys for toddlers"
chat B "$B" "Make it more playful"
chat A "$A" "Give me one more name option"

echo; echo "== list brands"; curl -sS --max-time 120 "$BASE_URL/brands"; echo
echo; echo "== context of B (must contain nothing about fitness)"
curl -sS --max-time 120 "$BASE_URL/brands/$B/context" | python -c "import sys,json; d=json.load(sys.stdin); t=json.dumps(d).lower(); print(json.dumps(d['state'], indent=2)); print('LEAK CHECK:', 'FAIL' if any(w in t for w in ('fitness','gym','workout')) else 'PASS (no fitness terms in brand B)')"

echo; echo "== delete brand A (cascade) and confirm brand B is untouched"
BEFORE=$(curl -sS --max-time 120 "$BASE_URL/brands/$B/context" | python -c "import sys,json; d=json.load(sys.stdin); print(d['message_count'], d['state']['version'])")
curl -sS --max-time 120 -o /dev/null -w "DELETE /brands/A -> %{http_code}\n" -X DELETE "$BASE_URL/brands/$A"
curl -sS --max-time 120 -o /dev/null -w "GET /brands/A after delete -> %{http_code}\n" "$BASE_URL/brands/$A"
AFTER=$(curl -sS --max-time 120 "$BASE_URL/brands/$B/context" | python -c "import sys,json; d=json.load(sys.stdin); print(d['message_count'], d['state']['version'])")
echo "brand B (messages, version) before=$BEFORE after=$AFTER: $([ "$BEFORE" = "$AFTER" ] && echo PASS || echo FAIL)"
[ "${KEEP_B:-0}" = 1 ] || curl -sS --max-time 120 -X DELETE "$BASE_URL/brands/$B" -o /dev/null
