# paper-manager — Project Brief v2

## プロジェクト概要
林ゼミ（中央大学経済学部・開発経済学）の論文管理Webアプリ。
PDFまたはURLを入れるとGemini APIがメタデータ＋9セクション分析を自動生成。
A〜D班4班・複数メンバーが各自のAPIキーで無料利用。最終的にオンラインデプロイ。

---

## 現在の状態（as-is）

### スタック
- Backend: Python / Flask（app.py 179行）
- Frontend: バニラHTML/CSS/JS（index.html 318行）
- Storage: ローカル papers.json
- AI: Google Gemini API（gemini-2.5-flash-lite）
- PDF抽出: PyMuPDF (fitz)

### 実装済み機能
- PDFドラッグ＆ドロップ → Geminiでメタデータ自動抽出
- 班（A/B/C/D）タグ付け・フィルター
- 本文引用コピー・参考文献コピー（カスタムフォーマット）
- メモ欄（デバウンス自動保存）
- 論文削除

### 既知の問題
- APIキーがサーバー環境変数依存 → 多人数利用不可
- papers.jsonはローカル専用 → デプロイ時にDBが必要
- Flaskは同期処理のため、PDF解析中にUI がフリーズする

---

## スタック移行方針（to-be）

### Backend: Flask → FastAPI（必須移行）

理由：
- FastAPIはASGI/非同期で、PDF処理中も他リクエストをブロックしない
- SSE（Server-Sent Events）でGemini応答をリアルタイムストリーミングできる
  → 「解析中...」ではなく、セクションが順番に埋まる体験になる
- 型ヒント＋Pydanticで自動バリデーション、自動APIドキュメント生成
- パフォーマンス：Flask 2,000〜3,000 req/s → FastAPI 15,000〜20,000 req/s

```
pip install fastapi uvicorn[standard] python-multipart
```

起動コマンド変更：
```
# 旧：python3 app.py
# 新：uvicorn main:app --port 5050 --reload
```

### Storage: papers.json → SQLite（デプロイ前に移行）

- SQLite はファイル1つで動く、Railwayでも永続化可能
- ORM: SQLModel（FastAPI作者製、型安全）
- papers.json との後方互換：初回起動時に自動マイグレーション

### Frontend: バニラJS（現状維持 → 段階的に改善）

- フレームワーク不使用のまま、パフォーマンスを最優先
- アニメーションは transform/opacity のみ（reflow不要）
- SSEを受け取ってリアルタイムでUIに反映

### Deployment: Railway

- FastAPI + SQLite で1コマンドデプロイ
- 月$5以下（無料$5クレジットあり）

---

## 機能要件（to-be）

### 優先度 HIGH（まず全部実装する）

#### 1. APIキーをUIから入力

- ヘッダー右上に歯車アイコン → 設定モーダル
- GOOGLE_API_KEY を入力 → **localStorage に保存**（サーバー送信しない）
- アップロード時にリクエストヘッダー `X-API-Key` で渡す
- バックエンドで /api/test-key エンドポイントを用意（疎通確認）
- キー未設定時は設定モーダルを自動表示

#### 2. 入力ソース：PDF と URL の両対応

PDF の場合：
- ドラッグ＆ドロップ or ファイル選択
- PyMuPDF でテキスト抽出 → Gemini へ

URL の場合：
- URLを入力欄に貼り付け
- httpx で非同期フェッチ → HTML → BeautifulSoup でテキスト抽出
- または arXiv / DOI URL を検出して専用パーサーを使う
  - arXiv: `https://export.arxiv.org/abs/{id}` でXML取得
  - DOI: CrossRef API `https://api.crossref.org/works/{doi}` でメタデータ取得（無料）

#### 3. 9セクション分析の自動生成

Geminiへのプロンプト（日英両対応）：

```
以下の論文（{言語で記述}）について、指定のJSON形式で分析してください。

{
  "metadata": {著者・年・誌名・DOI・ページ数},
  "theme_oneword": "テーマ一言",
  "simple_summary": "小学生でもわかる500文字以内の要約",
  "keywords": [{"word": "...", "proposer": "...", "year": "...", "context": "..."}],
  "abstract_analysis": "アーギュメント・RQ・背景・方法論・学術的位置づけを一つなぎの文章で",
  "argument_structure": "なぜ→なぜ を矢印で可視化したテキスト",
  "paragraph_by_paragraph": [{"page_range": "...", "thesis": "...", "figures": "...", "rationale": "..."}],
  "methodology": "現地調査・データ収集・分析手法の詳細",
  "conclusion": "結論と今後の展望",
  "highlights": "発見・知見・意外な点",
  "critical_evaluation": "限界・反論・未解決論点",
  "source_type": "journal|book|chapter|webpage",
  "language": "ja|en"
}
```

言語判定：Geminiに自動判定させる（プロンプトは常に日本語で、出力は日本語で）

#### 4. カードのビュー切替

各論文カードに3つのビュー（タブ切替）：

- **サマリービュー**（デフォルト）：theme_oneword + simple_summary + コピーボタン
- **フルビュー**：セクション0〜9を全部展開
- **引用ビュー**：本文引用 + 参考文献リスト形式

ビュー状態は localStorage に保存（次回も同じビューで開く）

#### 5. 参考文献リスト一括エクスポート

