# paper-manager

林ゼミ（中央大学経済学部・開発経済学）の論文管理Webアプリ。PDF/URLを入れるとGeminiがメタデータ＋9セクション分析を自動生成。A〜D班のメンバーが各自のAPIキーで利用。仕様の原本は `project_v2.md`（低精度モデル製のため、実装が正。乖離はこのファイルと git log を信じる）。**GitHub `tarotipi/hayashi-bunken-apo`（Public）に連携済み・Railway自動デプロイ済み**（mainへpushで本番反映）。

## ⚠️ 絶対に守る不変条件（変更前に必ず読む）

これを破ると本番が壊れる/情報が漏れる。低コストで安全に作業するための固定ルール：

1. **機密をコミットしない**：リポジトリは**Public**。`.env`・`papers.db`・APIキー・`ACCESS_CODE`の実値をコード/コミットに絶対に含めない（全て`.gitignore`済み or 環境変数）。新規の秘密情報も同様。
2. **APIエラー形式は `{"error": "..."}` 固定**（`err()`を使う）。FastAPI既定の`{"detail":...}`にしない。フロントが`data.error`を読む。
3. **SSEイベント順**（`/api/upload/stream`）：`paper_created → (pdf) → meta → summary → section×8 → done`／失敗時`error`。順序・名前を変えない。
4. **引用ルールの正は `参考文献書き方.pdf`（2026-05-14・林光洋「文献リスト・引用スタイルガイド(暫定版)」）だけ**。それ以前の資料（巻末参考文献について.pdf / 2019マニュアル / 先輩実例 / CSL）は**破棄済み・参照禁止**。変更したら必ず `scripts/test_citations.py`（ガイドの例文がそのまま期待値）を更新して実行。
5. **セキュリティ3点を新規コードでも踏襲**：href生成は`safeHref()`（http/https/mailto以外を無効化）／外部URL取得は`sources._assert_safe_url()`（内部IP拒否・リダイレクト再検証）／`ACCESS_CODE`環境変数があれば`access_gate`ミドルウェアで`/api/*`を保護。
6. **変更後は必ず全テスト**：`bash scripts/smoke.sh` ＋ `scripts/test_citations.py` ＋ `scripts/test_sources.py` ＋ `node scripts/`相当のアポlogic（あれば）。全緑を確認してからコミット。
7. **自分が作ったテストデータは消す**（ユーザーの実データ17件+は消さない。テスト論文はidをファイルに控えてから削除）。
8. **既存の挙動・API・UIを勝手に作り直さない**。ユーザー要望の範囲だけ最小変更。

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
| 著者が取れない・画像PDF | `gemini.py`（`ensure_authors` / `extract_authors_fallback` / `_contents`）＋ `sources.is_text_poor` ＋ `scripts/test_authors.py` |
| 引用フォーマット（本文引用・参考文献） | `citations.py` ＋ **必ず** `scripts/test_citations.py` を更新して実行 |
| 参考文献一括コピー（並び順・見出し・a/b添字） | `static/reflist.js` ＋ `scripts/test_reflist.js`（node実行） |
| メモ3枠（事実/疑問/やること）・関連文献 | `static/main.js`（memoView / linksView）＋ `db.py` links ＋ `scripts/test_links.py` |
| AI補完・未確認マーク | `gemini.py: enrich_meta`（検索グラウンディング）・main.py `/enrich`・main.js `runEnrich` |
| サイドバー・ナビ | 両テンプレートの `#sidebar` + style.css（YouTube風レール） |
| APIエンドポイント・SSEイベント | `main.py` |
| PDF抽出・URL/arXiv/CrossRef処理 | `sources.py` |
| DBスキーマ・保存処理 | `db.py`（スキーマ変更時は papers.db のマイグレーションに注意） |
| アポ管理のUI | `static/appt.js`・`static/appt.css`・`templates/appointments.html` |
| アポ管理のAPI・ステータス判定 | `appointments.py`（/api/appt）・`appt_db.py` |
| 班デザイン（名前/色/アイコン/カバー） | `static/teams.js`（両ページ共通・window.Teams）・`db.py teams`・`main.py /api/teams` |
| 班の共有リンク | `static/links.js`・`appointments.py links_router`（/api/links） |

## アーキテクチャ要点（変えるときは影響先を確認）

