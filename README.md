# skills

自作 skill の正本を管理するリポジトリ。Claude Code と Codex の両方から symlink で使う。

## 置き場のルール

自作 skill の正本は 2 系統だけ。

| 系統 | 正本 | 入るもの |
|---|---|---|
| Skills リポジトリ（このリポジトリ） | `~/Developer/Skills/<name>/` | どのリポジトリでも使う skill |
| 各業務・案件リポジトリ | そのリポジトリの `.agents/skills/<name>/` に実体、`.claude/skills/<name>` は `../../.agents/skills/<name>` への symlink | そのリポジトリの規約に依存する skill |

- Claude Code は `~/.claude/skills/`、Codex は `~/.agents/skills/` を読む。どちらにも実体を置かず、`scripts/link-skills.sh` が張る symlink だけを置く。`~/.codex/skills/` は Codex 側で非推奨なので使わない。
- 同じ名前の skill は 1 つの実装だけ。リポジトリごとの違いは、そのリポジトリの CLAUDE.md / AGENTS.md に書き、skill が規約として読む。例外として、ほかの人と共有するリポジトリには、このリポジトリの正本の写し（同期の手段を用意し、写しは直接直さない）か、そのリポジトリ用の版を置いてよい。Claude Code では `~/.claude/skills/` が優先されるので、このリポジトリのリンクがある手元では、写しもそのリポジトリ用の版も直接は呼ばれない。`meeting-minutes` だけは、リポジトリ側に同じ名前の skill があれば、それを読んで従う（Step 0）。
- claude.ai には自作 skill を置かない。claude.ai で有効な skill は `~/.claude/skills/synced/` に同期され、Claude Code に `anthropic-skills:<name>` として見える（Anthropic 製の docx・pptx 等もここに入る）。自作を上げると同名の別実体になるので、スマホや Chrome から使いたい skill が出たら、このリポジトリの正本を上げ直したうえで下の「claude.ai 専用」に記す。
- skill が見えないときは symlink 切れを疑う: `scripts/link-skills.sh --check`
- 使わなくなった skill は `archive/` へ `git mv` する（symlink の対象外。退避理由は `archive/README.md`）。

## 新規スキル追加手順

```bash
NAME=<skill-name>
mkdir -p ~/Developer/Skills/$NAME
$EDITOR ~/Developer/Skills/$NAME/SKILL.md
~/Developer/Skills/scripts/link-skills.sh      # ~/.claude/skills と ~/.agents/skills に symlink
```

Claude Code と Codex を再起動して認識を確認したら、`git add` & commit し、下の管理表に追記する。`scripts/link-skills.sh --check` が管理表との食い違いを報告する。`~/Developer/Skills` の作業ツリーが symlink の参照先なので、作業はブランチを切った worktree で行い、`~/Developer/Skills` は main のままにする（別のブランチに切り替えると、そのブランチに無い skill やグローバル CLAUDE.md が読み込む `writing-core.md` が消える）。

## 定期点検

月初に、このリポジトリのフォルダで `scripts/link-skills.sh --check` を 1 回走らせ（ほかのリポジトリの中で走らせると、共有のために置いた写しも `duplicate` と出る）、壊れたリンク・未配置・同名の別実体（claude.ai から同期された同名 skill を含む）・管理表との食い違いをゼロにする。置き場の側からも見て、Skills の skill のリンクが正本の外を指すもの（`outside`）、Skills の skill の名前の実体（`realdir`）、管理表にも下の「第三者製」の表にも無い名前（`unlisted`）を報告する。worktree の skill を試しているあいだは `ALLOW_EXTERNAL_SKILLS="<名前>,<名前>" scripts/link-skills.sh --check` と名前を指定して走らせ、指定した名前は `warn` にとどめる。素の `--check` では失敗するので、試用の後の張り替え忘れに気づける。

