#!/usr/bin/env bash
# 書き方原則 7⑨（直訳・造語・和語の多用を避ける）で避ける語を、md・txt から拾う。
# 使い方: scripts/check-wording.sh [パス ...]（ファイルかフォルダ。既定はカレント。フォルダは .md・.txt を探す）
# 出力は「ファイル:行:語」。見つかったら exit 1、無ければ exit 0、パスが無ければ exit 2。
# 避ける語は WORDS、拾わない言い回しは IGNORES にまとめる。言い換えは deck-outline/references/writing-principles.md の原則 7⑨。
# 拾うのは候補で、直すかは文脈で決める（本人の発言・外部の文書の引用は直さない。無生物が主語の「持つ」は拾えない）。
# macOS の bash 3.2 と BSD grep・sed で動く。
set -euo pipefail

# 避ける語（grep -E の正規表現。1 要素 1 語）
WORDS=(
  # 和語（原則 7⑨ の 1 つ目の表）
  '確かめ'
  '足す' '足し' '足さ' '足せ' '足そ'
  '名指'
  '照らす' '照らし' '照らせ' '照らさ' '照らそ'
  '起こす' '起こし' '起こさ' '起こそ' '起こせ'
  '流す' '流し' '流さ' '流せ'
  # 直訳・比喩・造語（原則 7⑨ の 2 つ目の表）
  '真実の源'
  '運用契約' '契約と要点'
  '規約駆動'
  '一括把握' '一元管理' '二層構造'
  '横串'
  '積まれた ?PR'
  '木の ?ID'
  '出来上がりは'
  'あなたは'
  '明示依頼' '明示的' '明示指示'
  '閉じた語彙' '薄いポインタ' '生き文書' '第二の'
  '量産' '昇格' '競わせ'
  '問い駆動' '一気通貫' '接地' '産物'
  'で吸収' '主軸'
  'をロード' '走査' '[Pp]rose' '差分が育'
  'に翻訳して'
  '成長パス' 'を育て'
  'ワンフロー' '型化'
  'オープンな未解決'
  '自発的に' '対話的に' '橋渡し'
  '代表インスタンス' 'operational definition' '再フレーミング'
)

# 拾わない言い回し（行の中のこの部分を消してから探す）
IGNORES=(
  '補足' '満足' '充足' '不足' '発足' '自足'
  '照らし合わせ'
  '文字起こし' '書き起こし' '引き起こ' '合流さ' '掘り起こ' '思い起こ' '呼び起こ' '巻き起こ'
  '流し込' '受け流' '読み流' '聞き流' '流し読み'
  '副産物' '生産物'
  '類型化' '定型化' '典型化' '大型化' '小型化'
  '走査線'
)

join_alt() {
  local IFS='|'
  echo "$*"
}

case "${1:-}" in
  -h|--help) sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
esac

words_re="$(join_alt "${WORDS[@]}")"
ignores_re="$(join_alt "${IGNORES[@]}")"

if [ "$#" -eq 0 ]; then
  set -- .
fi

files_list="$(mktemp)"
trap 'rm -f "$files_list"' EXIT

for p in "$@"; do
  if [ -d "$p" ]; then
    find -H "$p" \( -name .git -o -name node_modules \) -prune -o \
      -type f \( -name '*.md' -o -name '*.txt' \) -print >>"$files_list"
  elif [ -f "$p" ]; then
    echo "$p" >>"$files_list"
  else
    echo "パスが見つかりません: $p" >&2
    exit 2
  fi
done

status=0
while IFS= read -r f; do
  # 拾わない言い回しを「_」に替えてから探す（行番号は変わらない）
  hits="$(LC_ALL=C sed -E "s/(${ignores_re})/_/g" "$f" | LC_ALL=C grep -n -o -E "$words_re" || true)"
  if [ -n "$hits" ]; then
    status=1
    printf '%s\n' "$hits" | awk -v f="$f" '{ print f ":" $0 }'
  fi
done < <(sort -u "$files_list")

exit "$status"