- **エラー形式は `{"error": "..."}` 固定**（フロントが `data.error` を読む。FastAPI標準の `detail` にしない。バリデーションも `main.py` のハンドラで変換済み）
- **既存APIのURL・レスポンスキーは互換維持**: GET /api/papers, POST /api/upload, PATCH·DELETE /api/papers/{id}。新フィールドは追加のみ
- **重複検知**: UIは送信前に POST `/api/upload/duplicates` でゴミ箱も照合（meta.urlのホスト大小・末尾/・#・utm_*を無視、元PDFはSHA-256）。外部取得・Gemini・DB更新なし。重複時は選択、判定失敗時は送信続行。`scripts/test_duplicates.py` はsmokeに含む。
- **SSEイベント列**（POST /api/upload/stream, multipart: pdf or url + han）:
  `paper_created → (pdf) → meta → summary → section×8 → done`／失敗時 `error`。
  フロントは EventSource ではなく fetch+ReadableStream で購読（POSTのため）
- **ストレージ**: `DATA_DIR` 環境変数（デフォルト: プロジェクトdir）配下に papers.db / files/（元PDF）/ thumbs/（1ページ目サムネ）。Railwayではボリュームを DATA_DIR に向ける
- **ゴミ箱**: PATCH `{"trashed": true/false}` で deleted_at を設定/解除。DELETE は完全削除（ファイルも消える）。一覧は `?trash=1` でゴミ箱、`?light=1` で analysis 省略版（一覧表示用）
- **UI**: リスト/ギャラリー切替＋詳細モーダル（タブ: メモ/フル/引用）。一覧は light データ、詳細は `GET /api/papers/{id}` で遅延取得。メモ3枠は **事実 / 疑問 / やること**（保存キー: memo列 ＋ notes JSON の question・todo。旧 relation は廃止＝関連性は下の links が担当。旧fact/why/conceptualizationのラベルは廃止）。事実欄はダブルクリックで根拠原文（notes.quote）を貼れる
- **関連文献（links）**: 「この文献の参考文献に載っていた」等の資料同士のつながり。`papers.links` JSON配列 `[{id, note, title, added_at}]`。**片方向保存**（A→B）で、逆向き（Bを参照している文献）はDBに持たず一覧をスキャンして表示。titleは保存時のスナップショット（相手がゴミ箱でも名前を出すため）。API: POST `/api/papers/{id}/links`（target_id, note）／DELETE `/api/papers/{id}/links/{target_id}`。完全削除時は `db._purge_links_to()` が他文献の参照も掃除する。テスト: `scripts/test_links.py`（一時DATA_DIRで実行・本番DBを汚さない）
- **author_kana（第1著者の読み）**: 日本語文献を巻末で「あいうえお順」に並べるためのフィールド（漢字では読み順にできない。例: JICA→ジャイカの位置）。1段目のGeminiが日本語文献のときだけ返す（追加コールなし）／メタ編集・AI補完でも埋められる。引用文字列そのものには使わない（並び順専用）
- **トークン節約方針（ユーザー指示・重要）**: ①非論文(doc_kind≠paper)は8セクション解析をスキップし1段目のkey_pointsで完結 ②アップロードのmode=lightで2段目省略、後追いは `POST /api/papers/{id}/analyze/stream` ③要約は200字以内。新機能追加時もGemini呼び出し回数・出力量を増やさないこと。**例外は引用の正しさ**（ユーザー指示: 「かんたん」でも完璧な参考文献を出す）＝著者が取れなかったときの追加1コールと画像PDFのvision入力は許容する（通常のアップロードでは走らない/増えない）
- **doc_kind / emoji / display_tags / key_points** は1段目のJSONで一括取得（追加コールしない）。tags列（表示用2ワード、PATCHで編集可）
- **PATCH meta**（部分マージ・許可キーのみ）で手動メタデータ補完→引用文字列は自動再生成。PDFは既定inline表示（?dl=1でDL）
- **Gemini 2段階**: ①メタデータ+テーマ+要約（flash-lite→503時flashフォールバック）②残り8セクションをJSONLストリーム（flash、thinkingデフォルトON）。パーサは `raw_decode` ベース（モデルがJSON内に改行を入れるため行分割禁止）
- **画像主体PDFはPDF本体をGeminiに読ませる（vision）**: スキャン資料・デザインされたファクトシートはPyMuPDFでテキストが取れない（実例: RANASのファクトシートは2ページで79文字）。`sources.is_text_poor()`（300字未満）が真なら `gemini.extract_meta(..., pdf_bytes=...)` / `stream_sections(..., pdf_bytes=...)` にPDFを同梱し、表紙・ロゴから著者や組織を読ませる。**これを入れる前は著者ゼロ→巻末が「2023, "タイトル"」と年から始まっていた**
- **著者は絶対に空にしない**（`main._ensure_authors`）: ①1段目で取れなければ著者だけを聞き直す軽い1コール（`gemini.extract_authors_fallback`。通常のアップロードでは走らないのでトークンは増えない。画像PDFは表紙に著者が印刷されているので、組織名で妥協する前にこれを試す）②それでもダメなら `gemini.ensure_authors()` が publisher → journal → HTMLのサイト名 の順で発行組織名を著者に据える（レギュの「個人著者が無ければ発行組織名」）。推定で埋めたら `_uncertain` に入れて「未確認」バッジを出す。壊れた既存データは `scripts/repair_authors.py --apply` で修復（PDFを読み直す・1件1コール）
- **PDF直アップ時、Geminiが推測したトップページURLは捨てる**（`sources.is_homepage_url()`）。残すと巻末がパターン②になり「（https://www.ranas.ch/：…取得）」という無意味なURLが付くため
- **APIキー解決順**: `X-API-Key` ヘッダー > `GOOGLE_API_KEY` 環境変数。サーバーに保存しない
- **DB**: sqlite3直（ORMなし）。meta/analysisはJSON TEXTカラム。起動時に papers.json 自動取込（初回）と引用フォーマット再生成（冪等）が走る
- **引用フォーマットの正は `参考文献書き方.pdf`（2026-05-14、林光洋）のみ**。テストはガイドの例文25件をそのまま期待値にしてある（`scripts/test_citations.py` が全緑＝ガイドを100%再現）。要点:
  - 本文中引用は**カンマ無し**: en `(Smith 2020)` / `(Smith 2020: 15)` ／ ja `（山田 2020）`（全角カッコ）。2人 `and`・`・`／3人以上 `et al.`・`他`。文中形は en `Smith (2020)`（半角スペースあり）/ ja `速水（1995）`
  - 巻末は**日本語文献も半角カンマ区切り**「著者, 年, …」で、**「年」を付けない**（`速水佑次郎, 1995, 『開発経済学』, 東京: 創文社.`）
  - 巻号は en `Vol. 190, No. 3` / ja `第64巻第2号`。片方しか無ければその情報だけ。ページは `pp. 195-225`（pp. の後に半角スペース）
  - イタリック（`*〜*`）は**英語の書籍名・雑誌名のみ**。日本語は『』（書籍・雑誌）と「」（論文・記事）
  - **URLは「Web上でのみ入手できる資料」だけ**。書籍・通常のジャーナル論文・編書論文には付けない。付ける場合は同じ行に `, (URL: Retrieved on 14 May 2026).`（改行しない）。**DOIは使わない**
  - source_type は9種: journal / book / chapter / report / working_paper / thesis / webpage / database / news。それぞれ書式が違う（citations.py `_segments`）
  - メタは `place`（出版地）`editor`（編者）`series`（WPシリーズ・学位論文種別）も使う
  - **著者4人以上は3人＋et al.（ja は「他」）**＝ユーザー確認済み（ガイドは本文中引用しか規定していない）
  - 個人著者が無ければ発行組織名（Unknown禁止）。組織を人名に誤変換しない（`The Manila Times` → `Times, T. M.` にしない。citations.py `_is_org`）
