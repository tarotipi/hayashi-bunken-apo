"""著者が空のまま保存されてしまった文献を、PDFを読み直して修復する（1件=Gemini 1コール）。

画像主体のPDF（スキャン・デザイン資料）はテキストが抽出できず、著者も発行組織も
取れないまま保存されることがあった。PDF本体をGeminiに読ませる修正を入れたので、
既存の壊れたデータもこのスクリプトで直せる。

実行: set -a; source .env; set +a; .venv/bin/python scripts/repair_authors.py [--apply]
（--apply なしは変更内容の確認のみ。APIコールは走る）
"""

import asyncio
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import citations  # noqa: E402
import db  # noqa: E402
import gemini  # noqa: E402
import sources  # noqa: E402

APPLY = "--apply" in sys.argv


def _accessed(paper):
    try:
        return datetime.datetime.fromisoformat(paper["added_at"]).date()
    except (ValueError, TypeError, KeyError):
        return datetime.date.today()


async def repair(key, paper):
    pid = paper["id"]
    pdf_file = db.pdf_path(pid)
    if not pdf_file.exists():
        print(f"  – PDFが無いのでスキップ（AI補完ボタンで直せます）")
        return False

    pdf_bytes = pdf_file.read_bytes()
    text = sources.extract_pdf_text(pdf_bytes)
    vision = pdf_bytes if sources.is_text_poor(text) else None
    print(f"  抽出テキスト {len(text.strip())}文字 → PDF本体を読ませる: {bool(vision)}")

    result = await gemini.extract_meta(key, text, pdf_bytes=vision)
    new_meta = gemini.apply_uncertain(result.get("meta") or {}, result)
    if sources.is_homepage_url(new_meta.get("url") or ""):
        new_meta.pop("url", None)
    if not gemini.has_authors(new_meta):
        # 表紙に著者が印刷されていることが多いので、組織名で妥協する前に聞き直す
        got = await gemini.extract_authors_fallback(key, text, vision)
        if got["authors"]:
            new_meta["authors"] = got["authors"]
            gemini.mark_uncertain(new_meta, "authors")
        if got["publisher"] and not new_meta.get("publisher"):
            new_meta["publisher"] = got["publisher"]
    new_meta = gemini.ensure_authors(new_meta, text)  # 最後の砦: 発行組織名を著者に

    # 既存の手入力メタは尊重し、空欄だけ埋める
    merged = {**new_meta, **{k: v for k, v in paper["meta"].items() if v not in (None, "", [])}}
    merged["authors"] = new_meta.get("authors") or paper["meta"].get("authors") or []

    analysis = {**(paper["analysis"] or {}),
                **{k: result.get(k) for k in ("theme_oneword", "simple_summary", "key_facts",
                                              "language", "doc_kind", "emoji", "key_points")
                   if result.get(k)}}
    lang = citations.detect_lang(merged, analysis)
    acc = _accessed(paper)
    fields = {
        "meta": merged,
        "analysis": analysis,
        "intext": citations.fmt_intext(merged, lang),
        "intext_sub": citations.fmt_intext_narrative(merged, lang),
        "reference": citations.fmt_reference(merged, lang, accessed=acc),
        "reference_url": citations.fmt_reference_url(merged, lang, accessed=acc) or "",
    }
    print(f"  著者: {merged.get('authors')}")
    print(f"  旧: {paper['reference']}")
    print(f"  新: {fields['reference']}")
    if APPLY:
        db.update_paper(pid, **fields)
        print("  → 保存しました")
    return True


async def main():
    key = gemini.resolve_api_key()
    broken = [p for p in db.list_papers() if not gemini.has_authors(p["meta"])]
    if not broken:
        print("著者が空の文献はありません（修復不要）")
        return
    print(f"著者が空の文献 {len(broken)}件"
          f"{'' if APPLY else '（確認のみ。反映するには --apply）'}\n")
    for p in broken:
        print(f"■ {(p['meta'].get('title') or '(無題)')[:50]}  [{p['id'][:8]}]")
        try:
            await repair(key, p)
        except Exception as e:
            print(f"  ✗ 失敗: {gemini.error_message(e)}")
        print()


asyncio.run(main())
