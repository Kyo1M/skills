# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""構成 md を読む。

    uv run outline.py --check <構成 md>    # 読めなかった行・知らない欄・ID の重複を出し、1 つでもあれば失敗で止める。
                                          # 分量の上限（type-map.md）を超えた箇所も「分量」の行で出す（こちらは失敗にしない）
    uv run outline.py --dump <構成 md>     # ページごとに読んだ中身を出す

build.py からは `pages = outline.read(path)` で読み、`page = outline.by_id(pages, "S3")` でページを取る。

読む文法:
- ページの見出しは `###` か `####` ＋ ID ＋題。ID は英字 1 字＋番号＋枝番（S1・A2・S7b・R1）
- 欄は `- **タイトル**: …` の形（全角コロン、欄名の後ろの括弧書きも読む）。題の欄が無ければ見出しの題を使う
- 太字でない `- 副題：…`・`- 流用元：…` などは、PLAIN_SHOWN・PLAIN_HIDDEN の欄名のときだけ欄として読む（載せる欄は値だけを照合する）
- リード文は 1 行の値・子の箇条書き・`**リード文**` の後の段落のどれでもよい
- ボディは `- **ボディ**:` の子の箇条書きと、欄でない箇条書き。階層を保って読む
- md の表、図のパス（`…png`・`![…](…)`）、図版指示（`- **図版指示**:` か `**図版**：`）の型の名前
"""
from __future__ import annotations

import math
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
PAGE = re.compile(r"^#{3,4}\s+(?P<id>[A-Za-z]\d+[a-z]?)\b\s*(?P<title>.*)$")
PAREN = r"(?:[（(](?:[^（）()]|[（(][^（）()]*[）)])*[）)])?"  # 欄名の後ろの括弧書き（1 段の入れ子まで）
FIELD = re.compile(r"^(?P<ind> *)- \*\*(?P<name>[^*]+?)\*\*" + PAREN + r"\s*[:：]\s?(?P<val>.*)$")
FIELD_BARE = re.compile(r"^(?P<ind> *)- \*\*(?P<name>[^*]+?)\*\*" + PAREN + r"\s*$")
# 太字でない欄（`- 副題：…`）。PLAIN の欄名のときだけ欄として読み、ほかは本文の箇条書きにする
FIELD_PLAIN = re.compile(r"^- (?P<name>[^*：:\s][^：:]{0,7}?)[：:]\s?(?P<val>.*)$")
ITEM = re.compile(r"^(?P<ind> *)(?:[-*+]|\d+\.)\s+(?P<text>.*)$")
BOLD_PARA = re.compile(r"^\*\*(?P<name>[^*]+?)\*\*" + PAREN + r"\s*(?:[:：]\s*(?P<val>.*))?$")
FIGURE = re.compile(r"`([^`]+\.(?:png|jpe?g|gif))`|!\[[^\]]*\]\(([^)]+)\)")

# 載せる欄と載せない欄
SHOWN = {"タイトル", "kicker", "リード文", "ボディ"}
HIDDEN = {"役割", "図版指示", "図版", "スクショ", "スクショ（実物）", "補足", "流用元", "実物", "型", "メモ", "制作メモ"}
KNOWN = SHOWN | HIDDEN | {"サブタイトル", "作成日", "ご提出先", "日付", "宛先"}
# 太字でなくても欄として読む名前。載せる欄（値だけをスライドに載せる）と載せない欄
PLAIN_SHOWN = {"副題", "サブタイトル", "日付", "作成日", "章番号", "章名", "章名の下"}
PLAIN_HIDDEN = {"流用元", "役割", "型", "補足", "メモ", "制作メモ", "スクショ", "スクショ（実物）"}


@dataclass
class Node:
    text: str
    line: int
    children: list["Node"] = field(default_factory=list)

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


@dataclass
class Page:
    sid: str
    heading: str
    line: int
    fields: dict = field(default_factory=dict)
    lead: list = field(default_factory=list)
    body: list = field(default_factory=list)          # Node の並び
    tables: list = field(default_factory=list)        # 表ごとの行の並び（1 行目は見出し）
    figures: list = field(default_factory=list)
    extras: dict = field(default_factory=dict)        # 載せない欄の子の箇条書き

    @property
    def title(self):
        t = self.fields.get("タイトル") or self.heading
        return re.sub(r"^（再掲）\s*", "", t).strip()

    @property
    def role(self):
        return self.fields.get("役割", "")

    @property
    def pattern(self):
        return self.fields.get("図版指示") or self.fields.get("図版") or ""

    @property
    def is_reuse(self):
        return "再掲" in self.role or self.heading.startswith("（再掲）")

    def items(self, depth=None):
        """ボディの箇条書きを (階層, 文字) の並びで返す"""
        out = []

        def rec(nodes, d):
            for n in nodes:
                out.append((d, n.text))
                if depth is None or d + 1 < depth:
                    rec(n.children, d + 1)

        rec(self.body, 0)
        return out

    def labels(self):
        """1 回あれば足りる文言（子を持つ見出しと、表の左端の列）。マトリクスの列見出しや結合したセルのように、
        構成 md では繰り返し書いてもスライドでは 1 回だけ出る"""
        out = set()
        for n in self.body:
            for x in n.walk():
                if x.children:
                    m = re.match(r"^\*\*(.+?)\*\*[：:]?(.*)$", x.text)
                    out.add(m.group(1) if m else x.text)
        for tb in self.tables:
            out |= {r[0] for r in tb[1:] if r}
        return out

    def shown(self):
        """スライドに載る文言の並び（記法つき）"""
        out = [self.title]
        k = self.fields.get("kicker", "")
        if k and k != "なし":
            out.append(k)
        out += [self.fields[n] for n in sorted(PLAIN_SHOWN) if self.fields.get(n) and n != "タイトル"]
        out += self.lead
        for n in self.body:
            for x in n.walk():
                note_ = re.match(r"^(?:図の下の注|表の下の注|注)[：:](.*)$", x.text)
                m = re.match(r"^\*\*(.+?)\*\*[：:](.*)$", x.text)
                if note_:
                    out.append(note_.group(1).strip())
                elif m:
                    out.append(m.group(1))
                    if m.group(2).strip():
                        out.append(m.group(2).strip())
                else:
                    out.append(x.text)
        for t in self.tables:
            for r in t:
                out += [c for c in r if c]
        return [s for s in out if s and s.strip()]


def plain(s: str) -> str:
    s = re.sub(r"\{[強悪良灰太]:(.+?)\}", r"\1", s)
    s = re.sub(r"\{[bgrBGR]\|(.+?)\}", r"\1", s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1", s)
    s = re.sub(r"`([^`]*)`", r"\1", s)
    return s.replace("**", "")


def norm(s: str) -> str:
    """照合用: 記法・空白・行頭の記号を外す（全角と半角・数字・単位はそのまま比べる）"""
    s = re.sub(r"^[・\-－•]\s*", "", plain(s).strip())
    return re.sub(r"\s+", "", s)


def _cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def read(path, warnings=None):
    """構成 md を読み、Page の並びを返す。warnings に list を渡すと、読めなかった行を (行番号, 内容, 理由) で足す"""
    warn = warnings if warnings is not None else []
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    pages: list[Page] = []
    cur: Page | None = None
    mode = None            # None・"lead"・"body"・("hidden", 名前)・"lead_para"
    stack: list[tuple[int, Node]] = []
    table = None
    in_code = False

    def close_table():
        nonlocal table
        if cur is not None and table:
            cur.tables.append(table)
        table = None

    def add_item(ind, text, ln):
        node = Node(text.strip(), ln)
        while stack and stack[-1][0] >= ind:
            stack.pop()
        if stack:
            stack[-1][1].children.append(node)
        else:
            cur.body.append(node)
        stack.append((ind, node))
        for m in FIGURE.finditer(text):
            cur.figures.append(m.group(1) or m.group(2))

    for i, raw in enumerate(lines, 1):
        line = raw.rstrip()
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        h = HEADING.match(line)
        if h:
            close_table()
            m = PAGE.match(line)
            if m:
                cur = Page(m.group("id"), m.group("title").strip(), i)
                pages.append(cur)
            else:
                cur = None
            mode, stack = None, []
            continue
        if cur is None:
            continue
        if line.lstrip().startswith("|"):
            cells = _cells(line)
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                continue
            if isinstance(mode, tuple):  # 載せない欄（補足など）の中の表は載せる文言に入れない
                cur.extras.setdefault(mode[1], []).append(" | ".join(cells))
                continue
            table = (table or []) + [cells]
            continue
        close_table()
        if not line.strip():
            if mode == "lead_para" and cur.lead:
                mode = "lead_para_gap"
            continue
        if line.strip().startswith(">") or line.strip().startswith("<!--"):
            continue
        f = FIELD.match(line) or FIELD_BARE.match(line)
        if f and len(f.group("ind")) == 0 and _field_name(f.group("name")) not in KNOWN and ("タイトル" in cur.fields or "役割" in cur.fields):
            # 欄で書く構成 md（タイトル・役割の欄がある）で、知らない欄名は書き誤りとして止める
            warn.append((i, line.strip()[:60], f"知らない欄「{_field_name(f.group('name'))}」"))
            continue
        if f and len(f.group("ind")) == 0 and _field_name(f.group("name")) in KNOWN:
            name = _field_name(f.group("name"))
            val = (f.groupdict().get("val") or "").strip()
            stack = []
            if name == "リード文":
                mode = "lead"
                if val:
                    cur.lead.append(val)
            elif name == "ボディ":
                mode = "body"
                if val:
                    add_item(-1, val, i)
                    stack = []
            elif name in SHOWN:
                cur.fields[name] = val
                mode = None
            else:
                cur.fields[name] = val
                mode = ("hidden", name)
                for m in FIGURE.finditer(val):
                    cur.figures.append(m.group(1) or m.group(2))
            continue
        fp = FIELD_PLAIN.match(line)
        if fp and mode not in ("body",) and _field_name(fp.group("name")) in PLAIN_SHOWN | PLAIN_HIDDEN:
            name = _field_name(fp.group("name"))
            cur.fields[name] = fp.group("val").strip()
            mode, stack = (("hidden", name) if name in PLAIN_HIDDEN else None), []
            for m in FIGURE.finditer(fp.group("val")):
                cur.figures.append(m.group(1) or m.group(2))
            continue
        b = BOLD_PARA.match(line.strip())
        if b and not line.startswith(" "):
            name = _field_name(b.group("name"))
            if name == "リード文":
                mode = "lead_para"
                if b.group("val"):
                    cur.lead.append(b.group("val").strip())
                continue
            if name in ("図版", "図版指示"):
                cur.fields["図版指示"] = (b.group("val") or "").strip()
                mode = None
                continue
            if name == "表":
                mode = None
                continue
            if name in KNOWN:
                cur.fields[name] = (b.group("val") or "").strip()
                mode = ("hidden", name) if name in HIDDEN else None
                continue
            # 知らない太字の段落は本文の小見出し。続く箇条書きをその子にする
            stack = []
            add_item(-2, line.strip(), i)
            mode = "body_free"
            continue
        it = ITEM.match(line)
        if it:
            ind = len(it.group("ind"))
            if mode == "lead" and ind >= 2:
                cur.lead.append(it.group("text").strip())
                continue
            if isinstance(mode, tuple) and ind >= 2:
                cur.extras.setdefault(mode[1], []).append(it.group("text").strip())
                for m in FIGURE.finditer(it.group("text")):
                    cur.figures.append(m.group(1) or m.group(2))
                continue
            if mode == "body":
                add_item(ind - 2 if ind >= 2 else ind, it.group("text"), i)
                continue
            # 欄の外の箇条書きはボディ（`**リード文**` の段落の書き方）
            mode = "body_free"
            add_item(ind, it.group("text"), i)
            continue
        if mode in ("lead_para", "lead_para_gap"):
            cur.lead.append(line.strip())
            mode = "lead_para"
            continue
        if mode == "lead" and line.startswith("  "):
            cur.lead.append(line.strip())
            continue
        warn.append((i, line.strip()[:60], "どの欄にも入らない行"))
    close_table()
    seen = {}
    for p in pages:
        if p.sid in seen:
            warn.append((p.line, p.sid, f"ID が {seen[p.sid]} 行目と重複している"))
        seen[p.sid] = p.line
        if not p.title:
            warn.append((p.line, p.sid, "題が無い"))
    return pages


# 分量の上限（type-map.md の「分量の上限」、deck-outline の原則 51）
MAX_ITEMS = 3              # セル・カード 1 つの項目数
MAX_CARDS = 4              # 見出し帯カードの枚数
MAX_COLS, MAX_ROWS = 4, 3  # マトリクスの列と行
MAX_STEPS = 5              # ステップの工程
MAX_FIG_POINTS = 5         # 図＋説明の右の枠の項目
FIG_CHARS = 22             # 図＋説明の右の枠の 1 行
MAX_TABLE_COLS, MAX_TABLE_ROWS = 5, 8   # 表（左端の列を含む列・見出しを除く行）
MAX_LIST_COLS = 3          # 項目に属性を並べる一覧の表（左端の列を除く）
MAX_BULLETS = 8            # 全幅の箇条書きの項目数
MAX_LEAD = 3               # リード文の行数
MAX_PIC_PARTS = 6          # 図解の要素の数（中心・土台を含む。原則 106）
PIC_CHARS = 18             # 図解の中の 1 項目の 1 行
MAX_PIC_LEAD = 2           # 図解のページのリード文の行数（言いたいこと 1 文＋理由。議論のページは相談の文で 1 行増やせる）
LEAD_CHARS = 61            # リード文の 1 行（幅 1728px・28px）
BULLET_CHARS = 45          # 全幅の箇条書きの 1 項目（読みやすさで決めた値。原則 39）
# 列の数 → 1 行の全角の字数。本文の範囲 1728px・body 27px／table 24px・列の間と枠の内側の余白から出した値
LINE_CHARS = {1: 45, 2: 28, 3: 18, 4: 13}
STEP_CHARS = {3: 18, 4: 12, 5: 9}        # ステップ 1 つの 1 行（2 行まで）
# 上限を点検しない型（図版指示の先頭の型の名前で見分ける）
DENSITY_SKIP = ("表紙", "目次", "章扉", "ガント", "WBS", "進行表", "振り返り", "まとめ", "早見表", "スケジュール",
                "ロードマップ", "お問い合わせ", "自己紹介", "推進体制", "KPI", "循環", "3 層", "2 軸", "判断の分岐", "業務の流れ")
# セルに書くものの種類を表す見出し（見出しの全体で照合する）。マトリクスの行・列やカードの小見出しに 2 つ以上あれば、種類で分けている
KIND_HEADS = {"課題", "対応する課題", "目指す状態", "目指す姿", "今の状態", "現状", "現状と課題", "しないこと",
              "こちらからはしないこと", "進め方", "進めたいこと", "準備の例", "例", "伺いたいこと", "目的", "背景",
              "効果", "期待する効果", "理由"}


def _width(t):
    """全角を 1、半角を 0.58 で数えた幅（parts.text_width と同じ数え方）"""
    t = norm(t)
    return sum(1 if unicodedata.east_asian_width(c) in ("W", "F", "A") else 0.58 for c in t)


def _head(t):
    return re.sub(r"[（(]案[）)]$", "", norm(t))


def _is_note(t):
    return bool(re.match(r"^(?:図の下の注|表の下の注|注|出典)[：:]", plain(t).strip()) or FIGURE.search(t))


def _leaves(node):
    """node の下の項目（小見出しを除き、入れ子の項目も数える）"""
    out = []
    for c in node.children:
        if _is_note(c.text):
            continue
        if not c.children:
            out.append(c)
        else:
            out += _leaves(c)
    return out


def _kind(pattern, blocks, has_subs):
    """図版指示の型の名前から、点検する型を決める。読めなければボディの入れ子の形で決める"""
    pattern = re.split(r"図の案", pattern or "")[0]  # 後ろに並べる図の案の形は、このページの型ではない
    head = re.match(r"^\s*(?:\d+\s*)?([^（(。、,：:]*)", pattern or "").group(1)
    if any(k in head for k in DENSITY_SKIP):
        return "skip"
    if head.startswith("図解"):
        return "picture"
    for key, kind in (("マトリクス", "matrix"), ("ステップ", "steps"), ("図＋説明", "figure"),
                      ("見出し帯カード", "cards"), ("2 分割", "cards"), ("2分割", "cards"), ("提供価値", "cards"),
                      ("箇条書き", "bullets")):
        if key in (pattern or ""):
            return kind
    if head.startswith("表") or "比較表" in head:
        return "table"
    if has_subs:
        return "matrix"
    return "cards" if blocks else "bullets"


def _axis_count(pattern, label):
    """図版指示の「列＝A・B・C」から数を読む。読めなければ None"""
    m = re.search(label + r"[＝=]([^、。）)]+)", pattern or "")
    if not m or "→" in m.group(1) or "〜" in m.group(1):
        return None
    return len([x for x in re.split(r"[・／/]", m.group(1)) if x.strip()])


def density(page):
    """分量の上限を超えた箇所を (行番号, 内容) の並びで返す"""
    out = []
    if page.is_reuse:
        return out
    blocks = [n for n in page.body if n.children and not _is_note(n.text)]
    loose = [n for n in page.body if not n.children and not _is_note(n.text)]
    subs = [[c for c in b.children if c.children and not _is_note(c.text)] for b in blocks]
    kind = _kind(page.pattern, blocks, any(subs))
    if kind == "skip":
        return out
    n_lead, max_lead = len(page.lead), MAX_LEAD
    if kind == "picture":  # 折り返しも数える
        n_lead = sum(max(1, math.ceil(_width(t) / LEAD_CHARS)) for t in page.lead)
        max_lead = MAX_PIC_LEAD + ("議論" in page.role)
    if n_lead > max_lead:
        out.append((page.line, f"リード文が {n_lead} 行（{max_lead} 行まで）"))

    def items(name, its, chars, max_items=MAX_ITEMS, lines=1):
        if len(its) > max_items:
            out.append((its[0].line, f"「{name}」が {len(its)} 項目（{max_items} 項目まで）"))
        for it in its:
            w = _width(it.text)
            if w > chars * lines:
                out.append((it.line, f"1 項目が全角 {w:.1f} 字（この枠の幅で {lines} 行は {chars * lines} 字）: {plain(it.text)[:30]}"))

    def kinds(names, where):
        found = list(dict.fromkeys(x for x in names if _head(x) in KIND_HEADS))
        if len(found) >= 2 and not re.search(r"見比べ|比較", page.pattern):
            out.append((page.line, f"{where}に異なる種類の情報が並んでいる（{'／'.join(found)}）。方針・テーマ・分担のページなら、"
                                   "セルに書くものを 1 種類にする（観点を見比べるページは除く）"))

    for tb in page.tables:
        if not tb:
            continue
        nc, nr = len(tb[0]), len(tb) - 1
        cmax = MAX_COLS + 1 if kind == "matrix" else MAX_TABLE_COLS
        if nc > cmax or nr > MAX_TABLE_ROWS:
            out.append((page.line, f"表が {nc} 列 × {nr} 行（{cmax} 列・{MAX_TABLE_ROWS} 行まで）"))
        elif kind != "matrix" and nc - 1 > MAX_LIST_COLS and not re.search(r"比較|突合", page.pattern):
            out.append((page.line, f"表が左端の列のほかに {nc - 1} 列。項目に属性を並べる一覧なら {MAX_LIST_COLS} 列まで"
                                   "（比較・突合の表は図版指示にそう書く）"))
        kinds([norm(c) for c in tb[0][1:]], "表の列見出し")

    if kind == "matrix" and blocks:
        names = list(dict.fromkeys(norm(c.text) for ss in subs for c in ss))
        bnames = [norm(b.text) for b in blocks]
        na, nb = len(blocks), len(names)
        ncol = _axis_count(page.pattern, "列")
        if nb and ncol == na:
            cols, rows = na, nb
        elif nb and ncol == nb:
            cols, rows = nb, na
        elif nb:  # 向きが読めないときは厳しい側（多いほうを列）にする
            cols, rows = max(na, nb), min(na, nb)
        else:
            cols, rows = na, 1
        if cols > MAX_COLS or rows > MAX_ROWS:
            out.append((page.line, f"マトリクスが {cols} 列 × {rows} 行（列 {MAX_COLS}・行 {MAX_ROWS} まで）"))
        kinds(names, "行・列の見出し")
        kinds(bnames, "行・列の見出し")
        chars = LINE_CHARS.get(cols, 13)
        for blk, ss in zip(blocks, subs):
            direct = [c for c in blk.children if not c.children and not _is_note(c.text)]
            if direct:
                items(norm(blk.text), direct, chars)
            for c in ss:
                items(f"{norm(blk.text)}／{norm(c.text)}", _leaves(c), chars)
    elif kind == "steps" and blocks:
        if len(blocks) > MAX_STEPS:
            out.append((page.line, f"ステップが {len(blocks)} 工程（{MAX_STEPS} 工程まで）"))
        for blk in blocks:
            items(norm(blk.text), _leaves(blk), STEP_CHARS.get(len(blocks), 9), lines=2)
    elif kind == "cards" and blocks:
        if len(blocks) > MAX_CARDS:
            out.append((page.line, f"カードが {len(blocks)} 枚（{MAX_CARDS} 枚まで）"))
        for blk, ss in zip(blocks, subs):
            if ss:
                out.append((blk.line, f"カード「{norm(blk.text)}」の中に小見出しがある（{'／'.join(norm(c.text) for c in ss)}）。"
                                      "カードの中は箇条書きだけにする"))
            items(norm(blk.text), _leaves(blk), LINE_CHARS.get(len(blocks), 13))
    elif kind == "picture":
        if len(blocks) + len(loose) > MAX_PIC_PARTS:
            out.append((page.line, f"図解の要素が {len(blocks) + len(loose)} 個（{MAX_PIC_PARTS} 個まで）"))
        for it in blocks + loose:  # ラベル（「**主体**：工程名」は分けて見る）と、その下の説明
            for part in re.split(r"(?<=\*\*)[：:]", it.text):
                items(norm(it.text), [Node(part, it.line)], PIC_CHARS)
            if it.children:
                items(norm(it.text), _leaves(it), PIC_CHARS)
    elif kind == "figure":
        pts = [x for b in blocks for x in _leaves(b)] + loose
        if pts:
            items("右の枠", pts, FIG_CHARS, max_items=MAX_FIG_POINTS)
    elif loose and not page.tables:
        if len(loose) > MAX_BULLETS:
            out.append((page.line, f"箇条書きが {len(loose)} 項目（{MAX_BULLETS} 項目まで）"))
        for it in loose:
            w = _width(it.text)
            if w > BULLET_CHARS:
                out.append((it.line, f"1 項目が全角 {w:.1f} 字（全幅で 1 行は {BULLET_CHARS} 字）: {plain(it.text)[:30]}"))
    return out


def _field_name(n):
    n = n.strip()
    n = re.sub(r"[（(].*[）)]$", "", n).strip()
    return n


def by_id(pages, sid):
    for p in pages:
        if p.sid == sid:
            return p
    raise KeyError(sid)


def main(argv):
    if len(argv) < 2 or argv[0] not in ("--check", "--dump"):
        sys.exit(__doc__)
    warns = []
    pages = read(argv[1], warns)
    if argv[0] == "--dump":
        for p in pages:
            print(f"== {p.sid} {p.title}  （役割: {p.role or '-'}、型: {p.pattern or '-'}）")
            for t in p.lead:
                print(f"  リード: {t}")
            for d, t in p.items():
                print(f"  {'  ' * d}- {t}")
            for t in p.tables:
                print(f"  表: {len(t)} 行 × {len(t[0])} 列（見出し: {' / '.join(t[0])}）")
            for f in p.figures:
                print(f"  図: {f}")
    for ln, s, why in warns:
        print(f"WARN {argv[1]}:{ln}: {why}: {s}")
    dens = [(p, ln, msg) for p in pages for ln, msg in density(p)]
    for p, ln, msg in dens:
        print(f"分量 {argv[1]}:{ln}: {p.sid}: {msg}")
    print(f"{len(pages)} ページ、警告 {len(warns)} 件、分量 {len(dens)} 件（分量は失敗にしない。補足へ移すか、理由を伝える）")
    return 1 if (warns and argv[0] == "--check") else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