- **参考文献一括コピーは `static/reflist.js`**（DOM非依存、テストは `node scripts/test_reflist.js`・smoke.sh組み込み済み）。ガイド3.2(1)/1.2(2)準拠:
  - 日本語文献 → 英語文献 の順。両方あれば【日本語文献】/【英語文献】の見出し
  - 日本語文献内は「**日本語著者（author_kana の読みであいうえお順）→ アルファベット表記の組織著者（ABC順）**」（例: 秋田→大野→速水→JICA）。英語文献内はABC順
  - **同一著者は新しい文献を先に置く**（発行年の降順）
  - 同一著者・同一年は `2024a, 2024b`（コピー時に自動付与。DBのreference自体には付かない）
  - **1文献＝1行**（空行を挟まない）。コピー時は `citationToHtml` が1行ずつ `<div>` で包むので、**Wordに貼ると文献ごとに独立した段落**になる
- **字下げはやらない**（ユーザー方針）: ぶら下げインデントはWord側の作業。コピー文字列にインデントを混ぜない
- **書誌情報は「推測しない経路」を最優先する**（`sources.resolve_url`。これを怠ってPubMedの著者が"PubMed"、ResearchGate経由で"Mirzaei_Alavijeh"になる事故が起きた）:
  1. arXiv API → 2. URL内のDOI → CrossRef → 3. **ScienceDirectのPII**（`/pii/S…`）→ `sources.pii_to_doi()` がCrossRefの`alternative-id`でDOIに変換 → CrossRef（**403のページを一度も開かずに解決できる**）→ 4. ページの **`citation_*` メタタグ**（`sources.extract_citation_meta()`。PubMed/Springer/Wiley/J-STAGE等が正しい書誌情報を機械可読で公開している。DOIがあればCrossRefで裏取り）→ 5. どれも無ければGeminiに任せる
  - `fetch_url_general` の戻り値は `(text, pdf, citation_meta)` の3つ
