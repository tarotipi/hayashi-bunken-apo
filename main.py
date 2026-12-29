"""paper-manager backend (FastAPI)

起動: uvicorn main:app --port 5050 --reload
旧Flask版(app.py)からの移行。既存エンドポイントのURL・レスポンス形式は不変。
"""

import asyncio
import datetime
import hashlib
import json
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qsl, urlsplit

from fastapi import FastAPI, File, Form, Header, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import appt_db
import citations
import db
import gemini
import sources
from appointments import links_router, router as appointments_router

INDEX_HTML = Path(__file__).parent / "templates" / "index.html"
APPOINTMENTS_HTML = Path(__file__).parent / "templates" / "appointments.html"


def _added_date(paper) -> datetime.date:
    """added_at（ISO文字列）→ date。webpage引用の「取得日」に使う"""
    try:
        return datetime.datetime.fromisoformat(paper["added_at"]).date()
    except (ValueError, TypeError, KeyError):
        return datetime.date.today()


def _citation_fields(meta: dict, analysis: dict, accessed=None) -> dict:
    """4種の引用文字列（カッコ・地の文・標準・URL版）を一括生成"""
    lang = citations.detect_lang(meta, analysis)
    return {
        "intext":        citations.fmt_intext(meta, lang),
        "intext_sub":    citations.fmt_intext_narrative(meta, lang),
        "reference":     citations.fmt_reference(meta, lang, accessed=accessed),
        "reference_url": citations.fmt_reference_url(meta, lang, accessed=accessed) or "",
    }


def _regenerate_citations():
    """引用フォーマット変更を既存データに反映（起動時・冪等）"""
    changed = 0
    for p in db.list_papers():
        if not p["meta"] or p["meta"].get("_citation_manual"):
            continue  # 手動で編集した引用文字列は自動再生成で上書きしない
        c = _citation_fields(p["meta"], p["analysis"], accessed=_added_date(p))
        if any(c[k] != p.get(k) for k in c):
            db.update_paper(p["id"], **c)
            changed += 1
    if changed:
        print(f"→ 引用フォーマットを{changed}件再生成しました")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    _regenerate_citations()
    appt_db.init()
    db.init_teams()
    yield


