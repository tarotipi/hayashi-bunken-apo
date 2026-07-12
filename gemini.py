"""Gemini API連携：メタデータ抽出（1段目）と9セクション分析ストリーム（2段目）

APIキーは X-API-Key ヘッダー > GOOGLE_API_KEY 環境変数 の順で解決し、
サーバー側には保存しない（メンバー各自のキーで利用するため）。
"""

import asyncio
import json
import os
import re

from google import genai
from google.genai import types

MODEL_META = "gemini-2.5-flash-lite"   # メタデータ抽出：速度優先
MODEL_ANALYSIS = "gemini-2.5-flash"    # 9セクション分析：品質優先

# 2段目でストリーム生成するセクション（theme_oneword / simple_summary は1段目で取得）
ANALYSIS_SECTIONS = [
    "keywords", "abstract_analysis", "argument_structure",
    "paragraph_by_paragraph", "methodology", "conclusion",
    "highlights", "critical_evaluation",
]


class ApiKeyError(Exception):
    pass


def error_message(e: Exception) -> str:
    """google-genaiのAPIErrorは巨大なJSONを含むので要点だけ取り出す"""
    if getattr(e, "code", None) == 429:
        raw_msg = getattr(e, "message", "") or ""
        if "prepayment credits are depleted" in raw_msg:
            return ("Google Cloudのプリペイド残高が0円になっています。"
                    "AI Studio（https://ai.studio/projects）で請求先の残高をチャージしてください。")
        if is_quota_exhausted(e):
            return "本日のアップロード上限に達しました。しばらく時間をおくか、明日また試してください。"
        return "アクセスが集中しています。少し時間をおいて再試行してください。"
    msg = getattr(e, "message", None)
    code = getattr(e, "code", None)
    if msg:
        return f"{code}: {msg}" if code else str(msg)
    return str(e)


def resolve_api_key(header_key=None) -> str:
    key = header_key or os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise ApiKeyError("APIキーが設定されていません。設定画面からGemini APIキーを登録してください")
    return key


def _client(key: str) -> genai.Client:
    # 旧形式 "AIzaSy…"・新形式 "AQ.…" とも Developer API でそのまま使える（実キーで確認済み）
    return genai.Client(api_key=key)


async def test_api_key(key: str):
    """キーの疎通確認（モデル情報取得のみ、トークン消費なし）"""
    await _client(key).aio.models.get(model=MODEL_META)


_RETRYABLE_CODES = (429, 503)  # レート制限・一時的な高負荷


def _quota_retry_delay(e: Exception):
    """429応答のRetryInfo.retryDelay（例: "6s"）を秒数で返す。無ければNone"""
    details = getattr(e, "details", None)
    try:
        for item in details["error"]["details"]:
            if item.get("@type", "").endswith("RetryInfo"):
                return float(item["retryDelay"].rstrip("s"))
    except (TypeError, KeyError, ValueError, AttributeError):
        pass
    return None


def is_quota_exhausted(e: Exception) -> bool:
    """無料枠の日次上限超過（1日20回など）かどうか。時間を置いても数十秒では解消しない"""
    details = getattr(e, "details", None)
    try:
        for item in details["error"]["details"]:
            if item.get("@type", "").endswith("QuotaFailure"):
                for v in item.get("violations", []):
                    if "PerDay" in v.get("quotaId", ""):
                        return True
    except (TypeError, KeyError, AttributeError):
        pass
    return False


async def _with_retry(coro_fn, attempts=3):
    """Gemini APIの一時エラーをリトライ。

    429はGoogleのRetryInfo.retryDelayに従って待つ（日次上限超過なら1回だけ待って
    それでも復帰しなければ諦める＝無駄に日次枠をさらに消費しない）。
    503（一時的な過負荷）は指数バックオフ。
    """
    for i in range(attempts):
        try:
            return await coro_fn()
        except Exception as e:
            code = getattr(e, "code", None)
            if code == 429 and i < attempts - 1:
                # 日次上限超過は実測で数十秒待っても回復しない（Googleのretryルヘッダは
                # このケースでは当てにならない）ので即座に諦め、日次枠をこれ以上消費しない
                if is_quota_exhausted(e):
                    raise
                delay = _quota_retry_delay(e)
                if delay is None or delay > 90:
                    raise
                await asyncio.sleep(delay + 1)
                continue
            if code == 503 and i < attempts - 1:
                await asyncio.sleep(3 * (i + 1) ** 2)  # 3s, 12s
                continue
            raise


