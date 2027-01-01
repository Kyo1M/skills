#!/usr/bin/env bash
# deck-pptx の確認。別の Mac で導入したときもこれ 1 本で確かめる。出力は一時フォルダに書き、終わったら消す。
#   selftest.sh [--keep]   # --keep で一時フォルダを残す（画像を見たいとき）
# 要るもの: uv・LibreOffice（soffice）・poppler（pdftoppm）・Google Chrome（インフォグラフィックの確認）
set -euo pipefail
SK="$(cd "$(dirname "$0")/.." && pwd)"
IG="${DECK_INFOGRAPHIC:-$SK/../deck-infographic}"
[ -d "$IG" ] || IG="$HOME/.claude/skills/deck-infographic"
export DECK_PPTX="$SK"
tmp="$(mktemp -d)"
[ "${1:-}" = "--keep" ] && echo "一時フォルダ: $tmp" || trap 'rm -rf "$tmp"' EXIT
run() { uv run -q "$@"; }
ok() { echo "OK  $*"; }
ng() { echo "NG  $*" >&2; exit 1; }

for cmd in uv pdftoppm; do command -v $cmd >/dev/null || ng "$cmd が無い"; done
command -v soffice >/dev/null || [ -x /Applications/LibreOffice.app/Contents/MacOS/soffice ] || ng "LibreOffice が無い"

cd "$SK/references"
run ../scripts/outline.py --check example-outline.md >/dev/null || ng "構成 md の読み取り"
ok "構成 md を読めた"
printf '#### S1 全体像\n- **リード文**:\n  - 1行目\n  - 2行目\n  - 3行目\n- **ボディ**:\n  - **土台**\n    - 図の中に置くには長すぎる説明の文をここに書いておく\n- **図版指示**: 図解（層：下＝土台、上＝作業）\n' >"$tmp/pic.md"
run ../scripts/outline.py --check "$tmp/pic.md" >"$tmp/pic.txt" || ng "図解のページの分量の点検"
grep -q "リード文が 3 行（2 行まで）" "$tmp/pic.txt" && grep -q "1 行は 18 字" "$tmp/pic.txt" || { cat "$tmp/pic.txt"; ng "図解のページの分量の上限が出ない"; }
# 図の案を並べるページ（定例など）は、表・カードの型の上限で点検する（図の案の形の名前に引かれない）
printf '#### S1 ロードマップ\n- **リード文**: 1行目\n- **ボディ**:\n  - **今期**\n    - 列が二つのカードなら二十八字まで書ける説明の文\n  - **来期**\n    - 説明\n- **図版指示**: カードの列。図の案：循環とマトリクスの図解\n' >"$tmp/alt.md"
run ../scripts/outline.py --check "$tmp/alt.md" | grep -q "分量 0 件" || ng "図の案を並べるページの分量の点検"
ok "図解のページと、図の案を並べるページの分量の上限を点検できた"
printf '#### S1 回答の質をそろえる難しさ\n- **kicker**: 経験を力につなげる\n- **リード文**: 負担が増えていると考えています。\n- **ボディ**:\n  - 手順が部署に説明されている\n' >"$tmp/ai.md"
run ../scripts/check_ai_like.py "$tmp/ai.md" >"$tmp/ai.txt" || ng "AI っぽい文の候補（構成 md）"
for w in '  S1  回答の質をそろえる難しさ' '[つなげ]' '[と考えています]' '[されてい]'; do grep -qF -- "$w" "$tmp/ai.txt" || ng "AI っぽい文の候補が出ない: $w"; done
ok "AI っぽい文の候補を拾えた"