app = FastAPI(title="paper-manager", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
app.mount("/thumbs", StaticFiles(directory=db.THUMBS_DIR), name="thumbs")
app.mount("/team-assets", StaticFiles(directory=db.TEAM_DIR), name="team-assets")
app.include_router(appointments_router)
app.include_router(links_router)


# デプロイ後に「URLを知っていれば誰でも全データを読み書き・削除できてしまう」
# ことへの対策。ACCESS_CODE環境変数を設定した場合のみ有効化されるオプトイン
# 機能で、未設定なら従来通り（ローカル開発は何も変わらない）。
# ログイン画面は作らず、班全体で共有する合言葉をブラウザに一度だけ保存する
# 方式（APIキー設定と同じUX）にして、メンバーの手間を増やさない。
ACCESS_CODE = os.environ.get("ACCESS_CODE", "").strip()


@app.middleware("http")
async def access_gate(request: Request, call_next):
    if ACCESS_CODE and request.url.path.startswith("/api/"):
        if request.headers.get("X-Access-Code", "") != ACCESS_CODE:
            return err(401, "合言葉が正しくありません")
    return await call_next(request)


@app.middleware("http")
async def no_stale_cache(request: Request, call_next):
    """HTML/JS/CSSの古いキャッシュで「更新が反映されない」を防ぐ。
    no-cacheはETag再検証を強制するだけなので転送コストはほぼ増えない。"""
    resp = await call_next(request)
    ctype = resp.headers.get("content-type", "")
    if request.url.path.startswith("/static") or ctype.startswith("text/html"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


def _store_pdf(pid: str, pdf_bytes: bytes):
    """元PDFの保存＋サムネイル生成（CPU/IOバウンド、to_threadで呼ぶ）"""
    db.pdf_path(pid).write_bytes(pdf_bytes)
    try:
        sources.make_thumbnail(pdf_bytes, db.thumb_path(pid))
    except Exception as e:
        print(f"⚠ サムネイル生成失敗 ({pid}): {e}")
    db.update_paper(pid, has_pdf=1)


def _light(p: dict) -> dict:
    """一覧用の軽量表現（重いanalysis本文を省く。表示に要る小物だけ残す）"""
    a = p.get("analysis") or {}
    keep = ("theme_oneword", "language", "emoji", "doc_kind")
    return {**p, "analysis": {k: a.get(k) for k in keep if a.get(k)}}


def err(status: int, msg: str) -> JSONResponse:
    # 旧フロントは data.error を読むため {"detail": ...} ではなくこの形式を維持
    return JSONResponse({"error": msg}, status_code=status)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # バリデーションエラーも {"error": ...} 形式に統一
    return err(422, f"リクエスト形式が不正です: {exc.errors()[0].get('msg', '')}")


def new_paper(han: str, meta: Optional[dict] = None, analysis: Optional[dict] = None,
              status: str = "done", tags: Optional[list] = None,
              citation_overrides: Optional[dict] = None) -> dict:
    meta = meta or {}
    analysis = analysis or {}
    c = _citation_fields(meta, analysis) if meta else {
        "intext": "", "intext_sub": "", "reference": "", "reference_url": ""}
    if citation_overrides:
        # 手動で参考文献テキストを指定した場合は自動生成を上書きし、
        # 以後の再生成（han変更・起動時等）でも上書きされないようフラグを立てる
        meta = {**meta, "_citation_manual": True}
        c = {**c, **{k: v for k, v in citation_overrides.items() if v}}
    return {
        "id":        str(uuid.uuid4()),
        "han":       han,
        "meta":      meta,
        "analysis":  analysis,
        **c,
        "memo":      "",
        "tags":      tags or [],
        "links":     [],
        "status":    status,
        "added_at":  datetime.datetime.now().isoformat(),
    }


async def _ensure_authors(key: str, meta: dict, text: str, pdf_bytes=None) -> dict:
    """著者を絶対に空にしない（空だと巻末が「2023, "タイトル"」と年から始まってしまう）。

    1段目で著者が取れなかったときだけ、著者だけを聞き直す軽い1コールを足す
    （通常のアップロードでは走らない＝トークン消費は増えない）。
    画像PDFは表紙に著者名が印刷されていることが多く、発行組織名で妥協すると
    本来拾えるはずの個人著者を取りこぼすので、再問い合わせを先に試す。
    それでもダメなら発行組織名（publisher/journal/サイト名）で必ず埋める。
    """
    if gemini.has_authors(meta):
        return gemini.ensure_authors(meta, text)  # "Unknown" の混入だけ落とす
    try:
        got = await gemini.extract_authors_fallback(key, text, pdf_bytes)
        if got.get("authors"):
            meta["authors"] = got["authors"]
            gemini.mark_uncertain(meta, "authors")
        if got.get("publisher") and not (meta.get("publisher") or "").strip():
            meta["publisher"] = got["publisher"]
    except Exception as e:
        print(f"⚠ 著者の再取得に失敗（発行組織名で代用します）: {gemini.error_message(e)}")
    return gemini.ensure_authors(meta, text)  # 最後の砦: 発行組織名を著者に


def _stage1_analysis(result: dict) -> dict:
    """extract_metaの結果からanalysis部分を取り出す（テーマ一言・要約・種別・絵文字など）"""
    return {k: result.get(k)
            for k in ("theme_oneword", "simple_summary", "key_facts", "language",
                      "doc_kind", "emoji", "key_points")
            if result.get(k)}


def _stage1_tags(result: dict) -> list:
    tags = result.get("display_tags") or []
    return [str(t) for t in tags[:2] if t]


# ── 既存エンドポイント（URL・形式とも不変） ─────────────────────────────
@app.get("/")
def index():
    return FileResponse(INDEX_HTML)


@app.get("/appointments")
def appointments_page():
    return FileResponse(APPOINTMENTS_HTML)


@app.get("/api/papers")
def get_papers(trash: int = 0, light: int = 0):
    papers = db.list_papers(trashed=bool(trash))
    return [_light(p) for p in papers] if light else papers


@app.get("/api/papers/{pid}")
def get_paper(pid: str):
    paper = db.get_paper(pid)
    return paper if paper else err(404, "not found")


@app.get("/api/papers/{pid}/pdf")
def download_pdf(pid: str, dl: int = 0):
    """既定はブラウザ内表示（inline）。?dl=1 でダウンロード"""
    # 先にDBで実在確認してからファイルパスを組み立てる（pidを直接パス構築に
    # 使わないことで、素性の粗い文字列からのパス構築を避ける）
    paper = db.get_paper(pid)
    if not paper:
        return err(404, "not found")
    path = db.pdf_path(pid)
    if not path.exists():
        return err(404, "この論文のPDFは保存されていません（URL登録または旧データ）")
    title = (paper.get("meta") or {}).get("title") or pid
    fname = "".join(c for c in title if c not in '\\/:*?"<>|')[:80] + ".pdf"
    if dl:
        return FileResponse(path, media_type="application/pdf", filename=fname)
    return FileResponse(path, media_type="application/pdf",
                        content_disposition_type="inline", filename=fname)


def _url_key(url):
    if not isinstance(url, str):
        return None
    try:
        parts = urlsplit(url.strip())
        if parts.scheme not in ("http", "https") or not parts.hostname:
            return None
        query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                 if not k.lower().startswith("utm_")]
        return (parts.scheme, parts.username, parts.password, parts.hostname, parts.port,
                parts.path.rstrip("/"), query)
    except ValueError:
        return None


@app.post("/api/upload/duplicates")
def upload_duplicates(pdf: UploadFile = File(None), url: Optional[str] = Form(None)):
    """保存済みの文献との照合のみ。同期ハンドラでファイルI/Oをイベントループから外す。"""
    if bool(pdf) == bool(url):
        return err(400, "PDFまたはURLを1つ指定してください")
    try:
        if pdf:
            if not pdf.size:
                return err(400, "PDFが空です")
            digest = hashlib.file_digest(pdf.file, "sha256").hexdigest()
            key = "pdf:" + digest
        else:
            normalized = _url_key(url)
            if not normalized:
                return err(400, "URLが正しくありません")
            key = "url:" + hashlib.sha256(json.dumps(normalized).encode()).hexdigest()

        matches = []
        for trashed in (False, True):
            for paper in db.list_papers(trashed=trashed):
                meta = paper["meta"] or {}
                if pdf:
                    path = db.pdf_path(paper["id"])
                    try:
                        if path.stat().st_size != pdf.size:
                            continue
                        with path.open("rb") as saved:
                            if hashlib.file_digest(saved, "sha256").hexdigest() != digest:
                                continue
                    except FileNotFoundError:
                        continue
                elif _url_key(meta.get("url")) != normalized:
                    continue
                matches.append({"id": paper["id"], "title": meta.get("title") or "タイトル未設定",
                                "han": paper["han"], "trashed": trashed})
        return {"key": key, "matches": matches}
    except Exception:
        return err(500, "重複を確認できませんでした")


@app.post("/api/upload")
async def upload(pdf: UploadFile = File(None), han: str = Form(""),
                 x_api_key: Optional[str] = Header(None)):
    if not pdf:
        return err(400, "PDFがありません")
    try:
        key = gemini.resolve_api_key(x_api_key)
    except gemini.ApiKeyError as e:
        return err(401, str(e))

    data = await pdf.read()
    try:
        text = await asyncio.to_thread(sources.extract_pdf_text, data)
        result = await gemini.extract_meta(key, text)
    except Exception as e:
        return err(500, gemini.error_message(e))

    meta = gemini.apply_uncertain(result.get("meta") or {}, result)
    paper = new_paper(han, meta, _stage1_analysis(result), tags=_stage1_tags(result))
    db.insert_paper(paper)
    await asyncio.to_thread(_store_pdf, paper["id"], data)
    return db.get_paper(paper["id"])


class ManualPaper(BaseModel):
    """PDF/URLもGemini解析も無い手動追加（先輩の論文など）。D班限定"""
    han: str
    title: str
    authors: Optional[list] = None
    author_kana: Optional[str] = None
    year: Optional[str] = None
    source_type: Optional[str] = None
    journal: Optional[str] = None
    editor: Optional[str] = None
    series: Optional[str] = None
    place: Optional[str] = None
    publisher: Optional[str] = None
    volume: Optional[str] = None
    issue: Optional[str] = None
    pages: Optional[str] = None
    url: Optional[str] = None


@app.post("/api/papers/manual")
def create_manual_paper(body: ManualPaper):
    if body.han != "D":
        return err(400, "手動追加はD班のみ利用できます")
    title = (body.title or "").strip()
    if not title:
        return err(400, "タイトルは必須です")

    meta = {"title": title, "source_type": (body.source_type or "book")}
    for k in ("author_kana", "year", "journal", "editor", "series", "place",
              "publisher", "volume", "issue", "pages", "url"):
        v = (getattr(body, k, None) or "").strip()
        if v:
            meta[k] = v
    if body.authors:
        meta["authors"] = [a.strip() for a in body.authors if a and a.strip()]

    paper = new_paper(body.han, meta, {}, tags=[])
    db.insert_paper(paper)
    return db.get_paper(paper["id"])


# 論文の色マーカー許可色（フロントのパレットと厳密一致。style属性に流すため必ず検証）
_MARKERS = {"#ef4444", "#f97316", "#eab308", "#22c55e", "#3b82f6", "#a855f7"}


@app.patch("/api/papers/{pid}")
async def patch_paper(pid: str, request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    paper = db.get_paper(pid)
    if not paper:
        return err(404, "not found")

    fields = {}
    if "memo" in body:
        fields["memo"] = body["memo"]
    if "notes" in body and isinstance(body["notes"], dict):
        fields["notes"] = {**paper["notes"], **body["notes"]}  # 部分更新
    if "tags" in body and isinstance(body["tags"], list):
        fields["tags"] = [str(t) for t in body["tags"] if str(t).strip()]
    if "marker" in body:
        # 許可色のみ受け付け、それ以外（クリア含む）は空に落とす
        fields["marker"] = body["marker"] if body["marker"] in _MARKERS else ""
    if "trashed" in body:
        db.set_trashed(pid, bool(body["trashed"]))
    if "meta" in body and isinstance(body["meta"], dict):
        # メタデータの手動編集（不明項目の補完など）。部分マージ
        allowed = {"title", "authors", "author_kana", "year", "journal", "volume", "issue",
                   "pages", "editor", "series", "place", "publisher", "url",
                   "source_type", "keywords"}
        edited = {k for k in body["meta"] if k in allowed}
        merged = {**paper["meta"], **{k: v for k, v in body["meta"].items() if k in allowed}}
        # 手動で編集した項目は「未確認（AI補完）」マークを解除する
        uncertain = [u for u in merged.get("_uncertain", []) if u not in edited]
        if uncertain:
            merged["_uncertain"] = uncertain
        else:
            merged.pop("_uncertain", None)
        fields["meta"] = paper["meta"] = merged
    if "han" in body:
        fields["han"] = body["han"]

    _CITATION_KEYS = ("reference", "reference_url", "intext", "intext_sub")
    manual_citation = any(k in body for k in _CITATION_KEYS)
    if manual_citation:
        # 引用文字列の直接編集（自由入力）。以後の自動再生成で上書きされないようフラグを立てる
        for k in _CITATION_KEYS:
            if k in body:
                fields[k] = str(body[k] or "")
        fields["meta"] = paper["meta"] = {**paper["meta"], "_citation_manual": True}

    if body.get("resetCitations"):
        # 手動編集を破棄し、メタデータから自動生成し直す
        fields["meta"] = paper["meta"] = {k: v for k, v in paper["meta"].items()
                                          if k != "_citation_manual"}
        fields.update(_citation_fields(paper["meta"], paper["analysis"],
                                       accessed=_added_date(paper)))
    elif (("meta" in fields or "han" in body)
          and not paper["meta"].get("_citation_manual")):
        # メタデータ・班の変更時は引用文字列を再生成（手動編集済みなら上書きしない）
        fields.update(_citation_fields(paper["meta"], paper["analysis"],
                                       accessed=_added_date(paper)))
    if fields:
        db.update_paper(pid, **fields)
    return db.get_paper(pid)


@app.delete("/api/papers/{pid}")
def remove_paper(pid: str):
    """完全削除（PDF・サムネも消える）。通常の削除はPATCH trashed=true（ゴミ箱行き）"""
    db.delete_paper(pid)
    return {"ok": True}


@app.post("/api/papers/{pid}/links")
async def add_paper_link(pid: str, request: Request):
    """他の文献との関連付けを追加（例:「この文献の参考文献に載っていた」）。
    片方向保存。逆方向（backlink）はフロントで全件スキャンして表示する"""
    paper = db.get_paper(pid)
    if not paper:
        return err(404, "not found")
    try:
        body = await request.json()
    except Exception:
        body = {}
    target_id = str(body.get("target_id") or "").strip()
    if not target_id:
        return err(400, "target_idを指定してください")
    if target_id == pid:
        return err(400, "自分自身には関連付けできません")
    target = db.get_paper(target_id)
    if not target:
        return err(404, "関連付け先の文献が見つかりません")
    note = str(body.get("note") or "").strip()
    title = (target["meta"] or {}).get("title") or ""
    links = db.add_link(pid, target_id, note, title)
    return {"links": links}


@app.delete("/api/papers/{pid}/links/{target_id}")
def remove_paper_link(pid: str, target_id: str):
    paper = db.get_paper(pid)
    if not paper:
        return err(404, "not found")
    links = db.remove_link(pid, target_id)
    return {"links": links}


# ── 新規エンドポイント ─────────────────────────────────────────────────
@app.post("/api/test-key")
async def test_key(x_api_key: Optional[str] = Header(None)):
    try:
        key = gemini.resolve_api_key(x_api_key)
        await gemini.test_api_key(key)
        return {"ok": True}
    except gemini.ApiKeyError as e:
        return err(401, str(e))
    except Exception as e:
        return err(401, f"APIキーが無効です: {gemini.error_message(e)}")


class UrlUpload(BaseModel):
    url: str
    han: str = ""


@app.post("/api/upload/url")
async def upload_url(body: UrlUpload, x_api_key: Optional[str] = Header(None)):
    try:
        meta, text, pdf_bytes = await sources.resolve_url(body.url)
    except sources.UnsafeURLError as e:
        return err(400, str(e))
    except sources.BlockedError as e:
        return err(502, str(e))
    except Exception as e:
        return err(500, f"URLの取得に失敗しました: {e}")

    analysis = {}
    tags = []
    if meta is None:
        # arXiv/DOIでない一般URL → Geminiでメタデータ抽出
        try:
            key = gemini.resolve_api_key(x_api_key)
        except gemini.ApiKeyError as e:
            return err(401, str(e))
        if not text.strip():
            return err(422, "ページからテキストを抽出できませんでした")
        try:
            result = await gemini.extract_meta(key, text)
        except Exception as e:
            return err(500, gemini.error_message(e))
        meta = gemini.apply_uncertain(result.get("meta") or {}, result)
        analysis = _stage1_analysis(result)
        tags = _stage1_tags(result)
    # 入力URLを常に採用（Geminiの推測やCrossRefのリンクで上書きしない）
    meta["url"] = body.url

    paper = new_paper(body.han, meta, analysis, tags=tags)
    db.insert_paper(paper)
    if pdf_bytes:
        await asyncio.to_thread(_store_pdf, paper["id"], pdf_bytes)
    return db.get_paper(paper["id"])


# ── SSEストリーミングアップロード（PDF/URL両対応） ──────────────────────
def _sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.post("/api/upload/stream")
async def upload_stream(pdf: UploadFile = File(None), url: Optional[str] = Form(None),
                        han: str = Form(""), mode: str = Form("full"),
                        x_api_key: Optional[str] = Header(None)):
    if not pdf and not url:
        return err(400, "PDFまたはURLを指定してください")
    try:
        key = gemini.resolve_api_key(x_api_key)
    except gemini.ApiKeyError as e:
        return err(401, str(e))

    pdf_bytes = await pdf.read() if pdf else None
    return StreamingResponse(
        _process_stream(key, han, pdf_bytes, url, mode),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _process_stream(key: str, han: str, pdf_bytes: Optional[bytes],
                          url: Optional[str], mode: str = "full"):
    """SSEイベント列: paper_created → (pdf) → meta → summary → section×8 → done / error

    2段目（8セクション解析）を実行するのは mode=="full" かつ doc_kind が論文のときだけ。
    ニュース・ブログ等は1段目の要点(key_points)で完結（トークン節約）。
    """
    paper = new_paper(han, status="processing")
    pid = paper["id"]
    db.insert_paper(paper)
    yield _sse("paper_created", paper)

    try:
        # 1. テキスト取得（arXiv/DOIならメタデータも直接取れる。arXiv・PDF直リンクはPDF本体も）
        pre_meta = None
        blocked = False
        if pdf_bytes:
            text = await asyncio.to_thread(sources.extract_pdf_text, pdf_bytes)
        else:
            try:
                pre_meta, text, pdf_bytes = await sources.resolve_url(url)
            except sources.BlockedError:
                # bot対策で直接取れないサイト（ChatGPT/Geminiでは開けるのにアプリでは開けない、
                # というケース）。Google検索グラウンディングでメタデータだけ取りにいく
                blocked = True
                text = ""
        if blocked:
            async for ev in _stream_blocked_url(key, pid, url):
                yield ev
            return
        if pdf_bytes:
            await asyncio.to_thread(_store_pdf, pid, pdf_bytes)
            yield _sse("pdf", {"id": pid, "has_pdf": True})

        # 画像主体のPDF（スキャン・デザイン資料）はテキストがほぼ取れない。
        # その場合はPDF本体をGeminiに読ませる（そうしないと著者も組織も拾えない）
        vision_pdf = pdf_bytes if (pdf_bytes and sources.is_text_poor(text)) else None

        # 2. メタデータ確定 + テーマ一言・要約・種別判定
        analysis = {}
        tags = []
        if pre_meta is not None:
            meta = pre_meta
        else:
            result = await gemini.extract_meta(key, text, pdf_bytes=vision_pdf)
            meta = gemini.apply_uncertain(result.get("meta") or {}, result)
            analysis = _stage1_analysis(result)
            tags = _stage1_tags(result)
        if url:  # 入力URLを常に採用（Geminiの推測で上書きしない）
            meta["url"] = url
        elif sources.is_homepage_url(meta.get("url") or ""):
            # PDF直アップ時、Geminiがフッターのロゴから組織トップページを拾うことがある。
            # そのURLを残すと巻末がパターン②になり無意味なURLが付くので捨てる
            meta.pop("url", None)
        meta = await _ensure_authors(key, meta, text, vision_pdf)

        c = _citation_fields(meta, analysis)
        db.update_paper(pid, meta=meta, analysis=analysis, tags=tags, **c)
        yield _sse("meta", {"id": pid, "meta": meta, "tags": tags, **c})

        if pre_meta is not None and text.strip():
            # arXiv/DOI: 本文/アブストラクトから要約系を補完
            result = await gemini.extract_meta(key, text)
            analysis = _stage1_analysis(result)
            tags = _stage1_tags(result)
            if not meta.get("summary_ja"):
                meta["summary_ja"] = (result.get("meta") or {}).get("summary_ja")
                db.update_paper(pid, meta=meta)
            db.update_paper(pid, tags=tags)
        if analysis:
            db.update_paper(pid, analysis=analysis)
            yield _sse("summary", {"id": pid, "tags": tags, **analysis})

        # 3. 8セクション解析：フルモード かつ 論文のときだけ（トークン節約）
        is_paper = analysis.get("doc_kind", "paper") == "paper"
        if mode == "full" and is_paper and (text.strip() or vision_pdf):
            async for section, content in gemini.stream_sections(key, text, pdf_bytes=vision_pdf):
                analysis[section] = content
                db.update_paper(pid, analysis=analysis)
                yield _sse("section", {"id": pid, "section": section, "content": content})

        db.update_paper(pid, status="done")
        yield _sse("done", db.get_paper(pid))
    except Exception as e:
        db.update_paper(pid, status="error")
        yield _sse("error", {"id": pid, "error": gemini.error_message(e)})
    finally:
        # クライアント切断などで途中終了した場合、processingのまま残さない
        current = db.get_paper(pid)
        if current and current["status"] == "processing":
            db.update_paper(pid, status="error")


@app.post("/api/papers/{pid}/analyze/stream")
async def analyze_stream(pid: str, x_api_key: Optional[str] = Header(None)):
    """後追いフル解析：保存済みPDF（無ければmeta.url）からテキストを取り直して8セクション生成"""
    paper = db.get_paper(pid)
    if not paper:
        return err(404, "not found")
    try:
        key = gemini.resolve_api_key(x_api_key)
    except gemini.ApiKeyError as e:
        return err(401, str(e))
    return StreamingResponse(
        _analyze_stream(key, paper),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _verify_with_crossref(meta: dict, url: str) -> dict:
    """AIが検索で拾ったメタデータを、CrossRefの正式な書誌情報で上書きして確定させる。

    ResearchGate等のbot拒否サイトでは、AIがURLのスラッグを読んで著者を
    "Mirzaei_Alavijeh" のように壊してしまうことがあった。DOIかタイトルが分かれば
    CrossRefで引き直せるので、推測ではなく正式なデータに差し替える。
    """
    doi = (meta.get("doi") or "").strip() or sources.detect_doi(url)
    if not doi:
        doi = await sources.crossref_by_title(meta.get("title") or "")
    if not doi:
        return meta
    try:
        authoritative, _ = await sources.fetch_crossref_meta(doi)
    except Exception as e:
        print(f"⚠ CrossRefでの裏取りに失敗 ({doi}): {e}")
        return meta
    merged = {**meta, **{k: v for k, v in authoritative.items() if v}}
    merged["url"] = url  # 入力URLは常に保持
    # CrossRefで確定したので「未確認」バッジは外す
    merged.pop("_uncertain", None)
    return merged


async def _stream_blocked_url(key: str, pid: str, url: str):
    """bot対策で直接取得できないURL用のフォールバック（Google検索グラウンディング）。

    本文が取れないので8セクション解析はできないが、参考文献と要約は作れる。
    ここまで来ても失敗したときだけ「PDFを直接アップロードしてください」と案内する。
    """
    try:
        result = await gemini.meta_from_url(key, url)
    except Exception as e:
        print(f"⚠ 検索フォールバックも失敗 ({url}): {gemini.error_message(e)}")
        db.update_paper(pid, status="error")
        yield _sse("error", {"id": pid, "error":
                             "このサイトは自動アクセスをブロックしていて、検索でも情報を"
                             "特定できませんでした。PDFをダウンロードして直接アップロードするか、"
                             "「✏️ 手動」から入力してください。"})
        return

    meta = gemini.apply_uncertain(result.get("meta") or {}, result)
    meta["url"] = url
    # Geminiの推測はCrossRefで裏を取る（学術論文なら著者・誌名・巻号ページが確定する）
    meta = await _verify_with_crossref(meta, url)
    meta = gemini.ensure_authors(meta)
    analysis = _stage1_analysis(result)
    tags = _stage1_tags(result)
    c = _citation_fields(meta, analysis)
    db.update_paper(pid, meta=meta, analysis=analysis, tags=tags, status="done", **c)
    yield _sse("meta", {"id": pid, "meta": meta, "tags": tags, **c})
    if analysis:
        yield _sse("summary", {"id": pid, "tags": tags, **analysis})
    yield _sse("done", db.get_paper(pid))


async def _analyze_stream(key: str, paper: dict):
    pid = paper["id"]
    try:
        pdf_file = db.pdf_path(pid)
        pdf_bytes = None
        if pdf_file.exists():
            pdf_bytes = pdf_file.read_bytes()
            text = await asyncio.to_thread(sources.extract_pdf_text, pdf_bytes)
        elif (paper["meta"] or {}).get("url"):
            _, text, _ = await sources.resolve_url(paper["meta"]["url"])
        else:
            yield _sse("error", {"id": pid, "analyze": True,
                                 "error": "解析元がありません（PDF未保存・URLなし）"})
            return
        # 画像主体のPDFはテキストが取れないので、PDF本体をGeminiに読ませる
        vision_pdf = pdf_bytes if (pdf_bytes and sources.is_text_poor(text)) else None
        if not text.strip() and not vision_pdf:
            yield _sse("error", {"id": pid, "analyze": True,
                                 "error": "テキストを抽出できませんでした"})
            return

        analysis = paper["analysis"] or {}
        async for section, content in gemini.stream_sections(key, text, pdf_bytes=vision_pdf):
            analysis[section] = content
            db.update_paper(pid, analysis=analysis)
            yield _sse("section", {"id": pid, "section": section, "content": content})
        db.update_paper(pid, status="done")
        yield _sse("done", db.get_paper(pid))
    except Exception as e:
        yield _sse("error", {"id": pid, "analyze": True, "error": gemini.error_message(e)})


@app.post("/api/papers/{pid}/enrich")
async def enrich_paper(pid: str, x_api_key: Optional[str] = Header(None)):
    """不明メタデータをGoogle検索グラウンディングで補完。

    空のフィールドだけ埋める（ユーザー入力は上書きしない）。AIの確信が低い
    フィールドは meta["_uncertain"] に記録し、手動編集で解除される。
    """
    paper = db.get_paper(pid)
    if not paper:
        return err(404, "not found")
    try:
        key = gemini.resolve_api_key(x_api_key)
    except gemini.ApiKeyError as e:
        return err(401, str(e))

    meta = paper["meta"]
    try:
        result = await gemini.enrich_meta(key, meta)
    except Exception as e:
        return err(500, gemini.error_message(e))

    filled = []
    for k, v in result["meta"].items():
        if k not in gemini.ENRICH_FIELDS or not v:
            continue
        cur = meta.get(k)
        if cur in (None, "", []):  # 空欄のみ補完
            meta[k] = v if k != "source_type" else gemini._normalize_source_type(v)
            filled.append(k)

    uncertain = sorted(set(meta.get("_uncertain", []))
                       | {u for u in result["uncertain"] if u in filled})
    if uncertain:
        meta["_uncertain"] = uncertain
    else:
        meta.pop("_uncertain", None)

    db.update_paper(pid, meta=meta,
                    **_citation_fields(meta, paper["analysis"], accessed=_added_date(paper)))
    return {"paper": db.get_paper(pid), "filled": filled,
            "uncertain": [u for u in uncertain if u in filled]}


# ══ 班のカスタマイズ（デコレーション） ═══════════════════════════════════
class TeamPatch(BaseModel):
    name: Optional[str] = None
    header_color: Optional[str] = None
    cover_pos: Optional[int] = None


_IMG_EXT = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


@app.get("/api/teams")
def get_teams():
    return db.list_teams()


@app.patch("/api/teams/{han}")
def patch_team(han: str, body: TeamPatch):
    if han not in ("A", "B", "C", "D"):
        return err(400, "班はA〜Dのいずれかです")
    db.update_team(han, **{k: v for k, v in body.model_dump().items() if v is not None})
    return db.list_teams()


@app.post("/api/teams/{han}/{kind}")
async def upload_team_asset(han: str, kind: str, image: UploadFile = File(...)):
    if han not in ("A", "B", "C", "D") or kind not in ("icon", "cover"):
        return err(400, "パラメータが不正です")
    ext = _IMG_EXT.get(image.content_type or "")
    if not ext:
        return err(422, "PNG / JPEG / WebP の画像を選んでください")
    data = await image.read()
    if len(data) > 6 * 1024 * 1024:
        return err(413, "画像は6MB以下にしてください")
    await asyncio.to_thread(db.team_asset_path(han, kind, ext).write_bytes, data)
    db.set_team_asset(han, kind, ext)
    return db.list_teams()


@app.delete("/api/teams/{han}/{kind}")
def delete_team_asset(han: str, kind: str):
    if han not in ("A", "B", "C", "D") or kind not in ("icon", "cover"):
        return err(400, "パラメータが不正です")
    db.clear_team_asset(han, kind)
    return db.list_teams()


# ══ バックアップ（エクスポート / インポート） ═══════════════════════════
# 論文の分析結果（Gemini解析＝再取得にコスト大）を失わずローカル↔本番で運ぶための
# 手段。PDF/画像バイナリとアポ管理データは対象外（分析・引用・メモ・共有リンク・
# 班設定は保持）。移行・バックアップ・deploy→修正→再deployの往復に使う。
BACKUP_VERSION = 1


@app.get("/api/export")
def export_data():
    """現在使っている論文（ゴミ箱は除外）・共有リンク・班設定をJSON1本で返す。
    ゴミ箱は「破棄済み」なので移行・バックアップの対象にしない。"""
    return {
        "version": BACKUP_VERSION,
        "exported_at": datetime.datetime.now().isoformat(),
        "papers": db.list_papers(),
        "links": appt_db.list_links(),
        "teams": db.list_teams(),
    }


@app.post("/api/import")
async def import_data(request: Request):
    """エクスポートJSONを投入。既存idはスキップ（冪等）。PDF実体は移さないため
    has_pdfは実ファイルの有無で再判定する。"""
    try:
        data = await request.json()
    except Exception:
        return err(400, "JSONの形式が正しくありません")
    if not isinstance(data, dict) or "papers" not in data:
        return err(422, "バックアップファイルの形式が正しくありません")

    added, skipped = 0, 0
    for p in data.get("papers") or []:
        pid = p.get("id")
        if not pid or db.get_paper(pid):
            skipped += 1
            continue
        p = {**p, "has_pdf": db.pdf_path(pid).exists()}
        db.insert_paper(p)
        if p.get("deleted_at"):  # ゴミ箱状態を復元（insert_paperはdeleted_atを扱わない）
            db.update_paper(pid, deleted_at=p["deleted_at"])
        added += 1

    existing_links = {(l["han"], l["label"], l["url"]) for l in appt_db.list_links()}
    link_added = 0
    for l in data.get("links") or []:
        key = (l.get("han", ""), l.get("label", ""), l.get("url", ""))
        if key in existing_links or not l.get("url"):
            continue
        appt_db.insert_link(*key)
        link_added += 1

    for t in data.get("teams") or []:
        if t.get("han") in ("A", "B", "C", "D"):
            db.update_team(t["han"], name=t.get("name", ""),
                           header_color=t.get("header_color", ""),
                           cover_pos=t.get("cover_pos", 50))

    return {"added": added, "skipped": skipped, "links_added": link_added}


if __name__ == "__main__":
    import uvicorn
    print("→ http://localhost:5050 を開いてください")
    uvicorn.run("main:app", port=5050, reload=True)