def _strip_fence(raw: str) -> str:
    raw = raw.strip()
    raw = re.sub(r"^```[a-z]*\n?", "", raw)
    raw = re.sub(r"\n?```$", "", raw)
    return raw.strip()


# ── 1段目：メタデータ + テーマ一言 + 超簡単要約 ─────────────────────────
_META_PROMPT = '''以下の文書テキストを読み、JSONのみを返してください。
他のテキスト・マークダウンコードブロックは不要です。

形式:
{
  "meta": {
    "title": "タイトル（原文のまま。ただし末尾の「サイト名/運営組織」部分は含めない）",
    "authors": ["Last, F. M.", "F. M. Last"],
    "author_kana": "第1著者の読み（ひらがな。日本語文献のみ。英語文献は null）",
    "year": "2023",
    "journal": "Journal Name",
    "volume": "5",
    "issue": "3",
    "pages": "10-20",
    "keywords": ["kw1", "kw2"],
    "source_type": "journal|book|chapter|report|working_paper|thesis|webpage|database|news",
    "journal": "掲載誌名。chapterのときは収録書名（『開発の政治経済学』など）",
    "editor": "chapter（編書論文）のときの編者名。それ以外は null",
    "series": "working_paper のシリーズ名（例: \\"IDCJ Working Paper Series No. 52\\"）／thesis のときは \\"unpublished PhD Thesis\\" 等。それ以外は null",
    "place": "出版地（例: \\"Tokyo\\", \\"東京\\", \\"New York\\", \\"Washington, D.C.\\"）。本・報告書・WP・学位論文では必須",
    "publisher": "出版社・発行組織（サイト運営組織を含め、必ず推定して入れる）",
    "url": "https://... （Web上でのみ入手できる資料の場合。書籍・通常のジャーナル論文には不要）",
    "summary_ja": "1〜2文の日本語要約（具体的に）"
  },
  "uncertain_fields": ["組織名を著者に採用したが確信が持てない場合は \"authors\" をここに入れる。無ければ空配列"],
  "theme_oneword": "この文書のテーマを一言で（日本語）",
  "simple_summary": "小学生でもわかる200文字以内の日本語要約",
  "key_facts": ["文書の要点を箇条書きで3〜6個、日本語"],
  "display_tags": ["この文書に特有のワード2つ（固有の手法名・地名・概念など、一般語は避ける）"],
  "emoji": "この文書を最もよく表す絵文字1文字",
  "doc_kind": "paper|news|blog|corporate|other",
  "key_points": ["要点1", "要点2", "要点3"],
  "language": "ja|en"
}

不明な項目は null（DOIは使わないので出力しない）。
source_type の使い分け:
  journal       … 学術雑誌の論文
  book          … 本（単著・共著）
  chapter       … 本の一章（編書論文）。editor と journal（収録書名）も埋める
  report        … 白書・年次報告書・調査報告書（組織が発行する報告書）
  working_paper … Working Paper / Discussion Paper（series にシリーズ名と番号）
  thesis        … 学位論文（博士・修士）
  webpage       … 組織サイトの通常のWebページ
  database      … オンラインデータベース・統計サイト（e-Stat, World Development Indicators 等）
  news          … 報道記事（Webニュース）
place（出版地）は本・報告書・Working Paper・学位論文で必須。奥付・表紙・発行元の所在地から判断する
（例: 東京、Tokyo、New York、Manila、Washington, D.C.）。分からなければ null。
title: 「ページの主体情報」に見出し（記事タイトル）とサイト名/運営組織が別々に
示されている場合は見出しの方をtitleに使い、サイト名/運営組織は含めない。
authors・publisher に組織名を入れる際は、いずれも文書冒頭の「ページの主体情報」
（見出し・タイトル・サイト名/運営組織・パンくず・ロゴ）に現れる組織を最優先する。
本文中に出てくる他機関へのリンク集・関連組織・提携先・スポンサー・協力団体の名前は、
そのページ自体の発行元ではないので authors にも publisher にも採用しない。
authors は【必ず1件以上】。空配列・null・"Unknown" は絶対に禁止（巻末参考文献が
「2023, "タイトル"」のように年から始まる不完全な形になってしまうため）。
個人著者（研究者・執筆者）が特定できない場合は、上記の基準で判断した発行組織名を1件だけ入れる
（例: "外務省"、"World Bank"、"Japan International Cooperation Agency"）。
PDFが添付されている場合や本文が短い場合は、表紙・ロゴ・ヘッダー・フッター・タイトル・
URLに現れる組織名を著者として採用する（例: "METHODS FACT SHEET - RANAS APPROACH" のような
資料なら "RANAS"）。publisher にも同じ組織名を入れてよい。
どの組織を著者・発行元にすべきか確信が持てない場合は、値を入れた上で uncertain_fields に
"authors"（および該当すれば"publisher"）を追加すること。
doc_kind: 学術論文・学術書はpaper、報道記事はnews、個人・技術ブログはblog、企業サイト・製品ページはcorporate、その他はother。
key_facts: 全ての文書種別で必須。背景事実・主張（アーギュメント）・研究や記事の意義・根拠・分析手法・分析結果のうち、この文書に当てはまるものを端的に箇条書きで。
各項目の長さは内容に応じて自由（一言で済むものは短く、説明が要るものは長く。全項目を同じ長さに揃えない）。
key_points: doc_kindがpaper以外の場合は【必須】。この文書の要点を3〜5個、それぞれ50字以内の日本語で書く。paperの場合のみ null。
authorsの形式：英語文献は第1著者のみ "Last, F. M."、2人目以降は "F. M. Last"。
日本語文献は全員フルネームを「姓 名」（例: "山田 太郎"、姓と名の間に半角スペース）。
author_kana: 日本語文献のみ必須（参考文献リストをあいうえお順に並べるのに使う）。
第1著者の読みをひらがなで書く。個人なら姓だけ（"斎藤 優"→"さいとう"、"大川 一司"→"おおかわ"）、
組織ならその読み全体（"外務省"→"がいむしょう"、"JICA"→"じゃいか"、
"国連UNHCR協会"→"こくれんゆーえぬえいちしーあーるきょうかい"）。英語文献は null。
languageは本文の言語。

文書テキスト:
'''


