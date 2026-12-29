"""一時DATA_DIRで重複判定APIを検証。外部通信・Gemini不要。"""
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
endpoint = "/api/upload/duplicates"

with tempfile.TemporaryDirectory() as tmp:
    os.environ["DATA_DIR"] = tmp
    import db
    import main

    db.LEGACY_JSON = Path(tmp) / "papers.json"
    db.init()
    url = "https://Example.org/Doc/?utm_source=x&id=42&UTM_medium=y#top"
    pdf = b"%PDF-1.4\noriginal"
    for pid, han in (("one", "A"), ("two", "B"), ("missing", "C")):
        p = main.new_paper(han, status="done")
        p.update(id=pid, has_pdf=True, meta={"title": pid, "url": url if han != "C" else "https://["})
        db.insert_paper(p)
    db.set_trashed("two", True)
    db.pdf_path("one").write_bytes(pdf)
    db.pdf_path("two").write_bytes(pdf)
    before = [db.list_papers(t) for t in (False, True)]
    expected = [{"id": "one", "title": "one", "han": "A", "trashed": False},
                {"id": "two", "title": "two", "han": "B", "trashed": True}]
    client = TestClient(main.app, headers={"X-Access-Code": main.ACCESS_CODE})

    def check(**kwargs):
        response = client.post(endpoint, **kwargs)
        assert response.status_code == 200, response.text
        return response.json()

    with patch.object(main.sources, "resolve_url") as resolve, patch.object(main.gemini, "extract_meta") as extract:
        clean = check(data={"url": "https://example.org/Doc?id=42&utm_term=z"})
        assert clean["matches"] == expected
        assert check(data={"url": url}) == clean
        for suffix in ("Doc?id=43", "Doc", "doc?id=42", "Doc?id=42&x="):
            assert not check(data={"url": "https://example.org/" + suffix})["matches"]
        assert check(files={"pdf": ("renamed.pdf", pdf)})["matches"] == expected
        assert not check(files={"pdf": ("one.pdf", pdf[:-1] + b"!")})["matches"]
        resolve.assert_not_called()
        extract.assert_not_called()

    for args in ({}, {"data": {"url": "bad"}}, {"files": {"pdf": ("empty.pdf", b"")}},
                 {"data": {"url": url}, "files": {"pdf": ("one.pdf", pdf)}}):
        response = client.post(endpoint, **args)
        assert response.status_code == 400 and set(response.json()) == {"error"}
    with patch.object(db, "list_papers", side_effect=OSError):
        response = client.post(endpoint, data={"url": url})
        assert response.status_code == 500 and set(response.json()) == {"error"}
    assert before == [db.list_papers(t) for t in (False, True)]
    assert db.pdf_path("one").read_bytes() == pdf
    client.close()
print("✓ duplicates")
