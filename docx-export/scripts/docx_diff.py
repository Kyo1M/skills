#!/usr/bin/env python3
"""2 つの docx の文言を、段落（改行ごと）と表の行の単位で比べる。標準ライブラリだけで動く。

使い方:
    python3 docx_diff.py <前.docx> <後.docx>
        増えた行を +、消えた行を - で出す（書式と空白の違いは無視する）
    python3 docx_diff.py <前.docx> <後.docx> --mark <出力.docx>
        <後> の写しを作り、<前> に無い行の文字を赤にする（表は、変わったセルだけ）

- 版を上げる前：作ったときの docx（または正本の md から作り直した docx）と、いまの Google ドキュメントを書き出した
  docx を比べ、Google ドキュメント側の直接編集を洗い出す
- 打ち合わせ用：前の版との違いを赤字にした docx を作る。消した箇所と、画像の差し替えは赤字に出ない
"""

import argparse
import difflib
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
RED = "C00000"


def squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def paragraph_lines(paragraph):
    """段落を改行（w:br）で分け、(文言, 文字のある run の一覧) を返す"""
    lines, text, runs = [], "", []
    for run in paragraph.iter(W + "r"):
        for child in run:
            if child.tag == W + "br":
                lines.append((squash(text), runs))
                text, runs = "", []
            elif child.tag == W + "t":
                text += child.text or ""
                if run not in runs:
                    runs.append(run)
            elif child.tag == W + "drawing":
                text += "[画像]"
    lines.append((squash(text), runs))
    return [line for line in lines if line[0]]


def read(path):
    """文書を上から順に、("p", 文言, runs) と ("row", セルの文言の一覧, セルごとの runs) の並びにする"""
    with zipfile.ZipFile(path) as source:
        data = source.read("word/document.xml")
    for _, (prefix, uri) in ET.iterparse(_bytes(data), events=["start-ns"]):
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(data)
    items = []

    def walk(node):
        for child in node:
            if child.tag == W + "p":
                items.extend(("p", text, runs) for text, runs in paragraph_lines(child))
            elif child.tag == W + "tbl":
                for row in child.iter(W + "tr"):
                    cells = [[line for p in cell.iter(W + "p") for line in paragraph_lines(p)]
                             for cell in row.findall(W + "tc")]
                    items.append(("row", ["".join(t for t, _ in cell) for cell in cells],
                                  [[r for _, runs in cell for r in runs] for cell in cells]))
            elif child.tag in (W + "sdt", W + "sdtContent"):
                walk(child)

    walk(root.find(W + "body"))
    return root, items


def _bytes(data):
    import io
    return io.BytesIO(data)


def label(item):
    return item[1] if item[0] == "p" else "| " + " | ".join(item[1])


def paint(run):
    properties = run.find(W + "rPr")
    if properties is None:
        properties = ET.Element(W + "rPr")
        run.insert(0, properties)
    for color in properties.findall(W + "color"):
        properties.remove(color)
    color = ET.Element(W + "color", {W + "val": RED})
    # OOXML の要素の順番：color は sz・u などより前、書体・太字・斜体などより後
    before = {W + t for t in ("rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps", "strike", "dstrike",
                              "outline", "shadow", "emboss", "imprint", "noProof", "snapToGrid", "vanish", "webHidden")}
    position = sum(1 for child in properties if child.tag in before)
    properties.insert(position, color)


def mark(old_items, new_items):
    old_lines = {item[1] for item in old_items if item[0] == "p"}
    old_rows = [item[1] for item in old_items if item[0] == "row"]
    old_first = {}
    for cells in old_rows:
        old_first.setdefault(cells[0], set()).update(cells)
    painted = 0
    for kind, text, runs in new_items:
        if kind == "p":
            if text not in old_lines:
                painted += 1
                for run in runs:
                    paint(run)
        elif text not in old_rows:
            painted += 1
            known = old_first.get(text[0], set())   # 先頭の列が同じ行があれば、変わったセルだけを赤にする
            for cell, cell_runs in zip(text, runs):
                if cell not in known:
                    for run in cell_runs:
                        paint(run)
    return painted


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("old")
    parser.add_argument("new")
    parser.add_argument("--mark", metavar="OUT")
    args = parser.parse_args()
    _, old_items = read(args.old)
    root, new_items = read(args.new)

    if args.mark:
        painted = mark(old_items, new_items)
        with zipfile.ZipFile(args.new) as source, zipfile.ZipFile(args.mark, "w", zipfile.ZIP_DEFLATED) as target:
            for info in source.infolist():
                data = source.read(info.filename)
                if info.filename == "word/document.xml":
                    data = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
                target.writestr(info, data)
        print(f"赤字にした行: {painted}（全 {len(new_items)} 行） → {args.mark}")
        return 0

    changes = [line for line in difflib.unified_diff([label(i) for i in old_items], [label(i) for i in new_items],
                                                     lineterm="", n=0) if not line.startswith(("---", "+++"))]
    print("\n".join(changes) if changes else "文言の違いはありません")
    return 0


if __name__ == "__main__":
    sys.exit(main())
