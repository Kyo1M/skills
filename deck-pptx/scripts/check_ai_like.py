# /// script
# requires-python = ">=3.10"
# dependencies = ["python-pptx>=1.0"]
# ///
"""AI っぽく見える文の候補を、構成 md か pptx から出す（書き方原則 7⑩〜⑭）。

    uv run check_ai_like.py <構成 md か pptx> [--min 5]

出すもの:
- 抽象的な名詞や比喩で終わる題（「〜する難しさ」「〜が循環する〇〇」）
- 抽象的な動詞（「つなげる」「引き継ぐ」など）がある文
- 断り書き（「〜と見ています」）、資料自体の説明（「下は、〜です」）、口ぐせ（「できるように」）がある文
- 「される」がある文（することを書く欄なら「〜を〜する」に直す。「版を重ねている」のような、ものが主語の文は出ない）
- --min 回以上、3 ページ以上に出る語句（専門用語と名前はそろえてよい。比喩・動詞・言い換えの造語を直す）

構成 md は、スライドに載せる欄（題・リード文・ボディ）だけを見る。
出るのは候補で、直すかは読んで決める。候補が 0 件でも、題とリード文を 1 文ずつ
「誰が、何を、どうするか」に言い直す点検は省かない。終了コードは、読めたら 0。
"""
import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

TITLE = [r"(?:難しさ|大切さ|重要性|確かさ|読み違い|すれ違い)$",
         r".が.{0,10}(?:循環|共鳴|融合|進化|加速|連鎖)する."]
VERB = [r"つなげ", r"つなが[らりるれっ]", r"引き継[がぎぐげい]", r"循環", r"支え[るてた]", r"注[ぎぐいが](?!力)", r"生み出",
        r"紡[ぎぐい]", r"寄り添", r"重みが|重みも", r"確かさ", r"根[付づ]", r"解き放", r"後押し", r"加速させ", r"力に変え", r"価値を高め"]
HEDGE = [r"と(?:、私たちは)?見てい(?:ます|る)", r"と(?:、私たちは)?考えてい(?:ます|る)", r"と捉えてい(?:ます|る)",
         r"^(?:下|右|左|以下)(?:の[^、。]{1,6})?は、", r"このページでは", r"本ページでは", r"私たちは、", r"できるように"]
# 「られる」は可能・尊敬と見分けられないので拾わない
PASSIVE = [r"され(?:てい|る|た|ます|、)"]
# 数える語句：漢字の続き・片仮名の続き・送り仮名でつながる語（振り返り）・「〜の〜」の句（次の一手）。重なりも数える
WORDS = [re.compile(p) for p in (
    r"[一-龥々]{2,}", r"[ァ-ヴー]{3,}",
    r"(?<![一-龥々])[一-龥々]{1,2}[りしちみきけえせれ][一-龥々]{1,2}[りしちみきけえせれ]?(?![一-龥々])",
    r"(?<![一-龥々ァ-ヴー])[一-龥々ァ-ヴー]{1,6}の[一-龥々ァ-ヴー]{1,6}")]
# 動詞は語幹（漢字と、活用しない送り仮名）でまとめて数える（残す・残し・残る → 「残」）
STEM = re.compile(r"(?<![一-龥々り])([一-龥々]{1,2})(?:[さすせそらりるれろかきくけこまみむめもえびぶべば]|し(?![いさくけ]))(?![一-龥々])")


def from_md(path):
    import outline
    out = []
    for p in outline.read(path):
        texts = [p.fields.get("kicker", ""), *p.lead, *(n.text for b in p.body for n in b.walk()),
                 *(c for t in p.tables for r in t for c in r)]
        out.append((p.sid, p.title, [re.sub(r"\*\*|`", "", t) for t in texts]))
    return out


def from_pptx(path):
    from pptx import Presentation
    import slide_text
    from review_edits import title_of
    out = []
    for i, s in enumerate(Presentation(path).slides, 1):
        title = title_of(s)
        texts = []
        for t in slide_text.slide_texts(s):
            texts += [t] if isinstance(t, str) else list(t)
        title = re.sub(r"[\n\v]", "", title)
        texts = [re.sub(r"[\n\v]", "", t) for t in texts]
        out.append((f"p{i}", title, [t for t in texts if t != title]))
    return out


def hits(pages, pats, with_title=True):
    rx = re.compile("|".join(f"(?:{p})" for p in pats))
    for sid, title, texts in pages:
        for t in ([title] if with_title else []) + texts:
            for sent in re.findall(r"[^。]+。?", t):
                m = [x.group(0) for x in rx.finditer(sent)]
                if m:
                    yield sid, m, sent.strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path")
    ap.add_argument("--min", type=int, default=5)
    ap.add_argument("--ignore", default="", help="繰り返しに数えない語句（名前・専門用語）を、読点かカンマで区切って渡す")
    a = ap.parse_args()
    if not Path(a.path).is_file():
        sys.exit(f"ファイルが見つかりません: {a.path}")
    pages = from_pptx(a.path) if a.path.lower().endswith(".pptx") else from_md(a.path)
    if not pages:
        sys.exit("ページを読めませんでした（構成 md は `#### S1 題` の形の見出しを読む）")

    rx = re.compile("|".join(f"(?:{p})" for p in TITLE))
    print("## 抽象的な名詞や比喩で終わる題（7⑪）")
    for sid, title, _ in pages:
        if not title:
            print(f"  {sid}  （題を読めなかった。画像で見る）")
        elif rx.search(title):
            print(f"  {sid}  {title}")
    for name, pats in (("抽象的な動詞（7⑩。誰が何をするかに言い直せるか）", VERB),
                       ("断り書き・資料自体の説明・口ぐせ（7⑩⑬。重なっていないか）", HEDGE),
                       ("「される」（7⑭。することを書く欄なら「〜を〜する」に直せるか。到達の確認・事実はそのままでよい）", PASSIVE)):
        found = list(hits(pages, pats))
        print(f"\n## {name}：{sum(len(m) for _, m, _ in found)} か所")
        for sid, m, sent in found:
            print(f"  {sid}  [{'・'.join(m)}] {sent}")

    ignore = {w for w in re.split(r"[、,]", a.ignore) if w}
    verbs, words = defaultdict(lambda: defaultdict(int)), defaultdict(lambda: defaultdict(int))
    for sid, title, texts in pages:
        for t in [title, *texts]:
            for w in ignore:
                t = t.replace(w, "／")
            for rx in WORDS:
                for w in rx.findall(t):
                    words[w][sid] += 1
            for m in STEM.finditer(t):
                verbs[m[1]][sid] += 1
    for name, count, top in (("動詞の繰り返し（7⑫。漢字でまとめた数）", verbs, 12),
                             ("語句の繰り返し（7⑫。名前と専門用語はそのままでよい。--ignore で外せる）", words, 25)):
        rows = [(sum(c.values()), w, c) for w, c in count.items() if sum(c.values()) >= a.min and len(c) >= 3]
        # 長い語句と同じ回数だけ出る、その一部の語は省く
        rows = [r for r in rows if not any(r[1] != q[1] and r[1] in q[1] and r[0] == q[0] for q in rows)]
        rows.sort(key=lambda r: (-r[0], r[1]))
        print(f"\n## {name}：{a.min} 回以上・3 ページ以上が {len(rows)} 語（多い順に {min(top, len(rows))} 語）")
        for n, w, c in rows[:top]:
            print(f"  {n:3d} 回  {w}  （{'・'.join(c)}）")


if __name__ == "__main__":
    main()
