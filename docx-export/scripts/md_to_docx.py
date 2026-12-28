#!/usr/bin/env python3
"""Markdown を docx にする（画像を埋め込む）。元の md は変えない。

使い方:
    python3 md_to_docx.py <md> --list
        画像の参照の一覧（番号・キャプション・パス・存在）を出す
    python3 md_to_docx.py <md> --out <docx> [--exclude 2 3] [--root <リポジトリの root>]
                          [--style gdocs | --reference-doc <docx>] [--number-figures] [--no-borders] [--table-width <twip>]
        docx を作り、見出し・表・画像の数を md と照合する

- frontmatter は消す（Doc の表題が二重になるため）
- 画像は `![cap](path)`（md のフォルダ基準）と `[FIG] path`（--root 基準、既定は git の root、git でなければ md のフォルダ）の 2 形式を読む
- 表には罫線を直接付ける（--no-borders で付けない）
- 表の列幅は、列の文字量に合わせて決める（--table-width で上限を変える）
- --style gdocs は、書体を Arial 11pt・見出しを黒にした雛形を使う（Google ドキュメントの既定の見た目に寄せる）
- --number-figures は、残した図（行に画像だけがあるもの）のキャプションの頭に「図1.」「図2.」…を付ける
- 照合で数が合わなければ終了コード 1
- pandoc が要る（brew install pandoc）
"""

import argparse
import html
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from pathlib import Path

FRONTMATTER = re.compile(r"\A---\n.*?\n---\n", re.S)
MD_IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FIG_LINE = re.compile(r"^\[FIG\][ \t]+(\S+\.(?:png|jpe?g|gif|svg))[ \t]*$", re.M | re.I)
HEADING = re.compile(r"^#{1,6} ", re.M)
TABLE_SEPARATOR = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$", re.M)


def strip_code_blocks(text: str) -> str:
    return re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)


def git_root(directory: Path) -> Path:
    """[FIG] の基準。git のリポジトリなら root、そうでなければ md のフォルダ"""
    result = subprocess.run(
        ["git", "-C", str(directory), "rev-parse", "--show-toplevel"], capture_output=True, text=True
    )
    return Path(result.stdout.strip()) if result.returncode == 0 else directory


def find_images(text: str, md_dir: Path, root: Path):
    images = []
    for match in re.finditer(f"{MD_IMAGE.pattern}|{FIG_LINE.pattern}", text, re.M | re.I):
        if match.group(0).startswith("!"):
            caption, raw = match.group(1), match.group(2)
            path = (md_dir / raw).resolve()
        else:
            raw = match.group(3)
            caption = ""
            path = (root / raw).resolve()
        line_start = text.rfind("\n", 0, match.start()) + 1
        line_end = text.find("\n", match.end())
        line = text[line_start:len(text) if line_end < 0 else line_end]
        # 行に画像だけがあるとき、pandoc は図（キャプション付き）にする。文中の画像は図にならない
        standalone = line.strip() == match.group(0).strip()
        images.append({"span": match.span(), "caption": caption, "raw": raw, "path": path,
                       "figure": standalone})
    for number, image in enumerate(images, start=1):
        image["number"] = number
    return images


def build_copy(text: str, images, exclude: set[int], number_figures: bool = False) -> str:
    pieces, cursor, figure = [], 0, 0
    for image in images:
        start, end = image["span"]
        pieces.append(text[cursor:start])
        if image["number"] not in exclude:
            caption = image["caption"]
            if number_figures and image["figure"]:
                figure += 1
                caption = f"図{figure}. {caption}".rstrip()
            pieces.append(f"![{caption}]({image['path']})")
        cursor = end
    pieces.append(text[cursor:])
    return "".join(pieces)


BORDERS = "<w:tblBorders>" + "".join(
    f'<w:{side} w:val="single" w:sz="4" w:space="0" w:color="999999"/>'
    for side in ("top", "left", "bottom", "right", "insideH", "insideV")
) + "</w:tblBorders>"