def _contents(prompt: str, text: str, pdf_bytes=None):
    """Geminiに渡すcontents。画像主体でテキストが取れないPDFは本体を同梱して読ませる
    （PDFはネイティブ対応。ページ画像として解釈されるので、スキャン資料でも著者が拾える）"""
    if not pdf_bytes:
        return prompt + text
    return [
        types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"),
        prompt + (text or "（テキストを抽出できませんでした。添付のPDFを直接読んでください）"),
    ]


async def extract_meta(key: str, text: str, pdf_bytes=None) -> dict:
    """メタデータ＋theme_oneword＋simple_summary＋language を1コールで取得

    pdf_bytes を渡すとPDF本体もGeminiに読ませる（テキスト抽出が失敗した画像PDF用）。

    flash-liteが高負荷(503)で落ち続ける場合はflashにフォールバック。
    ただし429（無料枠の割当超過）はモデルごとに別枠なので、flash-liteの429で
    flashに逃がすと2つ目の枠まで消費してしまう。日次上限超過(429)はフォールバックせず
    そのままエラーを返す。
    """
    async def _call(model):
        return await _with_retry(lambda: _client(key).aio.models.generate_content(
            model=model,
            contents=_contents(_META_PROMPT, text, pdf_bytes),
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        ))

    try:
        res = await _call(MODEL_META)
    except Exception as e:
        if getattr(e, "code", None) != 503:
            raise
        res = await _call(MODEL_ANALYSIS)
    data = json.loads(_strip_fence(res.text))
    # ネスト無しで返すモデルへの保険
    if "meta" not in data:
        data = {"meta": data, "theme_oneword": None, "simple_summary": None, "language": None}
    if isinstance(data.get("meta"), dict):
        data["meta"]["source_type"] = _normalize_source_type(data["meta"].get("source_type"))
    return data


_UNKNOWN_RE = re.compile(r"^unknown( organi[sz]ation)?$", re.I)


def sanitize_unknown(meta: dict) -> list:
    """プロンプトで禁止していても稀に返る"Unknown"文字列を除去する安全策。
    除去が発生したフィールド名のリストを返す（呼び出し側でuncertain扱いにする）。"""
    touched = []
    authors = meta.get("authors") or []
    cleaned = [a for a in authors if not _UNKNOWN_RE.match((a or "").strip())]
    if len(cleaned) != len(authors):
        meta["authors"] = cleaned
        touched.append("authors")
    if _UNKNOWN_RE.match((meta.get("publisher") or "").strip()):
        meta["publisher"] = None
        touched.append("publisher")
    return touched


