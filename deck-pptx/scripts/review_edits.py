# /// script
# requires-python = ">=3.10"
# dependencies = ["python-pptx>=1.0", "lxml"]
# ///
"""依頼者が返した pptx から、コメントと直接の書き直しを一覧にする。

    uv run review_edits.py <依頼者が返した pptx> [--base <渡した版の pptx>]

- コメント：ページ・付いている図形（表ならセルの行頭）・コメントの文字・返信を出す
- 直接の書き直し（--base を渡したとき）：渡した版と図形の ID で突き合わせ、
  文言が変わった図形・位置か大きさが変わった図形・足された図形・外された図形を出す。
  ページを足し引きされたときは、中身の近さでページを対応付けてから比べ、足されたページ・外されたページを出す

文字の大きさ・色・太字の変更は見ない（文言と配置だけ）。読むだけで、ファイルは書き換えない。
"""
import argparse
import difflib
import sys

from lxml import etree
from pptx import Presentation

NS = {"p188": "http://schemas.microsoft.com/office/powerpoint/2018/8/main",
      "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
SKIP_NAMES = ("SlideNumber", "スライド番号")   # PowerPoint が開くたびに振り直す枠


def title_of(s):
    for sh in s.shapes:
        if sh.has_text_frame and (sh.name in ("slide-title", "Title 1", "タイトル 1") or
                                  (sh.is_placeholder and sh.placeholder_format.type in (1, 3))):
            return sh.text_frame.text.replace("\n", " ")[:40]
    return ""


def shape_text(sh):
    if sh.has_text_frame:
        return sh.text_frame.text
    if getattr(sh, "has_table", False) and sh.has_table:
        return "\n".join(" | ".join(c.text for c in r.cells) for r in sh.table.rows)
    return ""


def walk(shapes):
    for sh in shapes:
        if sh.shape_type == 6:   # グループ
            yield from walk(sh.shapes)
        else:
            yield sh


def cell_at(sh, row_id, col_id):
    """表のセル（a16:rowId / a16:colId の値）から、セルの文字と行頭の文字を返す"""
    tbl = sh._element.find(".//{%s}tbl" % NS["a"])
    cols = tbl.findall("{%s}tblGrid/{%s}gridCol" % (NS["a"], NS["a"]))
    ci = next((i for i, c in enumerate(cols) for e in c.iter() if e.get("val") == col_id), None)
    for r in tbl.findall("{%s}tr" % NS["a"]):
        if any(e.get("val") == row_id for e in r.iter() if etree.QName(e).localname == "rowId") and ci is not None:
            tcs = r.findall("{%s}tc" % NS["a"])
            txt = lambda tc: "".join(t.text or "" for t in tc.iter("{%s}t" % NS["a"]))
            head = next((txt(tc) for tc in tcs[:2] if txt(tc).strip()), "")   # 結合した左端の列は空になる
            return txt(tcs[ci]), head
    return None, None


def anchor_of(s, cm):
    sid = row = col = None
    cp = ln = None
    for lst in cm:
        if not etree.QName(lst).localname.endswith("MkLst"):
            continue
        for e in lst.iter():
            t = etree.QName(e).localname
            if t in ("spMk", "graphicFrameMk", "picMk", "cxnSpMk", "grpSpMk") and e.get("id"):
                sid = e.get("id")
            elif t == "tcMk":
                row, col = e.get("rowId"), e.get("colId")
            elif t == "txMk":
                cp, ln = int(e.get("cp", 0)), int(e.get("len", 0))
    if not sid:
        return "ページ全体"
    sh = next((x for x in walk(s.shapes) if str(x.shape_id) == sid), None)
    if sh is None:
        return f"図形 id={sid}（見つからない）"
    if row:
        ct, first = cell_at(sh, row, col)
        frag = ct[cp:cp + ln] if (ct and cp is not None and ln) else ct
        return f"表（行頭「{first}」）のセル：{frag}"
    if sh.has_text_frame:
        tx = sh.text_frame.text
        frag = tx[cp:cp + ln] if (cp is not None and ln) else tx[:40]
        return f"{sh.name}：{frag}"
    return sh.name


def comments(prs):
    out = []
    for i, s in enumerate(prs.slides, 1):
        for rel in s.part.rels.values():
            if "comments" not in rel.reltype or rel.is_external:
                continue
            root = etree.fromstring(rel.target_part.blob)
            for cm in root.iter("{%s}cm" % NS["p188"]):
                body = cm.find("p188:txBody", NS)
                text = "".join(body.itertext()) if body is not None else ""
                replies = ["".join(r.find("p188:txBody", NS).itertext())
                           for r in cm.iter("{%s}reply" % NS["p188"]) if r.find("p188:txBody", NS) is not None]
                out.append((i, title_of(s), anchor_of(s, cm), text, replies))
            # 旧形式のコメント（p:cmLst）
            for c in root.iter("{http://schemas.openxmlformats.org/presentationml/2006/main}cm"):
                out.append((i, title_of(s), "ページ全体", "".join(c.itertext()), []))
    return out


def page_key(s):
    """ページの中身の手がかり（図形の ID と文言の組）"""
    return {(sh.shape_id, shape_text(sh)) for sh in walk(s.shapes) if sh.name not in SKIP_NAMES}


def match_pages(a, b):
    """返った版の各ページに、渡した版のいちばん近いページを当てる（似ていなければ None＝足されたページ）"""
    ka, kb = [page_key(s) for s in a], [page_key(s) for s in b]
    pairs = sorted(((len(x & y) / max(1, len(x | y)), j, i) for j, y in enumerate(kb) for i, x in enumerate(ka)),
                   reverse=True)
    m, used = {}, set()
    for sim, j, i in pairs:
        if sim >= 0.2 and j not in m and i not in used:
            m[j] = i
            used.add(i)
    return [m.get(j) for j in range(len(b))]


def edits(base, got):
    a, b = list(base.slides), list(got.slides)
    out = []
    if len(a) == len(b):
        idx = list(range(len(b)))
    else:
        idx = match_pages(a, b)
        moved = [f"p{j + 1}←渡した版 p{i + 1}" for j, i in enumerate(idx) if i is not None and i != j]
        out.append(f"ページの数が異なる（渡した版 {len(a)} 枚、返った版 {len(b)} 枚）。中身の近さでページを対応付けた："
                   + ("、".join(moved) or "並びは同じ"))
        for j, i in enumerate(idx):
            if i is None:
                out.append(f"p{j + 1}「{title_of(b[j])}」 足されたページ（図形 {len(b[j].shapes)} 個）")
        for i in sorted(set(range(len(a))) - {i for i in idx if i is not None}):
            out.append(f"渡した版 p{i + 1}「{title_of(a[i])}」 外されたページ")
    for j, i in enumerate(idx, 1):
        if i is None:
            continue
        x, y = a[i], b[j - 1]
        dx = {sh.shape_id: sh for sh in walk(x.shapes) if sh.name not in SKIP_NAMES}
        dy = {sh.shape_id: sh for sh in walk(y.shapes) if sh.name not in SKIP_NAMES}
        head = f"p{j}「{title_of(y)}」" + (f"（渡した版 p{i + 1}）" if i + 1 != j else "")
        for k in sorted(set(dx) - set(dy)):
            out.append(f"{head} 外された：{dx[k].name} {shape_text(dx[k])[:60]!r}")
        for k in sorted(set(dy) - set(dx)):
            out.append(f"{head} 足された：{dy[k].name} {shape_text(dy[k])[:60]!r}")
        for k in sorted(set(dx) & set(dy)):
            p, q = dx[k], dy[k]
            tp, tq = shape_text(p), shape_text(q)
            if tp != tq:
                lines = [l for l in difflib.unified_diff(tp.splitlines(), tq.splitlines(), lineterm="", n=0)
                         if not l.startswith(("---", "+++", "@@"))]
                out.append(f"{head} 文言が変わった：{q.name}\n" + "\n".join("    " + l for l in lines))
            geo = lambda s_: (s_.left, s_.top, s_.width, s_.height)
            if geo(p) != geo(q):
                k_ = base.slide_width / 1920
                d = [round((v - u) / k_) for u, v in zip(geo(p), geo(q))]
                out.append(f"{head} 位置・大きさが変わった：{q.name}（px の差 left,top,w,h = {d}）")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pptx")
    ap.add_argument("--base")
    a = ap.parse_args()
    got = Presentation(a.pptx)
    cs = comments(got)
    print(f"## コメント（{len(cs)} 件）\n")
    for i, t, anc, text, replies in cs:
        print(f"- p{i}「{t}」 対象：{anc.replace(chr(11), ' ')}")
        print(f"  - {text}".replace("\n", "\n    "))
        for r in replies:
            print(f"  - 返信：{r}")
    if a.base:
        es = edits(Presentation(a.base), got)
        print(f"\n## 直接の書き直し（{len(es)} 件）\n")
        for e in es:
            print(f"- {e}")
        if not es:
            print("- なし（文言・配置・図形の数は渡した版と同じ）")
        print("\n文字の大きさ・色・太字の変更は見ていない。")


if __name__ == "__main__":
    sys.exit(main())
