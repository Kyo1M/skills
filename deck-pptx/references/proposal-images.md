# 初めて会う相手への提案資料に置く、生成した画像

使うのは、取り組みがまだ始まっていない相手への提案資料（営業・初回の打ち合わせ。deck-outline の原則 98 の項目と同じ範囲）だけ。定例・報告・分析の資料と、下に挙げた以外のページでは、飾りと挿絵を置かない決まり（原則 42・39）のままにする。ここで「画像」と書くのは生成した写真調の画像で、成果物のスクショ・グラフ・図は含まない。

## 決まり

- **置くページ**：次の 4 か所に絞る。背景の最初のページは、数字を載せていても題の後ろの帯だけ置く。ほかの図と数値のページには置かない

  | ページ | 画像 | 地 |
  |---|---|---|
  | 表紙 | 全面 | 画像 |
  | テーマの 1 文 | 全面 | 画像 |
  | 背景の最初のページ | 上の帯 | 白 |
  | まとめ | 上の帯（テーマの画像を切り抜いて使う） | 白 |

- **調子**：写真調。濃紺の地に青い光を基本にし、暖色の光を差し色にする。題材は資料のテーマに合う光景にする
- **入れないもの**：キャラクター、実在の作品・人物・会場・ロゴに似たもの、顔が分かる人物
- **文字**：画像の中に文字を入れず、すべて pptx のテキストにする。画像の上の文字とロゴは白にし、暗い幕を重ねて読めるようにする
- **画像を置かないページ**：表紙の次の「私たちが目指すこと」も含め、数字と図を大きくして主役にする

## 画像の用意

1. 構成 md の図版指示にある題材ごとに、指示文を書く。生成するのは表紙・テーマ・背景の 3 枚で、16:9 にする（枠より横長だと歪む）。
   - 題材ごとに書くのは、光景と、文字を置く左 45% と下側を暗く無地に近くすること。帯にする画像は上下を切り抜くので、見せたいものを中央の高さに寄せる
   - 色（濃紺・青い光・暖色の差し色）と入れないものは、すべての指示文の末尾に同じ文で付ける
2. Codex の組み込みの画像生成で作る（Claude には画像を生成する機能が無いので、Claude で作業しているときは Codex に依頼する）。表紙 → テーマ → 背景 の順に、1 枚ずつ作って見てから次に進む。構図が合わなければ、その画像を参照に渡し、残すところと直すところを書いて作り直す。利用上限があり、9 枚ほどで達したことがあるので、候補をまとめて作らない。
3. 原寸で開き、文字・ロゴに見える模様、顔、手や頭の形の崩れが無いかを見る。使う画像は、Codex の保存先（`~/.codex/generated_images/` の下のセッションごとのフォルダ。`CODEX_HOME` を設定していればその下）から、1 枚 1MB 程度までの JPEG にして資料の素材のフォルダに置く（`sips -s format jpeg -s formatOptions 90 <元の png> --out <素材のフォルダ>/cover.jpg`）。
4. 素材のフォルダの `README.md` に記録を残す。項目は、ファイル名、使うページ、指示文の全文、生成した日と道具、何回目の画像か、左右の反転などの加工、採否と理由（使わなかった画像も）、下の「社外に出す前の確認」の結果。

**利用上限で止まったとき**：できている画像だけで組み、足りないページは濃紺の面のままにする（下の `back_image` は、ファイルが無いと濃紺の面を敷いて注意を出す）。記録に「未生成」と指示文を残し、どのページが仮の面かを依頼者に伝える。画像ができた後の入れ方は次のとおり。

- 依頼者の手直しが入っていない：同じ名前で画像を置いて組み直す
- 手直しが入っている：返ってきた版を土台にし、仮の面のページ `s` で `P.delete(P.shape(s, "画像の代わりの面"))` の後に `back_image` を呼ぶ（文字には触らない）

## 組み方

テンプレートに画像つきのレイアウトは無いので、レイアウト `01`・`03` に画像と幕を敷く。次を `build.py` に書く。

```python
from lxml import etree
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn

NAVY, BLUE = "070F28", "3B6BF7"   # 幕と、画像が無いときの面の色（画像の暗い所に合わせる）／暗い地の上の罫線の色


def back_image(s, path, alt, h=1080, clear=75, top=0.5):
    """画像と、左が暗い幕を文字の下に敷く。画像が無ければ濃紺の面にする。

    h は上端からの高さ、clear は幕が消える位置（左から%）、top は上下の切り抜きの位置（0＝画像の上端、1＝下端）
    """
    if path.exists():
        pic = s.shapes.add_picture(str(path), 0, 0, P.E(s, 1920), P.E(s, h))
        pic._element.nvPicPr.cNvPr.set("descr", alt)
        iw, ih = P.image_size(path)
        cut = max(0, 1 - (iw / ih) / (1920 / h))
        pic.crop_top, pic.crop_bottom = cut * top, cut * (1 - top)
        veil = P.rect(s, 0, 0, 1920, h, fill=NAVY, name="幕")
        veil.fill.gradient()
        veil.fill.gradient_angle = 0
        for stop, pos, opacity in zip(veil.fill.gradient_stops, (40, clear), (85, 0)):
            stop.position = pos / 100
            stop.color.rgb = RGBColor.from_string(NAVY)
            etree.SubElement(stop._gs.find(qn("a:srgbClr")), qn("a:alpha"), val=str(opacity * 1000))
        layers = [pic, veil]
    else:
        print("注意: 画像が無いので濃紺の面にした:", path)
        layers = [P.rect(s, 0, 0, 1920, h, fill=NAVY, name="画像の代わりの面")]
    for i, sh in enumerate(layers):   # 図形の並びの先頭に移すと、文字の下に入る
        s.shapes._spTree.insert(2 + i, sh._element)


def white(s, key, paras, **kw):
    """題（0）・リード文（1）などの枠に白い文字を入れる。kw は P.write_paras と同じ"""
    sh, colors = T.frame_shape(s, key), P.BASE.colors
    red, colors["bad"] = colors["bad"], "FFB0A0"   # （TODO: …）の赤は暗い地で沈むので、その間だけ明るくする
    P.write_paras(s, sh.text_frame._txBody, paras, color="white", **kw)
    colors["bad"] = red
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

ページごとの使い方（ID は例で、S2 は画像を置かない「私たちが目指すこと」。自分の構成 md の ID に直す。`IMG` は素材のフォルダ。テーマとまとめは、リード文の 1 行目にテーマの 1 文、2 行目に補う文を書いておく。1 文は 28 字ほどまでにすると、どちらも 2 行に収まる）:

```python
MINCHO = "+mj-lt"