def apply_uncertain(meta: dict, result: dict) -> dict:
    """extract_metaの結果からuncertain_fields（例: 組織著者の自動判定に自信が
    ないケース）をmeta["_uncertain"]に反映する。フロントの「未確認」バッジ
    （メタデータ手動編集で解除される既存の仕組み）をそのまま再利用する。
    "Unknown"の混入を除去した場合も、著者欄が空になったことが分かるよう
    同様にuncertain扱いにする。"""
    fields = [f for f in (result.get("uncertain_fields") or []) if f in ENRICH_FIELDS]
    fields += sanitize_unknown(meta)
    if fields:
        meta["_uncertain"] = sorted(set(meta.get("_uncertain", [])) | set(fields))
    return meta


# ── 著者は絶対に空にしない ────────────────────────────────────────────
# 著者が空のままだと巻末が「2023, "タイトル"」と年から始まる不完全な参考文献になる。
# レギュでも「個人著者が無い場合は発行組織名」なので、以下の順で必ず埋める:
#   ① Geminiが返した publisher / journal
#   ② HTMLから抽出した「サイト名/運営組織」（sources.pyが本文冒頭に付けている）
#   ③ それでも空なら、著者だけを聞き直す軽い再問い合わせ（extract_authors_fallback）
# 推定で埋めた場合は _uncertain に入れて「未確認」バッジを出し、手動で直せるようにする。
_SITE_LINE_RE = re.compile(r"サイト名/運営組織（推定）:\s*(.+)")


def _real_authors(meta: dict) -> list:
    """実質的な著者。空文字と "Unknown"（プロンプト違反で稀に返る）は著者とみなさない"""
    return [a for a in (meta.get("authors") or [])
            if (a or "").strip() and not _UNKNOWN_RE.match(a.strip())]


def has_authors(meta: dict) -> bool:
    return bool(_real_authors(meta))


def mark_uncertain(meta: dict, field: str):
    meta["_uncertain"] = sorted(set(meta.get("_uncertain") or []) | {field})


def ensure_authors(meta: dict, text: str = "") -> dict:
    """著者が空なら発行組織名で埋める（APIコール無し）。埋めたら未確認マークを付ける"""
    real = _real_authors(meta)
    if real:
        meta["authors"] = real  # "Unknown" が混ざっていたら落とす
        return meta
    cand = ""
    for k in ("publisher", "journal"):
        v = (meta.get(k) or "").strip()
        if v:
            cand = v
            break
    if not cand:
        m = _SITE_LINE_RE.search(text or "")
        if m:
            cand = m.group(1).strip()
    if cand and not _UNKNOWN_RE.match(cand):
        meta["authors"] = [cand]
        mark_uncertain(meta, "authors")
    return meta


_AUTHORS_PROMPT = '''この文書の「著者」と「発行組織」だけを答えてください。JSONのみ。

{"authors": ["著者名"], "publisher": "発行組織名"}

- 個人著者（研究者・執筆者）が書かれていればそれを authors に入れる
  形式: 英語は第1著者のみ "Last, F. M."、2人目以降は "F. M. Last"。日本語は "姓 名"
- 個人著者が見つからない場合は、この文書を発行した組織名を authors に1件入れる
  （ロゴ・表紙・ヘッダー・フッター・タイトル・URLに現れる組織名。例: "RANAS", "World Bank", "外務省"）
- authors を空配列や "Unknown" にすることは絶対に禁止。必ず1件以上入れる
- 分からない項目は null（authorsを除く）

文書:
'''


async def extract_authors_fallback(key: str, text: str, pdf_bytes=None) -> dict:
    """著者がどうしても取れなかったときの最後の手段。著者だけを聞き直す軽い1コール。
    通常のアップロードでは呼ばれない（＝トークン消費は増えない）"""
    res = await _with_retry(lambda: _client(key).aio.models.generate_content(
        model=MODEL_META,
        contents=_contents(_AUTHORS_PROMPT, (text or "")[:8000], pdf_bytes),
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    ))
    data = json.loads(_strip_fence(res.text or "{}"))
    authors = [a for a in (data.get("authors") or []) if (a or "").strip()
               and not _UNKNOWN_RE.match(a.strip())]
    return {"authors": authors, "publisher": (data.get("publisher") or "").strip() or None}


