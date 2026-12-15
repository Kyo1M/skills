# 初めて会う相手への提案資料に置く、生成した画像

使うのは、取り組みがまだ始まっていない相手への提案資料（営業・初回の打ち合わせ。deck-outline の原則 98 の項目と同じ範囲）だけ。定例・報告・分析の資料と、下に挙げた以外のページでは、飾りと挿絵を置かない決まり（原則 42・39）のままにする。ここで「画像」と書くのは生成した写真調の画像で、成果物のスクショ・グラフ・図は含まない。

## 決まり

- **置くページ**：次の 4 か所に絞る。背景の最初のページは、数字を載せていても題の後ろの帯だけ置く。ほかの図と数値のページには置かない

  | ページ | 画像 | 地 |
  |---|---|---|
  | 表紙 | 全面 | 画像 |
  | テーマの 1 文 | 全面 | 画像 |
  | 背景の最初のページ | 上の帯 | 白 |
  | まとめ | 上の帯 | 白 |

- **調子**：写真調。濃紺の地に青い光を基本にし、暖色の光を差し色にする。題材は資料のテーマに合う光景にする
- **入れないもの**：キャラクター、実在の作品・人物・会場・ロゴに似たもの、顔が分かる人物
- **文字**：画像の中に文字を入れず、すべて pptx のテキストにする。画像の上の文字は白にし、暗い幕を重ねて読めるようにする
- **画像を置かないページ**：数字と図を大きくして主役にする

## 画像の用意

1. 構成 md の図版指示にある題材ごとに、指示文を書く。書くのは、光景、色（濃紺・青い光・暖色の差し色）、文字を置く側（左）を暗く無地に近くすること、入れないもの。帯は上下を切り抜くので、見せたいものを中央の高さに寄せる。
2. Codex の組み込みの画像生成で作る（Claude には画像を生成する機能が無いので、Claude で作業しているときは Codex に依頼する）。表紙 → テーマ → 背景 → まとめ の順に、1 枚ずつ作って見てから次に進む。利用上限があり、9 枚ほどで達したことがあるので、候補をまとめて作らない。
3. 原寸で開き、文字・ロゴに見える模様、顔、手や頭の形の崩れが無いかを見る。使う画像は、Codex の保存先（`~/.codex/generated_images/` の下のセッションごとのフォルダ。`CODEX_HOME` を設定していればその下）から資料の素材のフォルダに写す。
4. 素材のフォルダの `README.md` に記録を残す。項目は、ファイル名、使うページ、指示文の全文、生成した日と道具、採否と理由（使わなかった画像も）、下の「社外に出す前の確認」の結果。

**利用上限で止まったとき**：できている画像だけで組み、足りないページは濃紺の面のままにする（下の `back_image` は、ファイルが無いと濃紺の面を敷いて注意を出す）。記録に「未生成」と指示文を残し、どのページが仮の面かを依頼者に伝える。画像ができた後の入れ方は次のとおり。

- 依頼者の手直しが入っていない：同じ名前で画像を置いて組み直す
- 手直しが入っている：返ってきた版を土台にし、仮の面のページ `s` で `P.delete(P.shape(s, "画像の代わりの面"))` の後に `back_image` を呼ぶ（文字には触らない）

## 組み方

テンプレートに画像つきのレイアウトは無いので、レイアウト `01`・`03` に画像と幕を敷く。次を `build.py` に書く。

