"""Gemini API連携：メタデータ抽出（1段目）と9セクション分析ストリーム（2段目）

APIキーは X-API-Key ヘッダー > GOOGLE_API_KEY 環境変数 の順で解決し、
サーバー側には保存しない（メンバー各自のキーで利用するため）。
"""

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
    return genai.Client(api_key=key)


async def test_api_key(key: str):
    """キーの疎通確認（モデル情報取得のみ、トークン消費なし）"""
    await _client(key).aio.models.get(model=MODEL_META)


def _strip_fence(raw: str) -> str:
    raw = raw.strip()
    raw = re.sub(r"^```[a-z]*\n?", "", raw)
    raw = re.sub(r"\n?```$", "", raw)
    return raw.strip()


# ── 1段目：メタデータ + テーマ一言 + 超簡単要約 ─────────────────────────
_META_PROMPT = '''以下の論文テキストを読み、JSONのみを返してください。
他のテキスト・マークダウンコードブロックは不要です。

形式:
{
  "meta": {
    "title": "タイトル（原文のまま）",
    "authors": ["Last, F. M.", "F. M. Last"],
    "year": "2023",
    "journal": "Journal Name",
    "volume": "5",
    "issue": "3",
    "pages": "10-20",
    "doi": "10.xxx/yyy",
    "keywords": ["kw1", "kw2"],
    "source_type": "journal|book|chapter|webpage",
    "publisher": "出版社（本の場合）",
    "url": "https://... (webpageの場合)",
    "summary_ja": "2〜3文の日本語要約（具体的に）"
  },
  "theme_oneword": "この論文のテーマを一言で（日本語）",
  "simple_summary": "小学生でもわかる500文字以内の日本語要約",
  "language": "ja|en"
}

不明な項目は null。authorsは第1著者のみ "Last, F. M." 形式、2人目以降は "F. M. Last" 形式。
languageは論文本文の言語。

論文テキスト:
'''


async def extract_meta(key: str, text: str) -> dict:
    """メタデータ＋theme_oneword＋simple_summary＋language を1コールで取得"""
    res = await _client(key).aio.models.generate_content(
        model=MODEL_META,
        contents=_META_PROMPT + text,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    data = json.loads(_strip_fence(res.text))
    # ネスト無しで返すモデルへの保険
    if "meta" not in data:
        data = {"meta": data, "theme_oneword": None, "simple_summary": None, "language": None}
    return data


# ── 2段目：残り8セクションをJSONLでストリーム生成 ───────────────────────
_SECTIONS_PROMPT = '''以下の論文を深く分析し、JSON Lines形式で出力してください。
1行に1つのJSONオブジェクト、合計8行。コードブロック・前置き・後置きは一切禁止。
必ず以下の順序で、1セクション書き終えるごとに改行してください。すべて日本語で記述。

{"section": "keywords", "content": [{"word": "重要キーワード", "proposer": "提唱者", "year": "提唱年", "context": "この論文での使われ方"}]}
{"section": "abstract_analysis", "content": "アーギュメント・リサーチクエスチョン・背景・方法論・学術的位置づけを一つなぎの文章で"}
{"section": "argument_structure", "content": "論文の主張構造を なぜ→なぜ の矢印で可視化したテキスト"}
{"section": "paragraph_by_paragraph", "content": [{"page_range": "pp.1-3", "thesis": "この部分の主張", "figures": "対応する図表", "rationale": "根拠"}]}
{"section": "methodology", "content": "現地調査・データ収集・分析手法の詳細"}
{"section": "conclusion", "content": "結論と今後の展望"}
{"section": "highlights", "content": "発見・知見・意外な点"}
{"section": "critical_evaluation", "content": "限界・想定される反論・未解決の論点"}

論文テキスト:
'''


async def stream_sections(key: str, text: str):
    """(section名, content) を1セクション完成するごとにyieldする"""
    stream = await _client(key).aio.models.generate_content_stream(
        model=MODEL_ANALYSIS,
        contents=_SECTIONS_PROMPT + text,
    )
    buf = ""
    async for chunk in stream:
        buf += chunk.text or ""
        while "\n" in buf:
            line, buf = buf.split("\n", 1)
            parsed = _parse_jsonl_line(line)
            if parsed:
                yield parsed
    parsed = _parse_jsonl_line(buf)  # 最終行（改行なしで終わる場合）
    if parsed:
        yield parsed


def _parse_jsonl_line(line: str):
    line = _strip_fence(line)
    if not line:
        return None
    try:
        obj = json.loads(line)
        if isinstance(obj, dict) and obj.get("section") in ANALYSIS_SECTIONS:
            return obj["section"], obj.get("content")
    except json.JSONDecodeError:
        pass  # 破損行はスキップ（後続セクションは生きる）
    return None