def _normalize_source_type(st) -> str:
    """モデルがenum外の値（例: "conference paper"）を返すことがあるため正規化。
    書式は citations.py の _SOURCE_TYPES に対応させる"""
    s = (st or "").lower().replace("-", " ").replace("_", " ")
    if any(k in s for k in ("working paper", "discussion paper", "wp")) and "news" not in s:
        return "working_paper"
    if any(k in s for k in ("thesis", "dissertation")):
        return "thesis"
    if any(k in s for k in ("database", "dataset", "statistics", "data bank", "databank")):
        return "database"
    if any(k in s for k in ("news", "newspaper", "article in a newspaper")):
        return "news"
    for kind in ("journal", "book", "chapter", "report", "webpage"):
        if kind in s:
            return kind
    if any(k in s for k in ("white paper", "annual report")):
        return "report"
    if "conference" in s or "proceeding" in s:
        return "chapter"   # 会議録の論文＝収録書の一章として扱う
    if "web" in s or "site" in s or "page" in s:
        return "webpage"
    return "journal"


# ── 2段目：残り8セクションをJSONLでストリーム生成 ───────────────────────
_SECTIONS_PROMPT = '''以下の論文を深く分析し、JSON Lines形式で出力してください。
1行に1つのJSONオブジェクト、合計8行。コードブロック・前置き・後置きは一切禁止。
必ず以下の順序で、1セクション書き終えるごとに改行してください。すべて日本語で記述。

{"section": "keywords", "content": [{"word": "重要キーワード（英語文献の場合は本文で実際に使用されている用語を原語のまま）", "proposer": "提唱者", "year": "提唱年", "context": "この論文での使われ方"}]}
{"section": "abstract_analysis", "content": "アーギュメント・リサーチクエスチョン・背景・方法論・学術的位置づけを一つなぎの文章で"}
{"section": "argument_structure", "content": "論文の主張構造を なぜ→なぜ の矢印で可視化したテキスト"}
{"section": "paragraph_by_paragraph", "content": [{"page_range": "pp.1-3", "thesis": "この部分の主張", "figures": "対応する図表", "rationale": "根拠"}]}
{"section": "methodology", "content": "現地調査・データ収集・分析手法の詳細"}
{"section": "conclusion", "content": "結論と今後の展望"}
{"section": "highlights", "content": "発見・知見・意外な点"}
{"section": "critical_evaluation", "content": "限界・想定される反論・未解決の論点"}

論文テキスト:
'''


async def stream_sections(key: str, text: str, pdf_bytes=None):
    """(section名, content) を1セクション完成するごとにyieldする

    pdf_bytes を渡すとPDF本体も読ませる（テキストが取れない画像PDF用）。

    モデルはJSONL指定でもオブジェクト内に改行を入れてくることがあるため、
    行分割ではなく raw_decode で「完全なJSONオブジェクト単位」に切り出す。
    """
    stream = await _with_retry(lambda: _client(key).aio.models.generate_content_stream(
        model=MODEL_ANALYSIS,
        contents=_contents(_SECTIONS_PROMPT, text, pdf_bytes),
    ))
    decoder = json.JSONDecoder()
    buf = ""
    async for chunk in stream:
        buf += chunk.text or ""
        while True:
            start = buf.find("{")
            if start < 0:
                buf = ""
                break
            try:
                obj, end = decoder.raw_decode(buf[start:])
            except json.JSONDecodeError:
                buf = buf[start:]  # オブジェクトが未完 → 続きのチャンクを待つ
                break
            buf = buf[start + end:]
            if isinstance(obj, dict) and obj.get("section") in ANALYSIS_SECTIONS:
                yield obj["section"], obj.get("content")
    if buf.strip("` \n"):
        print(f"⚠ stream_sections: 未パース残余 {len(buf)}文字: {buf[:120]!r}")


# ── メタデータのAI補完（Google検索グラウンディング） ──────────────────
ENRICH_FIELDS = ("title", "authors", "author_kana", "year", "journal", "volume", "issue",
                 "pages", "editor", "series", "place", "publisher", "url", "source_type")

_ENRICH_PROMPT = '''以下の文献のメタデータで null（不明）のフィールドを、Google検索で調べて補完してください。

現在のメタデータ:
{meta_json}

ルール:
- nullのフィールドだけを埋める。既に値があるフィールドには触れない
- 対象フィールド: {fields}
- authorsを補完する場合、個人著者が見つからなければ発行組織名を1件
- author_kanaは日本語文献のみ。第1著者の読みをひらがなで（個人は姓だけ: "斎藤 優"→"さいとう"、
  組織は読み全体: "外務省"→"がいむしょう"、"JICA"→"じゃいか"）。英語文献では出力しない
- place（出版地）は本・報告書・Working Paper・学位論文で必須（例: Tokyo, New York, 東京）
- source_typeは journal|book|chapter|report|working_paper|thesis|webpage|database|news のいずれか
- 検索しても確信が持てなかった値は、値を入れた上で uncertain に必ずフィールド名を列挙する
- どうしても分からないフィールドは出力に含めない（推測ででっち上げない）

出力はJSONのみ（コードブロック不要）:
{{"meta": {{補完できたフィールドのみ}}, "uncertain": ["確信の低いフィールド名"]}}
'''