def add_table_borders(docx: Path) -> None:
    """表に罫線を直接付ける（pandoc の既定の表には罫線が無く、Google Docs でも罫線なしになるため）"""
    with zipfile.ZipFile(docx) as source:
        items = [(info, source.read(info.filename)) for info in source.infolist()]
    with zipfile.ZipFile(docx, "w", zipfile.ZIP_DEFLATED) as target:
        for info, data in items:
            if info.filename == "word/document.xml":
                xml = data.decode()
                # tblBorders は tblW の後、tblLook の前に置く（OOXML の要素の順番）
                xml = re.sub(r"(<w:tblPr>(?:(?!</w:tblPr>).)*?<w:tblW [^>]*/>)", r"\1" + BORDERS, xml)
                data = xml.encode()
            target.writestr(info, data)


# 表の列幅。単位は twip（1/20 ポイント）。本文 11pt の全角 1 文字を 220 とする
FULL_WIDTH_CHAR, CELL_PADDING, MIN_COLUMN = 220, 380, 900
TABLE_WIDTH = {"gdocs": 14400, "pandoc": 9360}   # 表の幅の上限。ページ分けなしの Google ドキュメントは本文の幅より広くできる


def _text_width(text: str) -> int:
    return sum(FULL_WIDTH_CHAR if unicodedata.east_asian_width(c) in "WFA" else FULL_WIDTH_CHAR * 0.56 for c in text)


def column_widths(rows, limit: int) -> list:
    """列の文字量から幅を決める。収まるときは折り返さない幅にし、収まらないときは長い列だけを文字量の平方根の比で縮める"""
    columns = list(zip(*rows))
    # 長い見出し（全角 6 文字より長いもの）は 2 行に折り返す前提で数え、中身の短い列が見出しだけで広がらないようにする
    head = [w if (w := _text_width(column[0])) <= 6 * FULL_WIDTH_CHAR else max(6 * FULL_WIDTH_CHAR, w * 0.6) for column in columns]
    natural = [max(MIN_COLUMN, int(max([h, *(_text_width(c) for c in column[1:])])) + CELL_PADDING)
               for h, column in zip(head, columns)]
    if sum(natural) <= limit:
        return natural
    # 折り返しの無い短い列から順に幅を確定し、残りの幅を長い列で分ける
    widths, rest, open_columns = [0] * len(natural), limit, sorted(range(len(natural)), key=lambda i: natural[i])
    while open_columns:
        first = open_columns[0]
        if natural[first] > rest / len(open_columns):
            break
        widths[first] = natural[first]
        rest -= natural[first]
        open_columns.pop(0)
    # 1 行の長さでなく列全体の文字量も見る（1 行だけ長い列に幅を取られないようにする）
    weight = {i: (natural[i] * sum(_text_width(c) for c in columns[i]) / len(columns[i])) ** 0.25 for i in open_columns}
    for i in open_columns:
        widths[i] = int(rest * weight[i] / sum(weight.values()))
    return widths