# 1. テンプレートから組む（ロゴあり・ロゴなし）
for b in unbranded continova; do
  run example-build.py example-outline.md "$tmp/$b.pptx" "$b" >/dev/null || ng "$b の組み立て"
  run ../scripts/check_text.py example-outline.md "$tmp/$b.pptx" >/dev/null || { run ../scripts/check_text.py example-outline.md "$tmp/$b.pptx"; ng "$b の文言の照合"; }
  run ../scripts/check_package.py "$tmp/$b.pptx" >/dev/null || ng "$b のパッケージ"
  n="$(../scripts/pptx_to_png.sh "$tmp/$b.pptx" "$tmp/$b-png" 40)"
  want="$(run ../scripts/slide_text.py "$tmp/$b.pptx" --json | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')"
  [ "$n" = "$want" ] || ng "$b の画像の枚数（$n、ページは $want）"
  run ../scripts/check_ai_like.py "$tmp/$b.pptx" >/dev/null || ng "$b の AI っぽい文の候補"
  ok "$b: 組み立て・文言の照合・パッケージ・画像 $n 枚"
done

# 2. ロゴなし版にロゴの画像とノートが無い
logo="$(python3 - "$SK/assets/templates/continova-business-template.pptx" <<'PY'
import hashlib, sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
print(",".join(sorted({hashlib.md5(z.read(n)).hexdigest() for n in z.namelist() if "/media/" in n})))
PY
)"
[ -n "$logo" ] || ng "ロゴあり版にロゴの画像が見つからない"
for f in "$SK/assets/templates/unbranded-business-template.pptx" "$SK/assets/templates/unbranded-business-template.potx" "$tmp/unbranded.pptx"; do
  run ../scripts/check_package.py "$f" --no-notes --no-media "$logo" >/dev/null || ng "ロゴなし: $(basename "$f")"
done
run ../scripts/check_package.py "$SK/assets/templates/continova-business-template.pptx" --no-notes >/dev/null || ng "ロゴあり版のノート"
python3 - "$SK/assets/templates" <<'PY' || ng "テンプレートに社名・他社の製品名が残っている"
import glob, re, sys, zipfile
for f in glob.glob(sys.argv[1] + "/*.p?tx"):
    z = zipfile.ZipFile(f)
    for n in z.namelist():
        if n.endswith(".xml") and not re.match(r"ppt/slides/", n):  # サンプルのページの本文以外のすべて
            b = z.read(n)
            for w in (b"ChatGPT", b"Walnut") + ((b"continova",) if "unbranded" in f else ()):
                if w in b:
                    sys.exit(f"{f}: {n} に {w.decode()}")
PY
ok "ロゴなし版にロゴの画像が無い・テンプレートにノートと社名・製品名が無い"

# 3. 版を上げる（前回の資料を土台に、並べ替え・複製・写し・文言と表と図の差し替え）
run example-revise.py "$tmp/unbranded.pptx" "$tmp/continova.pptx" "$tmp/revised.pptx" "$tmp/changes.json" >/dev/null || ng "版上げの組み立て"
run ../scripts/check_text.py --against "$tmp/unbranded.pptx" --changes "$tmp/changes.json" "$tmp/revised.pptx" >/dev/null \
  || { run ../scripts/check_text.py --against "$tmp/unbranded.pptx" --changes "$tmp/changes.json" "$tmp/revised.pptx"; ng "版上げの照合"; }
run ../scripts/check_package.py "$tmp/revised.pptx" >/dev/null || ng "版上げのパッケージ"
ok "版上げ: 差し替えた所だけが変わった"