- **bot拒否サイトの救済**: URL取得が403等で弾かれたら（ChatGPT/Geminiでは開けるのにアプリで開けないケース）、`gemini.meta_from_url()` がGoogle検索グラウンディングでメタデータを取り、**さらに `main._verify_with_crossref()` がDOI／タイトルでCrossRefを引き直して確定させる**（AIの推測をそのまま使わない）。本文が無いので8セクション解析は不可だが、参考文献と要約は作れる
- **リッチコピー**: main.js copyCitation が text/html（*〜*→<i>）+ text/plain（アスタリスク除去）を同時書き込み。引用系コピーは必ずこれを使う
- **URLアップロードは入力URLを常に保存**（Geminiの推測urlで上書きしない）。外部取得はブラウザUA（sources.py `_HTTP`）。bot拒否(403)は `BlockedError`→PDF直アップロード案内
- **班デザイン**: teams.js が起動時に `/api/teams` を読み CSS変数(--a等)と班名(フィルターチップ)を全体反映。特定班フィルター中は `#team-banner` にバナー。画像は `/team-assets/{han}_{icon|cover}.{ext}`。`?design=1` で設定モーダル直開き
- **アポ**: 属性は kind(org/person)→attribute(プリセット+自由記述、attrCustomフラグで管理)。団体のみ people(担当者JSON)を表示。approach/referrer列は残置だが未使用。place列も後方互換で残置（UI/enrich/promptからは削除済み）
- **組織著者の判定**: sources.pyがHTML取得時に<title>/h1/パンくず/ロゴaltを「ページの主体情報」として本文冒頭に付与し、sidebar/related/partner等のリンク集ブロックは除去してからGeminiに渡す。Geminiはauthors/publisherの組織名採用時にこの主体情報を最優先し、確信が持てなければ`uncertain_fields`を返す→`gemini.apply_uncertain()`が`meta._uncertain`へ反映（既存の未確認バッジ機構を再利用）。`gemini.sanitize_unknown()`がプロンプト違反で稀に返る文字通りの"Unknown"を除去し自動でuncertain化する安全策
- **タイトルのサイト名分離**: `sources._split_title_sitename()`が`<title>`の「記事タイトル | サイト名」形式を`og:site_name`ヒント（無ければ「サイト名は末尾」慣習）で分離。h1があればそちらをtitleとして優先し、分離したサイト名は著者/出版社判定にも活用される
- **AI補完**: POST `/api/papers/{id}/enrich`（Google検索グラウンディング・ユーザー起動）。空フィールドのみ埋め、低確信は `meta["_uncertain"]` に記録→フロントで控えめな「未確認」バッジ→手動編集で解除。9セクションのJSONスキーマは引き続き変更禁止
- **アポ管理（/appointments）**: フィールドワークの人まわり管理。papers機能とは完全分離（appt_db.py / appointments.py / appt.js。既存ファイルへの変更はヘッダーのリンク1個とルート1個のみ）。Gemini不使用。
  - ステータスは事実から自動判定: 過去面談or議事録→面談済み / 未来面談→アポ確定 / 接点イベントあり→連絡中 / なし→未着手。`status_override`で手動上書き（""で自動に戻る）
  - 一覧は緊急度順（今週×準備未完了が最上位）。今週=月曜始まりの日曜まで。面談作成で定番準備タスク3件が自動挿入
  - 議事録は生テキストをそのまま保持（将来のAI整形用に加工禁止）。UIの単純さ最優先＝項目・状態を増やさない（ユーザー方針）

## 既知の注意点