# 表紙
p = pages["S1"]
s = T.new_slide(prs, "01")
P.move(white(s, 0, [P.phrase_wrap(p.title, 92, 1000)], size=92, font=MINCHO), x=96, y=290, w=1000, h=390)
P.rect(s, 96, 704, 110, 6, fill=BLUE)
P.move(white(s, 1, p.lead, size=34), x=96, y=742, w=900, h=60)
P.move(white(s, 12, [n.text for n in p.body], size=24), x=96, y=868, w=900, h=87)
back_image(s, IMG / "cover.jpg", "画像の説明")
white_number(s)

# テーマ（題は小さく、1 文を大きく）
p = pages["S3"]
theme, *rest = p.lead
theme = P.plain(theme)   # 太字の記法を外す
s = T.new_slide(prs, "03")
P.move(white(s, 0, [p.title], size=36, font=MINCHO), x=96, y=84, w=1200, h=60)
P.rect(s, 96, 160, 80, 5, fill=BLUE)
P.move(white(s, 1, [P.phrase_wrap(theme, 104, 1500)], size=104, font=MINCHO, line=1.25), x=96, y=270, w=1500, h=320)
for y, paras, size in ((612, rest, 30), (800, [n.text for n in p.body], 26)):
    if paras:
        P.text(s, 96, y, 1400, 130, paras, size=size, color="white")
back_image(s, IMG / "theme.jpg", "画像の説明", clear=100)
white_number(s)

# 背景の最初のページ（帯の上に題。本文は body_area(s) から下に、いつもの部品で置く）
p = pages["S4"]
s = T.new_slide(prs, "03")
white(s, 0, [p.title], size="title", font=MINCHO)
P.move(T.frame_shape(s, 1), x=96, y=352, w=1728, h=90)
T.set_lead(s, p.lead)   # 枠を動かした後に入れると、body_area(s) が帯とリード文の下になる
back_image(s, IMG / "band.jpg", "画像の説明", h=320)

# まとめ（帯の上に小さい題とテーマの 1 文。補う文をリード文の枠に入れる。本文は body_area(s) に表か箇条書きで置く）
p = pages["S9"]
theme, *rest = p.lead
s = T.new_slide(prs, "03")
P.move(white(s, 0, [p.title], size=34, font=MINCHO), x=96, y=44, w=1500, h=54)
P.rect(s, 96, 108, 70, 4, fill=BLUE)
P.text(s, 96, 132, 1500, 168, [P.phrase_wrap(P.plain(theme), 58, 840)], size=58, color="white", font=MINCHO,
       line=1.2, anchor="ctr")
P.move(T.frame_shape(s, 1), x=96, y=352, w=1728, h=90)
T.set_lead(s, rest)
back_image(s, IMG / "theme.jpg", "画像の説明", h=320, top=0.6)
```

- `P.move` には x・y・w・h を 4 つとも渡す。レイアウトから位置を受け継いでいる枠に一部だけ渡すと、残りが 0 か空になり、PowerPoint で枠が左上に飛ぶ（リード文の幅だけを変えたときは、LibreOffice の画像では崩れて見えないので気づけない）
- 全面のページでは、テンプレートのロゴとフッターの罫線が画像の下に隠れる。白いロゴは同梱していないので、依頼者に白 1 色のロゴをもらい、`back_image` の後に `s.shapes.add_picture(…)` で置く（x・y・幅の目安は、表紙が 96・110・380、テーマが 96・1012・166）
- 大きな数字は、構成 md のボディに「**数字**：説明」と書き、分けて読んで数字を `P.text(s, x, y, w, 150, [数字], size=104, color="accent", bold=True)` で置く。説明はその下に本文の大きさで添える

## 組んだ後に見ること

SKILL.md の手順 6 に加えて、画像のページを原寸で見る。

- 白い文字（右下のページ番号も）が、重なる所のどこでも読めるか。読みにくければ `clear` を上げ、それでも足りなければ文字を置く側の暗い画像に替える。光が題に重なるときは、画像の左右を反転する
- 大きくした文字の折り返し。`check_breaks.py` が拾わないことがあるので画像で見る
- 画像が上の 4 か所に収まり、画像の中に文字と「入れないもの」が無いか

## 社外に出す前の確認

- 提案先が、生成した画像の利用をどう扱っているか（依頼者に確認してもらう）
- 似た画像・商標が無いか

確認が済んでいなければ、渡すときに未確認と伝える。