_URL_META_PROMPT = '''次のURLのページをGoogle検索で調べ、参考文献に必要な情報をJSONで返してください。
（このページはbot対策で直接取得できなかったため、検索結果から判断してください）

URL: {url}

出力（JSONのみ。コードブロック不要）:
{{"meta": {{
  "title": "ページ・記事のタイトル（サイト名は含めない）",
  "authors": ["著者名。個人が特定できなければ発行組織名を1件。空配列は禁止"],
  "author_kana": "日本語の資料なら第1著者の読み（ひらがな）。英語ならnull",
  "year": "発行年（4桁）",
  "journal": "学術論文なら掲載誌名",
  "doi": "学術論文ならDOI（10.xxxx/… の形。分からなければ null）",
  "publisher": "発行組織・サイト運営組織",
  "place": "出版地（分かれば）",
  "source_type": "webpage|news|database|report|journal|book のいずれか",
  "url": "{url}"
}},
 "language": "ja|en",
 "theme_oneword": "テーマを一言で（日本語）",
 "simple_summary": "200字以内の日本語要約",
 "key_points": ["要点1", "要点2", "要点3"],
 "doc_kind": "paper|news|blog|corporate|other",
 "emoji": "内容を表す絵文字1文字",
 "uncertain": ["確信が持てなかったフィールド名"]}}

分からない項目は null。ただし authors は必ず1件以上入れる（発行組織名で可）。
'''


async def meta_from_url(key: str, url: str) -> dict:
    """bot対策で直接取得できないページのメタデータを、Google検索グラウンディングで取る。

    ChatGPT/Geminiのチャットで「開けるのにアプリでは開けない」ケースの救済。
    本文テキストは得られないので、参考文献＋要約までを目的とする（8セクション解析は不可）。
    """
    res = await _with_retry(lambda: _client(key).aio.models.generate_content(
        model=MODEL_ANALYSIS,
        contents=_URL_META_PROMPT.format(url=url),
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())]),
    ))
    raw = _strip_fence(res.text or "")
    start = raw.find("{")
    if start < 0:
        raise ValueError("検索からメタデータを読み取れませんでした")
    obj, _ = json.JSONDecoder().raw_decode(raw[start:])
    if not isinstance(obj, dict) or not isinstance(obj.get("meta"), dict):
        raise ValueError("検索結果の形式が不正です")
    obj["meta"]["source_type"] = _normalize_source_type(obj["meta"].get("source_type"))
    obj["meta"]["url"] = url  # 入力URLを必ず採用
    obj["uncertain_fields"] = obj.get("uncertain") or []
    return obj


async def enrich_meta(key: str, meta: dict) -> dict:
    """不明フィールドをGoogle検索で補完。{"meta": {...}, "uncertain": [...]} を返す。

    グラウンディング(google_search)とJSONモードは併用できないため、
    テキスト応答から最初のJSONオブジェクトを切り出してパースする。
    """
    # 空配列・空文字は null に揃える（プロンプトが「nullの項目だけ埋める」と言うので、
    # authors: [] のままだと「埋まっている」と解釈されて補完されない）
    meta_public = {k: (meta.get(k) or None) for k in ENRICH_FIELDS}
    prompt = _ENRICH_PROMPT.format(
        meta_json=json.dumps(meta_public, ensure_ascii=False, indent=1),
        fields=", ".join(ENRICH_FIELDS))
    res = await _with_retry(lambda: _client(key).aio.models.generate_content(
        model=MODEL_ANALYSIS,
        contents=prompt,
        config=types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())]),
    ))
    raw = _strip_fence(res.text or "")
    start = raw.find("{")
    if start < 0:
        raise ValueError("AI補完の応答を解析できませんでした")
    obj, _ = json.JSONDecoder().raw_decode(raw[start:])
    if not isinstance(obj, dict):
        raise ValueError("AI補完の応答形式が不正です")
    return {"meta": obj.get("meta") or {}, "uncertain": obj.get("uncertain") or []}
