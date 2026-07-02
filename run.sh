#!/bin/bash
set -e

echo "=== 論文管理アプリ 起動 ==="

# GOOGLE_API_KEY チェック
if [ -z "$GOOGLE_API_KEY" ]; then
  echo ""
  echo "❌ GOOGLE_API_KEY が設定されていません。"
  echo "   以下を実行してから再度 bash run.sh してください："
  echo ""
  echo "   export GOOGLE_API_KEY='AIzaSy...'"
  echo ""
  exit 1
fi

# ライブラリインストール（初回のみ時間がかかります）
echo "📦 ライブラリ確認中..."
pip3 install flask pymupdf google-genai --quiet 2>/dev/null || \
pip3 install flask pymupdf google-genai --quiet --break-system-packages
echo "   OK"

echo ""
echo "🚀 起動します → http://localhost:5050 をブラウザで開いてください"
echo "   終了するときは Ctrl+C"
echo ""

python3 app.py
