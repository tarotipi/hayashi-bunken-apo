# paper-manager

林ゼミ（中央大学経済学部・開発経済学）の論文管理Webアプリ。PDF/URLを入れるとGeminiがメタデータ＋9セクション分析を自動生成。A〜D班のメンバーが各自のAPIキーで利用。仕様の原本は `project_v2.md`（低精度モデル製のため、実装が正。乖離はこのファイルと git log を信じる）。

## 起動・確認コマンド

```bash
bash run.sh                        # 起動（.venv自動構築 + uvicorn --reload, port 5050）
bash scripts/smoke.sh              # 修正後のワンコマンド動作確認（API呼ばない・無料）
.venv/bin/python scripts/test_citations.py   # 引用フォーマッタ単体テスト（21件）
```

- `--reload` 付きなので **.py編集は自動反映**。static/templates はブラウザリロードのみでOK
- APIキー: `.env`（gitignore済・ローカル用）とブラウザlocalStorage（メンバー各自）。**キーやpapers.dbをコミットしない**
- 修正を入れたら: smoke.sh → 変更内容ごとに小さくコミット

## 修正指示→どこを触るか

| 修正したいもの | ファイル |
|---|---|
| 見た目・色・レイアウト | `static/style.css`（CSS変数が先頭に集約） |
| UI挙動・カード表示・検索・SSE購読 | `static/main.js`（セクションコメントで区分け） |
| ページ骨格・モーダルHTML | `templates/index.html` |
| Geminiプロンプト・モデル・リトライ | `gemini.py`（`MODEL_META` / `MODEL_ANALYSIS` 定数、`_META_PROMPT` / `_SECTIONS_PROMPT`） |
| 引用フォーマット（本文引用・参考文献） | `citations.py` ＋ **必ず** `scripts/test_citations.py` を更新して実行 |
| APIエンドポイント・SSEイベント | `main.py` |
| PDF抽出・URL/arXiv/CrossRef処理 | `sources.py` |
| DBスキーマ・保存処理 | `db.py`（スキーマ変更時は papers.db のマイグレーションに注意） |

## アーキテクチャ要点（変えるときは影響先を確認）

- **エラー形式は `{"error": "..."}` 固定**（フロントが `data.error` を読む。FastAPI標準の `detail` にしない。バリデーションも `main.py` のハンドラで変換済み）
- **既存APIのURL・レスポンスキーは互換維持**: GET /api/papers, POST /api/upload, PATCH·DELETE /api/papers/{id}。新フィールドは追加のみ
- **SSEイベント列**（POST /api/upload/stream, multipart: pdf or url + han）:
  `paper_created → (pdf) → meta → summary → section×8 → done`／失敗時 `error`。
  フロントは EventSource ではなく fetch+ReadableStream で購読（POSTのため）
- **ストレージ**: `DATA_DIR` 環境変数（デフォルト: プロジェクトdir）配下に papers.db / files/（元PDF）/ thumbs/（1ページ目サムネ）。Railwayではボリュームを DATA_DIR に向ける
- **ゴミ箱**: PATCH `{"trashed": true/false}` で deleted_at を設定/解除。DELETE は完全削除（ファイルも消える）。一覧は `?trash=1` でゴミ箱、`?light=1` で analysis 省略版（一覧表示用）
- **UI**: リスト/ギャラリー切替＋詳細モーダル。一覧は light データ、詳細は `GET /api/papers/{id}` で遅延取得。メモは memo（気づき）＋ notes JSON（question / relation）の3枠
- **Gemini 2段階**: ①メタデータ+テーマ+要約（flash-lite→503時flashフォールバック）②残り8セクションをJSONLストリーム（flash、thinkingデフォルトON）。パーサは `raw_decode` ベース（モデルがJSON内に改行を入れるため行分割禁止）
- **APIキー解決順**: `X-API-Key` ヘッダー > `GOOGLE_API_KEY` 環境変数。サーバーに保存しない
- **DB**: sqlite3直（ORMなし）。meta/analysisはJSON TEXTカラム。起動時に papers.json 自動取込（初回）と引用フォーマット再生成（冪等）が走る
- **引用フォーマット**は `custom-style-en.csl` / `custom-style-ja.csl` の仕様を `citations.py` に直実装。言語は `analysis.language`（Gemini判定）→日本語文字ヒューリスティックの順。**CSLファイル自体・9セクションのJSONスキーマは変更禁止**（project_v2.md指定）

## 既知の注意点

- Gemini flash-lite は503が出やすい → リトライ+フォールバック実装済み（gemini.py）
- `~/Downloads` 直下はmacOS TCCでアクセス拒否されることがある（テストPDFはarXivからDL）
- ポート5050を旧プロセスが掴んでいたら `lsof -i :5050` → kill
- コスト実測（英語論文1本・2026-07）: 約 $0.03（thinkingトークンが2段目出力コストの半分以上）

## 残タスク・ロードマップ

- Railwayデプロイ（papers.dbの永続化設定）
- 読了ステータス・自由タグ・ダークモード・並び替え（project_v2.md「面白いアイデア」「LOW」参照）
- 参考文献エクスポートの混合ソート設定切替