- Gemini flash-lite は503（一時過負荷）が出やすい → リトライ実装済み（gemini.py）。503でのみflashへフォールバック
- **無料枠は非常に小さい（実測で確認・重要）**: `gemini-2.5-flash` / `gemini-2.5-flash-lite` とも**1日20リクエスト/モデル/プロジェクト**（APIキー単位）。ドキュメントや検索結果には250〜1500RPD等の数字も出るが、本プロジェクトのキーでは実際に20/日で429が発生し、60秒待っても回復しないことを確認済み＝真の日次上限（Googleが返す`retryDelay`は数十秒だが日次枠には無意味）。
  - full modeは1本＝flash-lite 1回+flash 1回＝**実質1日10本が上限**、light modeは flash-liteのみで**1日20本が上限**（1人のキーあたり）
  - 429が出たら `gemini.is_quota_exhausted(e)` で日次上限か判定し、即座に諦めてこれ以上枠を消費しない（gemini.py の `_with_retry`）
  - 100本規模の運用や複数人の同時利用には**課金設定（Google Cloud Billingを有効化＝Tier 1）が実質必須**。Tier1は従量課金だが下記の通り安い
  - 複数人デプロイ時は各自が別のAPIキー（別プロジェクト）を使うので、この上限は**個人ごと**にリセットされる（1人が使い切っても他の人は影響しない）
- `~/Downloads` 直下はmacOS TCCでアクセス拒否されることがある（テストPDFはarXivからDL）
- ポート5050を旧プロセスが掴んでいたら `lsof -i :5050` → kill
- コスト実測（英語論文1本・2026-07、Tier1課金前提）: full mode 約$0.03、light mode 約$0.001（thinkingトークンが2段目出力コストの半分以上）

## デプロイ（Railway想定）

**「デバッグのたびに毎回デプロイ」は不要**。ローカルは`DATA_DIR`未設定時にプロジェクト直下のsqliteを使うので、本番のデータとは完全に別物。ローカルで納得いくまで試してから、まとめてpush/デプロイすればよい。

1. Railwayでプロジェクト作成 → このリポジトリを接続（`Procfile`で`web: uvicorn main:app --host 0.0.0.0 --port $PORT`起動）
2. **永続ボリュームを1つ追加し、環境変数`DATA_DIR`をそのマウントパスに設定**（papers.db・PDF・サムネ・班画像が消えないように。設定しないとデプロイのたびにデータが飛ぶ）
3. **環境変数`GOOGLE_API_KEY`は設定しない**。設定すると全員がそのキーを共有してしまい「各自のAPIキーを使う」設計が崩れる（フロントのlocalStorageに各自保存する運用のまま）
4. 任意：`ACCESS_CODE`環境変数を設定すると、URLを知っているだけの部外者を弾く簡易ゲートが有効になる（下記「セキュリティ」参照）。設定しなければ今まで通り無認証
5. 以降は「ローカルでrun.sh起動→動作確認→まとまったらgit push（Railwayが自動デプロイ）」を繰り返す

## セキュリティ

- **各自のGemini APIキーはブラウザのlocalStorageにのみ保存され、リクエストヘッダで都度送るだけでサーバーには一切保存されない**。他人のキーが漏れる経路は無い
- ただし**GeminiキーはAI解析専用で、アプリ自体へのアクセス制御には使われていない**。デフォルトでは`PATCH`/`DELETE`含む全APIに認証が無く、デプロイ後はURLを知っている人なら誰でも全データを読み書き・削除できる。気になる場合は環境変数`ACCESS_CODE`を設定すると、班全体で共有する合言葉を1回だけブラウザに保存するオプトインの簡易ゲートが有効になる（`main.py: access_gate`ミドルウェア、`static/access.js`）。ログイン画面は無く、未設定時の挙動には一切影響しない
- 共有リンク・ミーティングURL等のhref生成は`safeHref()`（http/https/mailto以外を`#`に）を必ず経由すること。`escapeHtml`だけでは`javascript:`スキームを防げない
- URLアップロード系（`sources.fetch_url_general`）はSSRF対策として`_assert_safe_url()`でループバック/プライベート/リンクローカルIPへのアクセスを拒否し、リダイレクトも1ホップごとに再検証している。新しく外部URLを取得する処理を足すときはこのガードを通すこと

## 残タスク・ロードマップ

- 読了ステータス・自由タグ・ダークモード（project_v2.md「面白いアイデア」「LOW」参照）
- a/b添字は**一括コピーのときだけ**付く。本文中引用（intext）には反映されないので、同一著者・同年を2本引くときは本文側を手で `2016a年` に直す必要がある（DB全体で添字を確定してintextにも入れる案は未実装）
- 既存データの author_kana は空。新規取り込み分はGeminiが埋めるが、既存の日本語文献は手動 or AI補完で埋める
- 全データバックアップのワンクリックエクスポートは未実装（提案止まり）
