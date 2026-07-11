"""文献同士の関連付け（db.add_link / remove_link / 完全削除時の掃除）のテスト。

本番の papers.db は触らず、一時ディレクトリを DATA_DIR にして検証する。
実行: .venv/bin/python scripts/test_links.py
"""

import os
import sys
import tempfile
from pathlib import Path

# db をインポートする前に DATA_DIR を差し替える（本番DBを汚さない）
_TMP = tempfile.mkdtemp(prefix="paper-manager-test-")
os.environ["DATA_DIR"] = _TMP
sys.path.insert(0, str(Path(__file__).parent.parent))

import db  # noqa: E402

FAILS = []


def check(label, actual, expected):
    if actual == expected:
        print(f"  ✓ {label}")
    else:
        FAILS.append(label)
        print(f"  ✗ {label}\n      期待: {expected!r}\n      実際: {actual!r}")


def make(pid, title):
    db.insert_paper({
        "id": pid, "han": "D", "meta": {"title": title}, "analysis": {},
        "intext": "", "reference": "", "added_at": "2026-07-12T00:00:00",
    })


db.init()
make("p1", "本論文")
make("p2", "参考文献に載っていた論文")
make("p3", "別の論文")

print("== 関連付けの追加 ==")
links = db.add_link("p1", "p2", "この文献の参考文献に載っていた", "参考文献に載っていた論文")
check("1件追加される", len(links), 1)
check("target_id", links[0]["id"], "p2")
check("note", links[0]["note"], "この文献の参考文献に載っていた")
check("タイトルのスナップショットを保持", links[0]["title"], "参考文献に載っていた論文")
check("DBに永続化される", len(db.get_paper("p1")["links"]), 1)
check("相手側には自動で入らない（片方向）", db.get_paper("p2")["links"], [])

print("== 同じ相手への再追加は上書き（重複しない） ==")
links = db.add_link("p1", "p2", "やっぱり引用元だった", "参考文献に載っていた論文")
check("件数は1のまま", len(links), 1)
check("noteが更新される", links[0]["note"], "やっぱり引用元だった")

print("== 複数の関連付け ==")
db.add_link("p1", "p3", "", "別の論文")
check("2件になる", len(db.get_paper("p1")["links"]), 2)
check("p3からp1への逆向きは保存しない", db.get_paper("p3")["links"], [])

print("== 関連付けの解除 ==")
links = db.remove_link("p1", "p3")
check("1件に戻る", [l["id"] for l in links], ["p2"])
check("存在しない相手の解除は無害", [l["id"] for l in db.remove_link("p1", "zzz")], ["p2"])

print("== 完全削除すると、他文献からの関連付けも消える（宙ぶらりん参照の防止） ==")
db.add_link("p3", "p2", "こちらも参照", "参考文献に載っていた論文")
check("削除前: p1もp3もp2を参照",
      (len(db.get_paper("p1")["links"]), len(db.get_paper("p3")["links"])), (1, 1))
db.delete_paper("p2")
check("p2は消えた", db.get_paper("p2"), None)
check("p1のp2への関連付けも消えた", db.get_paper("p1")["links"], [])
check("p3のp2への関連付けも消えた", db.get_paper("p3")["links"], [])

print("== 存在しない論文への操作 ==")
check("add_linkはNone", db.add_link("zzz", "p1", "", ""), None)
check("remove_linkはNone", db.remove_link("zzz", "p1"), None)

print()
if FAILS:
    print(f"❌ {len(FAILS)}件失敗: {FAILS}")
    sys.exit(1)
print("✅ links 全テスト合格")
