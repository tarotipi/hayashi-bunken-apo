#!/usr/bin/env python3
"""paper-manager: PDFをアップロードするとメタデータ自動抽出＋参考文献管理"""

import os, json, uuid, re
from pathlib import Path
from flask import Flask, request, jsonify, render_template

app = Flask(__name__)
PAPERS_FILE = Path("papers.json")
UPLOAD_DIR  = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

# ── ストレージ ─────────────────────────────────────────────────────────
def load():
    return json.loads(PAPERS_FILE.read_text("utf-8")) if PAPERS_FILE.exists() else []

def save(papers):
    PAPERS_FILE.write_text(json.dumps(papers, ensure_ascii=False, indent=2), "utf-8")

# ── PDF テキスト抽出 ──────────────────────────────────────────────────
def extract_text(path):
    import fitz
    doc = fitz.open(str(path))
    text = "\n".join(p.get_text() for p in doc)
    doc.close()
    return text[:60000]  # 先頭60k文字（メタデータは冒頭にある）

# ── Gemini でメタデータ抽出 ───────────────────────────────────────────
def gemini_extract(text):
    from google import genai
    key = os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise RuntimeError("GOOGLE_API_KEY が設定されていません")
    client = genai.Client(api_key=key)
    prompt = '''以下の論文テキストからメタデータを抽出し、JSONのみを返してください。
他のテキスト・マークダウンコードブロックは不要です。

形式:
{
  "title": "タイトル",
  "authors": ["Last, F. M.", "F. M. Last"],
  "year": "2023",
  "journal": "Journal Name",
  "volume": "5",
  "issue": "3",
  "pages": "10-20",
  "doi": "10.xxx/yyy",
  "keywords": ["kw1","kw2"],
  "source_type": "journal|book|chapter|webpage",
  "publisher": "出版社（本の場合）",
  "url": "https://... (webpageの場合)",
  "summary_ja": "2〜3文の日本語要約（具体的に）"
}

不明な項目は null。

論文テキスト:
''' + text
    res = client.models.generate_content(model="gemini-2.5-flash-lite", contents=prompt)
    raw = res.text.strip()
    # コードブロック除去
    raw = re.sub(r"^```[a-z]*\n?", "", raw)
    raw = re.sub(r"\n?```$", "", raw)
    return json.loads(raw.strip())

# ── 引用フォーマット ──────────────────────────────────────────────────
def fmt_authors(authors):
    if not authors: return "Unknown"
    if len(authors) == 1: return authors[0]
    if len(authors) == 2: return f"{authors[0]}, and {authors[1]}"
    if len(authors) == 3: return f"{authors[0]}, {authors[1]}, and {authors[2]}"
    return f"{authors[0]}, {authors[1]}, {authors[2]}, et al."

def fmt_intext(m):
    authors = m.get("authors") or []
    year = m.get("year") or ""
    if not authors: return f"(Unknown, {year})"
    last = authors[0].split(",")[0].strip()
    if len(authors) == 1: return f"({last}, {year})"
    if len(authors) == 2:
        second = authors[1].strip().split()[-1]
        return f"({last} & {second}, {year})"
    return f"({last} et al., {year})"

def fmt_reference(m):
    a   = fmt_authors(m.get("authors") or [])
    yr  = m.get("year") or ""
    ti  = m.get("title") or ""
    st  = m.get("source_type") or "journal"
    j   = m.get("journal") or ""
    vol = m.get("volume") or ""
    iss = m.get("issue") or ""
    pp  = m.get("pages") or ""
    pub = m.get("publisher") or ""
    url = m.get("url") or ""

    if st == "journal":
        ref = f'{a}, {yr}, "{ti}," *{j}*'
        if vol: ref += f", {vol}"
        if iss: ref += f", {iss}"
        if pp:  ref += f", pp.{pp}"
        return ref + "."
    if st == "book":
        return f'{a}, {yr}, "{ti}," {pub}.'
    if st in ("chapter", "conference"):
        ref = f'{a}, {yr}, "{ti}," *{j or pub}*'
        if pp: ref += f", pp.{pp}"
        return ref + "."
    # webpage
    today = __import__("datetime").date.today().strftime("%B %d, %Y")
    return f'{a}, {yr}, "{ti}" (URL: {url}, Retrieved on {today}).'

# ── API エンドポイント ─────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/papers", methods=["GET"])
def get_papers():
    return jsonify(load())

@app.route("/api/upload", methods=["POST"])
def upload():
    f    = request.files.get("pdf")
    han  = request.form.get("han", "")  # A/B/C/D
    if not f:
        return jsonify({"error": "PDFがありません"}), 400

    # 保存
    tmp = UPLOAD_DIR / f"{uuid.uuid4()}.pdf"
    f.save(tmp)

    try:
        text = extract_text(tmp)
        meta = gemini_extract(text)
    except Exception as e:
        tmp.unlink(missing_ok=True)
        return jsonify({"error": str(e)}), 500

    tmp.unlink(missing_ok=True)

    paper = {
        "id":        str(uuid.uuid4()),
        "han":       han,
        "meta":      meta,
        "intext":    fmt_intext(meta),
        "reference": fmt_reference(meta),
        "memo":      "",
        "added_at":  __import__("datetime").datetime.now().isoformat(),
    }
    papers = load()
    papers.append(paper)
    save(papers)
    return jsonify(paper)

@app.route("/api/papers/<pid>", methods=["PATCH"])
def patch_paper(pid):
    papers = load()
    for p in papers:
        if p["id"] == pid:
            body = request.json or {}
            if "memo" in body: p["memo"] = body["memo"]
            if "han"  in body:
                p["han"] = body["han"]
                p["intext"]    = fmt_intext(p["meta"])
                p["reference"] = fmt_reference(p["meta"])
            save(papers)
            return jsonify(p)
    return jsonify({"error": "not found"}), 404

@app.route("/api/papers/<pid>", methods=["DELETE"])
def delete_paper(pid):
    papers = [p for p in load() if p["id"] != pid]
    save(papers)
    return jsonify({"ok": True})

if __name__ == "__main__":
    print("→ http://localhost:5050 を開いてください")
    app.run(port=5050, debug=True)