- 「参考文献リストをコピー」ボタン（ページ上部）
- 全件 or フィルター中のもの
- ABC順（first author の last name でソート）
- 英語論文：custom-style-en.csl の形式
- 日本語論文：custom-style-ja.csl の形式
- 両方混在時：英語先・日本語後 or 混合ABC順（設定で切替）

引用フォーマット詳細（CSLファイルを読んで実装）：

英語論文（custom-style-en.csl）：
- 1st author: Last, F. M.（inverted）
- 2nd+ authors: F. M. Last（normal order）
- 4人以上: first 3 + et al.
- Journal: Last, F. M., Year, "Title," *Journal*, Vol, Issue, pp.X-Y.

日本語論文（custom-style-ja.csl）：
- 著者区切り：・
- 3人以上: 第1著者 + 他
- in-text: （山田 他 2023）
- 文献リスト: 山田 太郎・鈴木 花子 2023 「タイトル」『ジャーナル』5(3): 10-20

#### 6. SSEでリアルタイム進捗表示

- FastAPI の EventSourceResponse を使用
- アップロード後、カードがスケルトン状態で出現
- Gemini分析の各セクションが完了するたびにリアルタイムでUIに反映
  1. メタデータ → カードのタイトル・著者が埋まる
  2. テーマ一言・超簡単要約 → サマリービューが埋まる
  3. 残り7セクション → フルビューが順番に埋まる
- ストリーミング中はカードに「解析中...」インジケーター

#### 7. 検索

- タイトル・著者・キーワード・メモをリアルタイム検索（クライアントサイドJS）
- 班フィルターと組み合わせ可能
- 検索ワードにマッチした箇所をハイライト表示

---

### 面白いアイデア（GitHubリサーチより）

取り入れたいもの：

**CrossRef / arXiv 自動補完**
- URLや DOI を貼るだけでメタデータ取得（Gemini不要）
- `https://api.crossref.org/works/{doi}` は無料・制限なし
- PDF不要で論文を登録できる

**読了ステータス**
- 未読 / 読中 / 読了 の3ステータス
- カードに色バッジで表示
- 「読んだことにする」ボタン1クリック

**D班フィルター + タグ**
- 班（A/B/C/D）に加えて自由タグ（例：「フィールド研究」「計量」「RANAS」）
- タグはメンバー全員で共有

**参考文献ネットワーク（将来的に）**
- この論文が引用しているものを自動検出
- 「被引用論文を一括追加」ボタン

---

### 優先度 LOW（ビジュアル強化フェーズで）

- ダークモード
- カードの並び替え（登録順/著者名順/年順）
- 論文同士のリレーション（「この論文を参照している」）
- Anki export（キーワード解説をフラッシュカード化）
- Zotero連携（将来的に）

---

## UIの方針

**優先順位**
1. スルスル動く（アニメーションは transform/opacity のみ、JS はデバウンス徹底）
2. 使いやすい・メモがしやすい（Notion的ミニマル）
3. 見やすい（情報密度が高いが散らかっていない）
4. かっこいい（最後のフェーズ）

**コンポーネント設計**
- カード：サマリー・フル・引用の3タブ
- ヘッダー：固定、検索＋フィルター＋設定を1列に
- スケルトンローディング：カードがフワッと出てから内容が埋まる
- メモ：自動保存（800msデバウンス）、Ctrl+Enter で明示保存

---

## ファイル構成（移行後）

```
paper-manager/
├── main.py               ← FastAPI backend（app.pyから移行）
├── models.py             ← SQLModel定義
├── database.py           ← DB接続・初期化
├── csl/
│   ├── custom-style-en.csl
│   └── custom-style-ja.csl
├── static/
│   └── main.js           ← フロントエンドJS（index.htmlから分離）
├── templates/
│   └── index.html        ← ほぼ空、main.jsを読む
├── papers.db             ← SQLiteファイル
└── uploads/              ← 一時保存（処理後に削除）
```

---

## Fableへの実装指示

### 読むべきファイル（最初に全部読む）
1. `app.py`（現行バックエンド）
2. `templates/index.html`（現行フロントエンド）
3. `csl/custom-style-en.csl`
4. `csl/custom-style-ja.csl`
5. `papers.json`（データ構造の確認）
6. このファイル（project.md）

### 実装の順番

**フェーズ1：バックエンド移行**
1. `app.py`（Flask）→ `main.py`（FastAPI）に移行
2. `papers.json` → `papers.db`（SQLite/SQLModel）に移行
3. SSEエンドポイント `/api/upload/stream` を追加
4. URL入力エンドポイント `/api/upload/url` を追加
5. `/api/test-key` エンドポイントを追加
6. 既存エンドポイントのURL・レスポンス形式は変えない

**フェーズ2：フロントエンド強化**
1. APIキー設定モーダル（localStorage保存）
2. PDF/URL切替の入力UI
3. カードの3タブビュー（サマリー・フル・引用）
4. スケルトンローディング
5. SSEでリアルタイム更新
6. 検索機能
7. 参考文献一括エクスポート（ABC順）

**フェーズ3：CSL引用フォーマット**
1. `csl/custom-style-en.csl` をパースして英語引用を生成
2. `csl/custom-style-ja.csl` をパースして日本語引用を生成
3. 混在する場合はlanguageフィールドで自動判定

### 禁止事項
- 既存APIエンドポイントのURL変更（GET /api/papers, PATCH /api/papers/{id}, DELETE /api/papers/{id}）
- CSLファイルの引用フォーマット変更
- 9セクションのフォーマット変更
