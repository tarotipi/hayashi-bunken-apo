#!/bin/bash
# 修正後のワンコマンド動作確認。実行: bash scripts/smoke.sh
# サーバー(port 5050)が起動していること（bash run.sh）。Gemini API は呼ばない（無料・高速）。
cd "$(dirname "$0")/.."
PASS=0; FAIL=0
ok()  { PASS=$((PASS+1)); echo "  ✓ $1"; }
ng()  { FAIL=$((FAIL+1)); echo "  ✗ $1"; }

echo "== 1. 引用フォーマッタ単体テスト =="
.venv/bin/python scripts/test_citations.py > /tmp/smoke_cite.log 2>&1 \
  && ok "citations" || { ng "citations"; tail -5 /tmp/smoke_cite.log; }
command -v node > /dev/null && { node scripts/test_reflist.js > /tmp/smoke_reflist.log 2>&1 \
  && ok "reflist（参考文献一括コピー）" || { ng "reflist"; tail -5 /tmp/smoke_reflist.log; }; }
.venv/bin/python scripts/test_duplicates.py > /tmp/smoke_duplicates.log 2>&1 \
  && ok "duplicates（アップロード前の重複判定）" || { ng "duplicates"; tail -5 /tmp/smoke_duplicates.log; }
.venv/bin/python scripts/test_links.py > /tmp/smoke_links.log 2>&1 \
  && ok "links（文献同士の関連付け）" || { ng "links"; tail -5 /tmp/smoke_links.log; }
.venv/bin/python scripts/test_authors.py > /tmp/smoke_authors.log 2>&1 \
  && ok "authors（著者を空にしない保証・画像PDF判定）" || { ng "authors"; tail -5 /tmp/smoke_authors.log; }

echo "== 2. JS/Python 構文チェック =="
command -v node > /dev/null && { node --check static/main.js && node --check static/reflist.js \
  && ok "main.js/reflist.js 構文" || ng "JS構文"; }
.venv/bin/python -c "import main, db, gemini, sources, citations" 2>/tmp/smoke_import.log \
  && ok "Python import" || { ng "Python import"; cat /tmp/smoke_import.log; }

echo "== 3. サーバー応答（http://localhost:5050） =="
if ! curl -s -o /dev/null --max-time 3 http://localhost:5050/api/papers; then
  ng "サーバーが起動していません（bash run.sh で起動してから再実行）"
else
  [ "$(curl -s -o /dev/null -w '%{http_code}' localhost:5050/)" = 200 ] && ok "GET /" || ng "GET /"
  [ "$(curl -s -o /dev/null -w '%{http_code}' localhost:5050/static/main.js)" = 200 ] && ok "GET /static/main.js" || ng "GET /static/main.js"
  curl -s localhost:5050/api/papers | .venv/bin/python -c "import sys,json; json.load(sys.stdin)" \
    && ok "GET /api/papers (JSON)" || ng "GET /api/papers"
  [ "$(curl -s -o /dev/null -w '%{http_code}' -X POST localhost:5050/api/upload)" = 400 ] && ok "POST /api/upload PDF無し→400" || ng "POST /api/upload エラー形式"
  [ "$(curl -s -o /dev/null -w '%{http_code}' -X PATCH localhost:5050/api/papers/xxx -H 'Content-Type: application/json' -d '{}')" = 404 ] && ok "PATCH 不在ID→404" || ng "PATCH 不在ID"
  code=$(curl -s -o /dev/null -w '%{http_code}' -X POST localhost:5050/api/test-key -H 'X-API-Key: INVALID')
  [ "$code" = 401 ] && ok "test-key 無効キー→401" || ng "test-key 無効キー→$code"
fi

echo
[ $FAIL -eq 0 ] && echo "✅ smoke全部OK ($PASS)" || { echo "❌ $FAIL件失敗 / $PASS件成功"; exit 1; }