def _cell_text(cell: str) -> str:
    """セルの中で最も長い行の文字"""
    lines = re.split(r"<w:br\s*/>|</w:p>", cell)
    texts = [html.unescape("".join(re.findall(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>", line))) for line in lines]
    return max(texts, key=_text_width)


def set_column_widths(xml: str, limit: int) -> str:
    """表の列幅を、列の文字量に合わせて書き込む（pandoc の既定は等幅か、md の区切り行のハイフンの数の比）"""
    def resize(match: re.Match) -> str:
        table = match.group(0)
        rows = [re.findall(r"<w:tc>.*?</w:tc>", row, re.S) for row in re.findall(r"<w:tr[ >].*?</w:tr>", table, re.S)]
        if not rows or len({len(row) for row in rows}) != 1 or "<w:gridSpan" in table:
            return table   # 結合したセルのある表は触らない
        widths = column_widths([[_cell_text(cell) for cell in row] for row in rows], limit)
        grid = "<w:tblGrid>" + "".join(f'<w:gridCol w:w="{w}"/>' for w in widths) + "</w:tblGrid>"
        table = re.sub(r"<w:tblGrid\s*/>|<w:tblGrid>.*?</w:tblGrid>", grid, table, count=1, flags=re.S)
        table = re.sub(r"<w:tblW [^>]*/>", f'<w:tblW w:type="dxa" w:w="{sum(widths)}"/>', table, count=1)

        def resize_row(row: re.Match) -> str:
            remaining = iter(widths)

            def resize_cell(cell: re.Match) -> str:
                body = re.sub(r"<w:tcW [^>]*/>", "", cell.group(0))
                width = f'<w:tcW w:w="{next(remaining)}" w:type="dxa"/>'
                body = re.sub(r"<w:tcPr\s*/>", "<w:tcPr></w:tcPr>", body, count=1)
                if "<w:tcPr>" in body:
                    return body.replace("<w:tcPr>", "<w:tcPr>" + width, 1)
                return body.replace("<w:tc>", f"<w:tc><w:tcPr>{width}</w:tcPr>", 1)

            return re.sub(r"<w:tc>.*?</w:tc>", resize_cell, row.group(0), flags=re.S)

        return re.sub(r"<w:tr[ >].*?</w:tr>", resize_row, table, flags=re.S)

    return re.sub(r"<w:tbl>.*?</w:tbl>", resize, xml, flags=re.S)


def rewrite_document(docx: Path, change) -> None:
    with zipfile.ZipFile(docx) as source:
        items = [(info, source.read(info.filename)) for info in source.infolist()]
    with zipfile.ZipFile(docx, "w", zipfile.ZIP_DEFLATED) as target:
        for info, data in items:
            target.writestr(info, change(data.decode()).encode() if info.filename == "word/document.xml" else data)


HEADING_SIZES = {"Title": 52, "Heading1": 40, "Heading2": 32, "Heading3": 28, "Heading4": 24,
                 "Heading5": 22, "Heading6": 22}   # 半ポイント。Google ドキュメントの既定の大きさ
BLACK_STYLES = re.compile(r"^(Title|Subtitle|Heading\d|TOCHeading)(Char)?$")   # 色を外して黒にするスタイル
PLAIN_STYLES = re.compile(r"^(Caption|ImageCaption|TableCaption|Heading\d)(Char)?$")   # 斜体を外すスタイル
STYLE_BLOCK = re.compile(r'<w:style\b[^>]*w:styleId="([^"]+)"[^>]*>.*?</w:style>', re.S)


def _set_size(block: str, size: int) -> str:
    if re.search(r"<w:sz\b", block):
        block = re.sub(r'<w:sz w:val="\d+"(\s*)/>', f'<w:sz w:val="{size}"\\1/>', block)
        return re.sub(r'<w:szCs w:val="\d+"(\s*)/>', f'<w:szCs w:val="{size}"\\1/>', block)
    rpr = f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
    if re.search(r"<w:rPr\s*>", block):
        return re.sub(r"(<w:rPr\s*>)", r"\1" + rpr, block, count=1)
    return block.replace("</w:style>", f"<w:rPr>{rpr}</w:rPr></w:style>")


def _patch_style(match: re.Match) -> str:
    style_id, block = match.group(1), match.group(0)
    # テーマの書体だけを外し、既定の Arial を継がせる（コードの Consolas など明示の書体は残す）
    block = re.sub(r"<w:rFonts\b(?=[^>]*Theme=)[^>]*/>", "", block)
    if BLACK_STYLES.match(style_id):
        block = re.sub(r"<w:color\b[^>]*/>", "", block)
    if PLAIN_STYLES.match(style_id):
        block = re.sub(r"<w:iCs\s*/>|<w:i\s*/>", "", block)   # 和文の斜体は読みにくい
    if style_id in HEADING_SIZES:
        block = _set_size(block, HEADING_SIZES[style_id])
    return block


def make_gdocs_reference(path: Path) -> None:
    """pandoc の既定の雛形を、Google ドキュメントの既定の見た目（Arial 11pt・黒の見出し）に寄せて書き出す"""
    data = subprocess.run(["pandoc", "--print-default-data-file", "reference.docx"],
                          check=True, capture_output=True).stdout
    source_path = path.with_suffix(".src.docx")
    source_path.write_bytes(data)
    arial = '<w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:eastAsia="Arial" w:cs="Arial"/>'
    with zipfile.ZipFile(source_path) as source, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename == "word/styles.xml":
                xml = data.decode()
                defaults = re.search(r"<w:rPrDefault>.*?</w:rPrDefault>", xml, re.S)
                if defaults is None:
                    raise SystemExit("pandoc の雛形に既定の書式（rPrDefault）がありません")
                block = re.sub(r"<w:rFonts\b[^>]*/>", "", defaults.group(0))
                block = re.sub(r"<w:szCs\b[^>]*/>|<w:sz\b[^>]*/>", "", block)
                block = re.sub(r"(<w:rPr\s*>)", r"\1" + arial + '<w:sz w:val="22"/><w:szCs w:val="22"/>', block, count=1)
                block = block.replace('w:eastAsia="zh-CN"', 'w:eastAsia="ja-JP"')
                xml = xml[:defaults.start()] + block + xml[defaults.end():]
                xml = STYLE_BLOCK.sub(_patch_style, xml)
                data = xml.encode()
            target.writestr(info, data)
    source_path.unlink()


def count_structure(markdown: str) -> dict:
    body = strip_code_blocks(markdown)
    return {
        "見出し": len(HEADING.findall(body)),
        "表": len(TABLE_SEPARATOR.findall(body)),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("md")
    parser.add_argument("--out")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--exclude", type=int, nargs="*", default=[])
    parser.add_argument("--root")
    parser.add_argument("--reference-doc")
    parser.add_argument("--style", choices=["pandoc", "gdocs"], default="pandoc",
                        help="gdocs: Arial 11pt・黒の見出しの雛形を使う（--reference-doc と併用しない）")
    parser.add_argument("--number-figures", action="store_true", help="画像のキャプションの頭に 図N. を付ける")
    parser.add_argument("--no-borders", action="store_true", help="表に罫線を付けない（--reference-doc の書式に任せるとき）")
    parser.add_argument("--table-width", type=int, default=None,
                        help="表の幅の上限（twip。既定は --style gdocs で 14400、ほかは 9360）。-1 で列幅を変えない")
    args = parser.parse_args()

    md_path = Path(args.md).resolve()
    if not md_path.exists():
        print(f"md がありません: {md_path}", file=sys.stderr)
        return 2
    text = FRONTMATTER.sub("", md_path.read_text(), count=1)
    root = Path(args.root).resolve() if args.root else git_root(md_path.parent)
    images = find_images(text, md_path.parent, root)

    if args.list or not args.out:
        print("| # | キャプション | パス | 存在 |")
        print("|---|---|---|---|")
        for image in images:
            exists = "OK" if image["path"].exists() else "無い"
            print(f"| {image['number']} | {image['caption'] or '(無し)'} | {image['raw']} | {exists} |")
        return 0

    if args.style != "pandoc" and args.reference_doc:
        print("--style と --reference-doc は一緒に使えません", file=sys.stderr)
        return 2
    if not shutil.which("pandoc"):
        print("pandoc がありません（brew install pandoc）", file=sys.stderr)
        return 2
    exclude = set(args.exclude)
    missing = [i for i in images if i["number"] not in exclude and not i["path"].exists()]
    if missing:
        for image in missing:
            print(f"画像がありません: #{image['number']} {image['raw']}", file=sys.stderr)
        return 2

    copy = build_copy(text, images, exclude, args.number_figures)
    out = Path(args.out).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        copy_path = Path(work) / "copy.md"
        copy_path.write_text(copy)
        command = ["pandoc", str(copy_path), "-f", "gfm+implicit_figures", "-o", str(out)]
        if args.reference_doc:
            command += ["--reference-doc", str(Path(args.reference_doc).expanduser())]
        elif args.style == "gdocs":
            reference = Path(work) / "gdocs-reference.docx"
            make_gdocs_reference(reference)
            command += ["--reference-doc", str(reference)]
        subprocess.run(command, check=True)
        if not args.no_borders:
            add_table_borders(out)
        table_width = args.table_width or TABLE_WIDTH["pandoc" if args.reference_doc else args.style]
        if table_width > 0:
            rewrite_document(out, lambda xml: set_column_widths(xml, table_width))
        roundtrip = subprocess.run(
            ["pandoc", str(out), "-t", "gfm"], check=True, capture_output=True, text=True
        ).stdout

    expected = count_structure(copy)
    expected["画像"] = len(images) - len(exclude & {i["number"] for i in images})
    actual = count_structure(roundtrip)
    actual["画像"] = len(re.findall(r"<img |!\[", roundtrip))

    print(f"docx: {out}")
    print("| 項目 | md | docx |")
    print("|---|---|---|")
    ok = True
    for key in ("見出し", "表", "画像"):
        mark = "" if expected[key] == actual[key] else " ← 不一致"
        ok = ok and not mark
        print(f"| {key} | {expected[key]} | {actual[key]}{mark} |")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