# 3c. 返ってきた版のコメントと直接の書き直しを拾う（渡した版と同じなら「なし」、文言を1か所変えると拾う）
run ../scripts/review_edits.py "$tmp/revised.pptx" --base "$tmp/revised.pptx" | grep -q "^- なし" || ng "直接の書き直しの確認（同じ版）"
uv run -q --with python-pptx python - "$tmp/revised.pptx" "$tmp/edited.pptx" <<'PY' || ng "直接の書き直しの用意"
import sys
from pptx import Presentation
prs = Presentation(sys.argv[1])
sh = next(sh for s in prs.slides for sh in s.shapes if sh.has_text_frame and sh.text_frame.text.strip() and sh.name != "SlideNumber")
sh.text_frame.paragraphs[0].runs[0].text = "依頼者が直した文言"
prs.save(sys.argv[2])
PY
run ../scripts/review_edits.py "$tmp/edited.pptx" --base "$tmp/revised.pptx" | grep -q "文言が変わった" || ng "直接の書き直しの確認（1か所）"
# ページを1枚外して返されても、残りのページを対応付けて比べる（外したページを出し、変えていないページは差にしない）
uv run -q --with python-pptx python - "$tmp/revised.pptx" "$tmp/dropped.pptx" <<'PY' || ng "ページを外した版の用意"
import sys
from pptx import Presentation
prs = Presentation(sys.argv[1])
ids = prs.slides._sldIdLst
ids.remove(list(ids)[1])
prs.save(sys.argv[2])
PY
run ../scripts/review_edits.py "$tmp/dropped.pptx" --base "$tmp/revised.pptx" > "$tmp/dropped.txt"
grep -q "渡した版 p2「.*」 外されたページ" "$tmp/dropped.txt" && ! grep -q "文言が変わった" "$tmp/dropped.txt" \
  || { cat "$tmp/dropped.txt"; ng "直接の書き直しの確認（ページを外した版）"; }
ok "返ってきた版のコメントと直接の書き直しの一覧"

# 3a. 文節の途中の折り返しの確認が動く（見つかった件数は問わない。止まらないこと）
rc=0; run ../scripts/check_breaks.py "$tmp/unbranded.pptx" > "$tmp/breaks.txt" 2>&1 || rc=$?
[ "$rc" -le 1 ] && tail -1 "$tmp/breaks.txt" | grep -qE '^(OK|[0-9]+ 件)$' || { cat "$tmp/breaks.txt"; ng "折り返しの確認"; }
ok "折り返しの確認: $(tail -1 "$tmp/breaks.txt")"

# 3b. テンプレートの系統でない資料（1440×810pt、名前付きの枠）を土台にする
run ../scripts/selftest_named.py "$tmp/continova.pptx" "$tmp/named" >/dev/null || ng "名前付きの枠の資料からの組み立て"
run ../scripts/check_package.py "$tmp/named/named-out.pptx" >/dev/null || ng "名前付きの枠の資料のパッケージ"
n="$(../scripts/pptx_to_png.sh "$tmp/named/named-out.pptx" "$tmp/named/png" 40)"
[ "$n" = 4 ] || ng "名前付きの枠の資料の画像の枚数（$n）"
ok "前回の資料（1440×810pt・名前付きの枠）から組めた"

# 4. インフォグラフィック案（図 1 枚を書き出し、文字を pptx の文字にして足す）
if [ -d "$IG" ]; then
  mkdir -p "$tmp/ig/source" "$tmp/ig/inputs"
  cp "$IG/scripts/figlib.py" "$tmp/ig/source/"
  sed -E 's/^PAGE *=.*/PAGE = 8/; s/^TOP *=.*/TOP = 380/' "$IG/references/example-cycle.py" > "$tmp/ig/source/fig01_cycle.py"
  "$IG/scripts/render.sh" "$tmp/ig/source/fig01_cycle.py" "$tmp/ig/inputs/01-cycle.png" >/dev/null || ng "図の書き出し（Chrome）"
  run "$IG/scripts/build_deck.py" "$tmp/unbranded.pptx" "$tmp/ig/out.pptx" --figures "$tmp/ig/inputs" --meta "$tmp/ig/source" \
    --body-top 380 --lead-y 255 270 --title-y 100 110 --footer-name "" >/dev/null || ng "図の案の組み立て"
  run ../scripts/check_package.py "$tmp/ig/out.pptx" >/dev/null || ng "図の案のパッケージ"
  # 定例など: 元のページを残し、直後に図の案が並ぶ
  uv run -q --with python-pptx python - "$tmp/unbranded.pptx" "$tmp/ig/out.pptx" <<'PY' || ng "元のページと図の案の並び"