```python
from lxml import etree
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn

NAVY = "0A1433"   # 幕と、画像が無いときの面の色


def scrim(s, h, left, right):
    """暗い幕。left・right は左端と右端の不透明度（%）"""
    sh = P.rect(s, 0, 0, 1920, h, fill=NAVY, name="幕")
    sh.fill.gradient()
    sh.fill.gradient_angle = 0
    for stop, opacity in zip(sh.fill.gradient_stops, (left, right)):
        stop.color.rgb = RGBColor.from_string(NAVY)
        etree.SubElement(stop._gs.find(qn("a:srgbClr")), qn("a:alpha"), val=str(opacity * 1000))
    return sh


def back_image(s, path, alt, h=1080, left=85, right=15):
    """画像と幕を文字の下に敷く。h=1080 で全面、h=236 で上の帯。画像が無ければ濃紺の面にする"""
    if path.exists():
        iw, ih = P.image_size(path)
        pic = s.shapes.add_picture(str(path), 0, 0, P.E(s, 1920), P.E(s, h))
        pic._element.nvPicPr.cNvPr.set("descr", alt)
        r = (iw / ih) / (1920 / h)   # 比率が合わない分を、両側から同じだけ切り抜く
        if r < 1:
            pic.crop_top = pic.crop_bottom = (1 - r) / 2
        else:
            pic.crop_left = pic.crop_right = (1 - 1 / r) / 2
        layers = [pic, scrim(s, h, left, right)]
    else:
        print("注意: 画像が無いので濃紺の面にした:", path)
        layers = [P.rect(s, 0, 0, 1920, h, fill=NAVY, name="画像の代わりの面")]
    for i, sh in enumerate(layers):   # 図形の並びの先頭に移すと、文字の下に入る
        s.shapes._spTree.insert(2 + i, sh._element)


def white(s, key, paras, **kw):
    """題（0）・リード文（1）などの枠に白い文字を入れる。kw は P.write_paras と同じ"""
    sh = T.frame_shape(s, key)
    P.write_paras(s, sh.text_frame._txBody, paras, color="white", **kw)
    return sh


def white_number(s):
    """全面の画像のページで、ページ番号を白にする"""
    for rpr in T.frame_shape(s, 99)._element.iter(qn("a:rPr")):
        for old in rpr.findall(qn("a:solidFill")):
            rpr.remove(old)
        fill = etree.Element(qn("a:solidFill"))
        etree.SubElement(fill, qn("a:srgbClr"), val="FFFFFF")
        rpr.insert(0, fill)
```

ページごとの使い方（`IMG` は素材のフォルダ）:

```python
# 表紙
p = pages["S1"]
s = T.new_slide(prs, "01")
P.move(white(s, 0, [p.title], size=80, font="+mj-lt", line=1.2), x=96, y=340, w=1200, h=285)
P.move(white(s, 1, p.lead, size=32), x=96, y=730, w=1200, h=100)
white(s, 12, [n.text for n in p.body], size=24)
back_image(s, IMG / "cover.png", "画像の説明")
white_number(s)

# テーマ（題は小さく、リード文に置いたテーマの 1 文を大きく）
p = pages["S2"]
s = T.new_slide(prs, "03")
white(s, 0, [p.title], size=36, font="+mj-lt")
theme = P.plain(p.lead[0]).replace("、", "、\n", 1)   # 改行の位置は文ごとに決める。太字の記法は外す
P.move(white(s, 1, [theme], size=88, font="+mj-lt", line=1.3), x=96, y=320, w=1500, h=360)
if p.body:
    P.text(s, 96, 800, 1400, 100, [n.text for n in p.body], size=28, color="white")
back_image(s, IMG / "theme.png", "画像の説明")
white_number(s)

# 背景の最初のページ・まとめ（題の後ろだけ帯にする。リード文から下は白地のいつもの組み方。サンプルを複製したページでもよい）
p = pages["S3"]
s = T.new_slide(prs, "03", None, p.lead)
white(s, 0, [p.title], size="title", font="+mj-lt")
back_image(s, IMG / "band.png", "画像の説明", h=236, right=50)
```

- `P.move` には x・y・w・h を 4 つとも渡す。レイアウトから位置を受け継いでいる枠に一部だけ渡すと、残りが 0 になり文字がページの外に出る
- 全面のページでは、テンプレートのロゴとフッターの罫線が画像の下に隠れる。白いロゴは同梱していないので、ロゴを置きたいときは依頼者に白いロゴをもらう
- 「（TODO: …）」の赤は暗い幕の上では読みにくい。画像の上の文言に TODO が残るときは、渡すときに一覧で伝える
- 大きな数字は、構成 md のボディに「**数字**：説明」と書き、分けて読んで数字を `P.text(s, x, y, w, 190, [数字], size=150, color="accent", bold=True)` で置く。説明はその下に本文の大きさで添える

## 組んだ後に見ること

SKILL.md の手順 6 に加えて、画像のページを原寸で見る。

- 白い文字（右下のページ番号も）が、重なる所のどこでも読めるか。読みにくければ `left`・`right` を上げ、それでも足りなければ文字を置く側の暗い画像に替える
- 大きくした文字の折り返し。`check_breaks.py` が拾わないことがあるので画像で見る
- 画像が上の 4 か所に収まり、画像の中に文字と「入れないもの」が無いか

## 社外に出す前の確認

- 提案先が、生成した画像の利用をどう扱っているか（依頼者に確認してもらう）
- 似た画像・商標が無いか

確認が済んでいなければ、渡すときに未確認と伝える。
