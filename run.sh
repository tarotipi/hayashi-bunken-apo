#!/bin/bash
set -e
cd "$(dirname "$0")"

echo "=== 論文管理アプリ 起動 ==="

# .env があれば読み込む（GOOGLE_API_KEY のローカルフォールバック用）
if [ -f .env ]; then
  set -a; source .env; set +a
fi

# venv 準備（初回のみ作成。Homebrew Python 3.12 優先）
if [ ! -d .venv ]; then
  PY=$(command -v /opt/homebrew/bin/python3.12 || command -v python3)
  echo "📦 仮想環境を作成中 ($PY)..."
  "$PY" -m venv .venv
fi

echo "📦 ライブラリ確認中..."
.venv/bin/pip install -r requirements.txt --quiet
echo "   OK"

if [ -z "$GOOGLE_API_KEY" ]; then
  echo ""
  echo "ℹ️  GOOGLE_API_KEY は未設定です。"
  echo "   各自のAPIキーをリクエストヘッダー X-API-Key で渡してください"
  echo "   （フェーズ2で設定画面から入力できるようになります）"
fi

echo ""
echo "🚀 起動します → http://localhost:5050 をブラウザで開いてください"
echo "   終了するときは Ctrl+C"
echo ""

exec .venv/bin/uvicorn main:app --port 5050 --reload