import sys
from pptx import Presentation
a, b = ([[sh.name for sh in s.shapes] for s in Presentation(p).slides] for p in sys.argv[1:])
assert len(b) == len(a) + 1 and b[:8] == a[:8] and b[9:] == a[8:], "元のページが変わった"
assert any(n.startswith("図の案") for n in b[8]), "元のページの直後に図の案が無い"
PY
  texts="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["figures"][0]["editableTexts"])' "$tmp/ig/source/build-report.json")"
  [ "$texts" -gt 0 ] || ng "図の文字が pptx の文字になっていない"
  multi="$(python3 -c 'import json,sys; print(sum(1 for t in json.load(open(sys.argv[1]))["texts"] if len(t.get("lines") or []) > 1))' "$tmp/ig/source/fig01_cycle.json")"
  [ "$multi" -gt 0 ] || ng "lines() で描いた複数行が 1 つのテキストボックスになっていない"
  # 提案資料の図解のページ: S8 の文言で描いた図に差し替え、元のページを外して、構成 md と照合する（deck-infographic の手順）
  mkdir -p "$tmp/pic/source" "$tmp/pic/inputs"
  cp "$IG/scripts/figlib.py" "$tmp/pic/source/"
  cat >"$tmp/pic/source/fig01_cycle.py" <<'PY'
from figlib import *
C, R, out = (960, 690), 170, []
for deg, label, dy in ((270, "計画する", -58), (0, "実行する", 76), (90, "確認する", 76), (180, "改善する", 76)):
    x, y = pt(C, R, deg)
    out += [soft(x, y, 46, "folder"), text(x, y + dy, label, 26, INK, 600, "middle"), f'<path d="{arc(C, R, deg + 25, deg + 62)}" {SOLID}/>']
write(out + [text(*C, "使われ方と回答の質", 24, BLUE, 600, "middle")], page=8, top=380)
PY
  "$IG/scripts/render.sh" "$tmp/pic/source/fig01_cycle.py" "$tmp/pic/inputs/01-cycle.png" >/dev/null || ng "図解の図の書き出し"
  run "$IG/scripts/build_deck.py" "$tmp/unbranded.pptx" "$tmp/pic/body.pptx" --figures "$tmp/pic/inputs" --meta "$tmp/pic/source" \
    --body-top 380 --lead-y 255 270 --title-y 100 110 --footer-name "" --name 図解 >/dev/null || ng "図解のページの組み立て"
  uv run -q --with python-pptx --with lxml --with Pillow --with budoux python - "$SK/scripts" "$tmp/pic" <<'PY' || ng "図を本文にしたページの組み立て"
import json, sys
sys.path.insert(0, sys.argv[1])
import template as T
d, FIG_PAGES = sys.argv[2], [8]
done = sorted(f["sourcePage"] for f in json.load(open(d + "/source/build-report.json"))["figures"])
assert done == FIG_PAGES, done
prs = T.open_deck(d + "/body.pptx")
slides = list(prs.slides)
for i, n in enumerate(FIG_PAGES):
    T.delete_slide(prs, slides[n - 1 + i])
T.finalize(prs, d + "/final.pptx", title="selftest")
assert any(sh.name.startswith("図解") for sh in list(T.open_deck(d + "/final.pptx").slides)[7].shapes), "図のグループ"
PY
  run ../scripts/check_text.py example-outline.md "$tmp/pic/final.pptx" >/dev/null || { run ../scripts/check_text.py example-outline.md "$tmp/pic/final.pptx"; ng "図を本文にしたページの文言の照合"; }
  run ../scripts/check_package.py "$tmp/pic/final.pptx" >/dev/null || ng "図を本文にしたページのパッケージ"
  printf 'from figlib import *\nwrite([text(600, 300, "外", 24)], page=1, top=380)\n' > "$tmp/ig/source/fig09_out.py"
  ! (cd "$tmp/ig/source" && python3 fig09_out.py x.html) >/dev/null 2>&1 || ng "本文の範囲の外の文字で止まらない"
  ok "インフォグラフィック案: 図の文字を $texts 個のテキストボックスにした（複数行のまとまり $multi 個）。範囲の外の文字で止まる。元のページを外して図を本文にし、構成 md と照合できる"
else
  echo "--  deck-infographic が見つからないので、インフォグラフィック案の確認は飛ばした"
fi
echo "selftest: すべて通った"