`table-definition`・`metric-definition` の既定の型（`references/*-schema.md`）は、[project-context-template](https://github.com/Kyo1M/project-context-template) の `docs/guide/data-definition-guide.md` 2・3 章の写し。型はテンプレートのガイドを先に直してから写し、`scripts/check-schema-copies.sh` で一致を確認する。

## 管理対象スキル（Skills リポジトリ管理）

| skill | 説明 |
|-------|------|
| [grill-me](./grill-me/SKILL.md) | 批判的壁打ち。前提を疑い・論点ツリーを整理し・ヌケモレと反証を指摘する。アイデア壁打ちモード・プラン精査モード（終了時に論点整理 md を残す）と、率直な評価を往復なしで返すモード（一度で評価モード）の 3 モード |
| [brainstorming](./brainstorming/SKILL.md) | 対話で要件と設計を固め、`docs/superpowers/specs/` に設計書を書いて writing-plans へ渡す（設計書でファイル・テスト・完了条件まで決まっていれば、計画を省いて実装に進む）。superpowers 6.4.1（MIT、Jesse Vincent）から取り込み、他の superpowers skill への参照を外した |
| [writing-plans](./writing-plans/SKILL.md) | 設計書から実装計画を作り、実行方法（サブエージェント／このセッション）を選んでもらう。superpowers 6.4.1（MIT）から取り込み |
| [deck-outline](./deck-outline/SKILL.md) | 資料・スライドの「構成」を実装前に実文言の Markdown で設計する。提案資料と、考え方・全体像を伝えるページは、見せる絵と言いたいこと 1 文を文言より先に決める。入力メモのインベントリ化とトレーサビリティで、依頼者のメモの黙った省略を防ぐ。書き方原則の正本（`references/writing-principles.md`）と要約（常時適用の `writing-core.md`、資料・レポート用の `principles-digest.md`）もこの skill に置き、手直しされた最終版から原則を学ぶ手順もここにある |
| [deck-pptx](./deck-pptx/SKILL.md) | 構成 md から、PowerPoint で直せる pptx を組む。同梱の事業用テンプレート（ロゴあり・ロゴなし）か前回の資料を土台にし、共通の部品（`scripts/parts.py`・`template.py`・`outline.py`）と資料ごとの短い `build.py` で組む。組むたびに構成 md との文言の照合（`check_text.py`）・折り返しの点検（`check_breaks.py`）・パッケージの確認（`check_package.py`）・全ページの画像化（`pptx_to_png.sh`）を通す。依頼者が手直しした pptx のコメントと直接の手直しの一覧（`review_edits.py`）と版上げも担う。提案資料の考え方・全体像を伝えるページは図を本文にして組み、定例などは表・カードのページの直後に図の案を並べる（資料の種類ごとの組み方は書き方原則 106 の表） |
| [deck-critique](./deck-critique/SKILL.md) | 資料（構成 md / 完成 pptx）を作成とは別の目で批評・推敲する。指摘リスト+修正案を返す（勝手に直さない） |
| [deck-infographic](./deck-infographic/SKILL.md) | 完成済みの pptx に、ページごとのインフォグラフィック案を元のページの直後に追加した新しい版を作る。案のページはタイトル・リード・フッターを pptx の文字で残し、本文を図にする（箱・矢印・アイコンは PNG、図の中の文字は PowerPoint で直せるテキストボックスで、図と 1 つのグループ）。元のページは残し、採否は依頼者が選ぶ。提案資料の図解のページでは、案を並べず、図を本文にする。図は SVG を Python で描き Chrome headless で PNG に書き出す（部品は `scripts/figlib.py`、書き出しは `scripts/render.sh`、pptx の組み立ては `scripts/build_deck.py`、例は `references/example-cycle.py`、型の選び方は `references/figure-types.md`） |
| [meeting-minutes](./meeting-minutes/SKILL.md) | 対象 repo の CLAUDE.md / AGENTS.md と運用ガイドから出力先・命名・スキーマ・型・承認レベル・git 運用を読み取り、議事録を作る。規約にタスク台帳があれば、台帳追記と会議で報告された着手・完了の反映・重い決定だけの決定案・llms.txt・wiki 差分まで 1 回で行う（ID・状態・確認項目はガイドに従う。GitHub Issue 連携を定める repo では前回からの進捗とタスク登録の下書きも。Issue は読むだけ、`references/github-issue-sync.md`）。文字起こしがあれば議事録の要点を文字起こしと照合してから保存前の確認に進む。質問は日付と人物が分からないときと保存前の確認 1 回だけ |
| [table-definition](./table-definition/SKILL.md) | 対象 repo の CLAUDE.md / AGENTS.md と運用ガイドから置き場と型を読み、定義書（Excel・DDL・ヘッダ）や口頭説明から 1 論理テーブル 1 YAML（粒度・キー・列・関係・注意点）と wiki「データ」表を作る。置き場が無い repo では `docs/tables/` を承認後に新設する。値・ID・件数は書かない。型の既定は `references/table-schema.md` |
| [metric-definition](./metric-definition/SKILL.md) | 対象 repo の CLAUDE.md / AGENTS.md と運用ガイドから置き場と型を読み、既存の SQL・指標定義書・分析設計や口頭説明から 1 指標 1 YAML（式・分子と分母・母集団・束ね方・区分・突き合わせの結果）と wiki「用語」表の行を作る。SQL ごとの取り方の割れを並べて正を決めてもらう。置き場が無い repo では `docs/metrics/` を承認後に新設する。値・ID・件数は書かない。型の既定は `references/metric-schema.md` |
| [analysis-plan](./analysis-plan/SKILL.md) | 分析計画を立てる。置き場・名前・外に出してよい範囲は対象 repo の AGENTS.md / CLAUDE.md から読む。仮説を並べる前に、目的（誰のどの判断に使うか）→ 指標の定義 → 指標ごとの現状把握（概要・具体例・推移・関係。結論は出さない）→ 目的ごとの仮説検証（検証方法の種類と、当たったら・外れたらで変わること）の順で計画 md を組む。計画の行が analysis-notebook の問いになる。1 回の分析ごとの分析設計 md（目的と想定アウトプット・基本情報・要素の見方・レポートの目次・期限）も作り、レビューは直す前の版をステージして差分で見せる。雛形は `references/plan-template.md`・`references/design-template.md`、3 つの analysis skill に共通する考え方は `references/analysis-principles.md` |
| [analysis-notebook](./analysis-notebook/SKILL.md) | 問いを軸にした分析 notebook を作る。問い定義 → 最小分析設計 → 実装 → 実行・検証 → 結論要約で、各問いに回答／根拠／確度／限界／次アクションを置く。形式は対象 repo の AGENTS.md / CLAUDE.md から読み、無ければ marimo にする（`references/marimo.md`・`references/jupytext.md`）。marimo の出力は `scripts/read_session.py` で読む |
| [analysis-report](./analysis-report/SKILL.md) | 分析レポートを Markdown で作る（md が正本）。notebook のまとめ表と回答を一次ソースにし、答えていないことを補わない。読み手の型はクライアント向け・研究者向け（`references/reader-*.md`）。置き場・notebook の外に出してよい範囲は対象 repo の AGENTS.md / CLAUDE.md から読む |
| [understand](./understand/SKILL.md) | 完成した資料・分析を、ユーザーが説明できるところまで対話で理解させる。質問と想定回答の組の teach-back で確認し、説明台本・用語と数式・FAQ を explainer として残す。共有前の理解の確認にも使う |
| [dashboard-review](./dashboard-review/SKILL.md) | ダッシュボードを作る・直す・共有する前の点検。過去に受けた指摘のチェックリスト（`references/checklist.md`）を当て、画面の数字と元データの突き合わせ・画面の行き来・幅ごとの表示・前の版にあった機能の抜けを操作して確認する。確認用のコードは対象 repo に置く。新しい指摘はチェックリストに追記する |
| [docx-export](./docx-export/SKILL.md) | md を画像を埋め込んだ docx にする（pandoc、`scripts/md_to_docx.py`）。frontmatter を除き、表に罫線を付け、見出し・表・画像の数を照合する。求められれば Google ドキュメントにして Drive のフォルダに置き、ページ分けなしにする（`scripts/docx_to_gdocs.py`。認証は gog か任意のトークンのコマンド、作り直しは同じ URL に差し替え） |
| [worklog](./worklog/SKILL.md) | Claude Code / Codex のログからプロジェクト・案件ごとの稼働時間をバーで見せ、作業内容を要約する。数字は `worklog` CLI(`~/Developer/claude-worklog`、GitHub Kyo1M/claude-worklog)が出し、skill は素材を読んで要約・稼働報告の下書きを書く |

## リポジトリ管理の業務・案件スキル（場所だけ記す）

| リポジトリ | 場所 | skill |
|---|---|---|
| kyo1M-business | `.agents/skills/`（実体、git 管理）。`.claude/skills/` は symlink | business-planning, contact-profile-drafter, git-commit, hypothesis-map, project-update-from-meetings |
| writing-articles | 同上 | article-pipeline（note・Zenn 記事の企画→公開準備） |
| continova-hp | 同上 | continova-business-card（名刺を HTML → Chrome PDF で出力） |
| 非公開の案件リポジトリ | `.agents/skills/`（実体、git 管理外）。`.claude/skills/` は symlink | 各リポジトリの AGENTS.md に記す |

## 第三者製（管理外。場所と出所だけ記す）

| skill | 場所 | 出所 |
|---|---|---|
| gog | `~/.claude/skills/gog`（実体） | steipete/gogcli |
| agmsg | `~/.agents/skills/agmsg` | 導入物（`VERSION`・`uninstall.sh` がある） |
| orca-cli, orchestration | `~/.agents/skills/` | stablyai/orca（同上） |

## claude.ai 専用

なし。自作 7 件（brutal-advisor、hypothesis-map、html-slide-deck、kpi-structure、meeting-minutes、note-writing-assistant、project-overview）は claude.ai 側で無効化済み（2026-09-29、`synced/` から消えたことを `--check` で確認）。ローカルに無かった 3 件の控えは `archive/claude-ai-skills/`。

## スキル間の使い分け（3 レーン）

**資料作成レーン**:

```
(論点が固まっていなければ) grill-me → deck-outline（構成 md。提案資料は、骨組みの合意で見本の 2 ページを deck-pptx で先に組んで見せる） → deck-critique（構成 md の批評） → deck-pptx（PowerPoint で直せる pptx。提案資料の図解のページは図を本文にして組む。できた pptx も deck-critique で批評できる）
定例・前からある資料・そのほかの新しい資料で、目指す姿・全体像・段階・ロードマップのページを表・カードで組んだとき（頼まれなくても。書き方原則 106 の表）と、図で分かりやすくしたいと頼まれたとき → deck-infographic（元のページの直後に、本文を図にした案のページを追加した新しい版。図の中の文字も PowerPoint で直せる）
```

初稿の文章ルールは `deck-outline/references/principles-digest.md`（書き方原則の要約）。

**分析レーン**:

```
(問いが固まっていなければ) grill-me → table-definition・metric-definition（使うテーブルと指標の定義を YAML に。分析設計の前でも途中でもよい） → analysis-plan（目的・指標・現状把握・仮説検証の計画と、1 回の分析ごとの分析設計。設計は合意してから分析に入る） → analysis-notebook（問いを軸にした notebook。データを見て設計を直しながら） → analysis-report（md のレポート） → docx-export（docx。求められれば Google ドキュメントにして Drive に置く）
共有・説明の前に understand（teach-back と explainer）
```

**設計・実装レーン**:

```
軽い壁打ちなら最初から brainstorming → docs/superpowers/specs/ に設計書 → writing-plans（設計書でファイル・テスト・完了条件まで決まっていれば省く）→ 実装
深掘りが要るときは grill-me（論点整理 md）→ brainstorming に接続
一度で率直な評価だけ欲しいときは grill-me の一度で評価モード
```

書き方原則の正本は `deck-outline/references/writing-principles.md`（ルールと理由）。原則ごとの実例と経緯は `deck-outline/references/tone-examples.md`。要約は 2 つで、資料以外の文章にも常に効く原則は `writing-core.md`（グローバル `~/.claude/CLAUDE.md` が `@` で読み込み、`~/.codex/AGENTS.md` はこのファイルを読むよう指示している）、資料・レポートの制作で引く原則は `principles-digest.md`。新しい書き方フィードバックは正本・tone-examples・principles-digest に必ず反映し、常時適用の原則が変わるときだけ writing-core も直す。原則 7⑨ で避ける直訳・造語・和語は、`scripts/check-wording.sh <パス>` が md・txt から拾い、`ファイル:行:語` で出す。

## 別の Mac での始め方

```bash
git clone https://github.com/Kyo1M/skills.git ~/Developer/Skills
~/Developer/Skills/scripts/link-skills.sh            # ~/.claude/skills と ~/.agents/skills に symlink
brew install uv poppler                              # 資料系のスクリプトは uv run で動き、依存は各ファイルの先頭にある
brew install --cask libreoffice google-chrome        # pptx の画像化と、インフォグラフィックの図の書き出し
~/Developer/Skills/deck-pptx/scripts/selftest.sh     # 例の資料を組み、照合・画像化・図の書き出しまで確認する
~/Developer/Skills/scripts/check-wording.sh <パス>    # 原則 7⑨ で避ける語を md・txt から拾う
uv run ~/Developer/Skills/deck-pptx/scripts/check_ai_like.py <構成 md か pptx>   # 原則 7⑩〜⑭ の候補（繰り返し・断り書き・抽象的な動詞・抽象的な名詞で終わる題・「される」）を出す
```

Claude Code と Codex を再起動して skill が見えることを確認する。書体はヒラギノ（Mac の標準）を前提にしている。

## ライセンス

[MIT](./LICENSE)。ただし `deck-pptx/assets/templates/` のロゴあり版に含まれるロゴと社名（continova）は対象外。自分の資料にはロゴなし版を使うか、ロゴを差し替える（手順は `deck-pptx/references/template-guide.md`）。superpowers から取り込んだ skill（brainstorming・writing-plans）は元の MIT ライセンス（Jesse Vincent）に従う。

## 注意

- 機密情報（API キー・トークン）は SKILL 内にハードコードしない。Keychain 等から参照する。
- `~/.claude/skills/` や `~/.agents/skills/` に実体ディレクトリを作らない。`scripts/link-skills.sh` は実体があると上書きせず skip として報告する。
