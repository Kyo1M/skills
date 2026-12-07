#!/usr/bin/env bash
# Skills 直下のスキルを ~/.claude/skills と ~/.agents/skills に symlink で配る。
#   link-skills.sh          symlink を張る（既存の実体は上書きせず skip として報告）
#   link-skills.sh --check  壊れた symlink / 未配置 / 同名の別実体 / README 管理表との食い違い / 置き場の側の
#                           正本の外を指す Skills の skill のリンク（outside）・Skills の skill の名前の実体（realdir）・
#                           Skills にも第三者製にも無い名前（unlisted）を報告し、あれば exit 1
#                           同名の別実体には claude.ai から同期された skill（~/.claude/skills/synced/<bucket>/<name>）も含める
#                           管理外の skill は README の「第三者製」の表の 1 列目から読む
# 置き場は環境変数で差し替え可: SKILLS_DIR CLAUDE_SKILLS_DIR AGENTS_SKILLS_DIR CODEX_SKILLS_DIR REPO_DIR
# 試用中に worktree などを指すリンクは、ALLOW_EXTERNAL_SKILLS="name1,name2" で名前を指定したものだけ warn にとどめる
#   （リンク先に SKILL.md が無いもの・実体ディレクトリは許可しない）
set -euo pipefail

SKILLS_DIR="${SKILLS_DIR:-$HOME/Developer/Skills}"
CLAUDE_SKILLS_DIR="${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}"
AGENTS_SKILLS_DIR="${AGENTS_SKILLS_DIR:-$HOME/.agents/skills}"
CODEX_SKILLS_DIR="${CODEX_SKILLS_DIR:-$HOME/.codex/skills}"
REPO_DIR="${REPO_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
NON_SKILL_DIRS="archive docs scripts node_modules"
ALLOW_EXTERNAL_SKILLS="${ALLOW_EXTERNAL_SKILLS:-}"

realpath_py() { python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "$1"; }

# 空白区切り・カンマ区切りの一覧に名前があるか
in_list() {
  local item
  for item in ${2//,/ }; do [ "$item" = "$1" ] && return 0; done
  return 1
}

# README の「第三者製」の表の 1 列目から管理外の skill の名前を読む（「orca-cli, orchestration」のような 1 行に複数の名前も分ける）
list_unmanaged() {
  local readme="$SKILLS_DIR/README.md"
  [ -f "$readme" ] || return 0
  python3 - "$readme" <<'PY2'
import re, sys
text = open(sys.argv[1], encoding="utf-8").read()
m = re.search(r"^## 第三者製[^\n]*\n(.*?)(?=^## |\Z)", text, flags=re.M | re.S)
if not m:
    sys.exit(0)
for line in m.group(1).splitlines():
    line = line.strip()
    if not line.startswith("|"):
        continue
    first = line.strip("|").split("|")[0].strip()
    if first in ("", "skill") or set(first) <= set("-: "):
        continue
    for raw in first.split(","):
        name = re.sub(r"^\[([^\]]+)\]\([^)]*\)$", r"\1", raw.strip()).strip("` ")
        if name:
            print(name)
PY2
}

list_skills() {
  local d name
  for d in "$SKILLS_DIR"/*/; do
    [ -d "$d" ] || continue
    name="$(basename "$d")"
    case " $NON_SKILL_DIRS " in *" $name "*) continue ;; esac
    if [ -f "$d/SKILL.md" ]; then echo "$name"; fi
  done
}

do_link() {
  local target name src dst status=0
  for target in "$CLAUDE_SKILLS_DIR" "$AGENTS_SKILLS_DIR"; do
    mkdir -p "$target"
    for name in $(list_skills); do
      src="$SKILLS_DIR/$name"; dst="$target/$name"
      if [ -L "$dst" ]; then
        if [ "$(realpath_py "$dst")" = "$(realpath_py "$src")" ]; then
          echo "ok    $dst"
        else
          ln -sfn "$src" "$dst"; echo "relink $dst -> $src"
        fi
      elif [ -e "$dst" ]; then
        echo "skip  $dst は実体ディレクトリ（上書きしない。手で確認する）"; status=1
      else
        ln -s "$src" "$dst"; echo "link  $dst -> $src"
      fi
    done
  done
  return $status
}

do_check() {
  local findings=0 target l name src dst readme real managed unmanaged
  managed="$(list_skills)"
  unmanaged="$(list_unmanaged)"
  # 1. 壊れた symlink
  for target in "$CLAUDE_SKILLS_DIR" "$AGENTS_SKILLS_DIR" "$CODEX_SKILLS_DIR" "$REPO_DIR/.claude/skills" "$REPO_DIR/.agents/skills" "$REPO_DIR/.codex/skills"; do
    [ -d "$target" ] || continue
    for l in "$target"/*; do
      [ -L "$l" ] && [ ! -e "$l" ] && { echo "broken   $l -> $(readlink "$l")"; findings=$((findings+1)); }
    done
  done
  # 2. Skills のスキルが両置き場に無い（別の先を指すリンクや実体は 5 で報告する）
  for target in "$CLAUDE_SKILLS_DIR" "$AGENTS_SKILLS_DIR"; do
    for name in $managed; do
      dst="$target/$name"
      if [ ! -e "$dst" ] && [ ! -L "$dst" ]; then
        echo "missing  ${dst}（$name を $target に配置していない）"; findings=$((findings+1))
      fi
    done
  done
  # 3. 同名が別の実体を指す（symlink 対は同一実体なので対象外）。claude.ai の同期先も含める
  #    両置き場のエントリのうち 5 で報告・許可するもの（正本の外を指すリンク・実体・記されていない名前）は 5 だけで数える
  local tmp; tmp="$(mktemp)"
  for target in "$CLAUDE_SKILLS_DIR" "$AGENTS_SKILLS_DIR" "$CODEX_SKILLS_DIR" "$REPO_DIR/.claude/skills" "$REPO_DIR/.agents/skills" "$REPO_DIR/.codex/skills" "$CLAUDE_SKILLS_DIR"/synced/*; do
    [ -d "$target" ] || continue
    for l in "$target"/*/; do
      [ -e "$l" ] || continue
      name="$(basename "$l")"; [ "${name#.}" = "$name" ] || continue
      [ -f "$l/SKILL.md" ] || continue
      if [ "$target" = "$CLAUDE_SKILLS_DIR" ] || [ "$target" = "$AGENTS_SKILLS_DIR" ]; then
        if ! in_list "$name" "$unmanaged"; then
          { [ -L "${l%/}" ] && in_list "$name" "$managed" && [ "$(realpath_py "$l")" = "$(realpath_py "$SKILLS_DIR/$name")" ]; } || continue
        fi
      fi
      printf '%s\t%s\t%s\n' "$name" "$(realpath_py "$l")" "$target/$name" >> "$tmp"
    done
  done
  local TAB=$'\t'
  for name in $(cut -f1 "$tmp" | sort -u); do
    if [ "$(grep "^$name$TAB" "$tmp" | cut -f2 | sort -u | wc -l | tr -d ' ')" -gt 1 ]; then
      echo "duplicate $name が別々の実体で複数の置き場にある:"
      grep "^$name$TAB" "$tmp" | awk -F'\t' '{note = ($3 ~ /\/synced\//) ? "（claude.ai から同期。claude.ai 側で無効化する）" : ""; print "           " $3 " -> " $2 note}'
      findings=$((findings+1))
    fi
  done
  rm -f "$tmp"
  # 4. README 管理表との食い違い
  readme="$SKILLS_DIR/README.md"
  if [ -f "$readme" ]; then
    for name in $(list_skills); do
      grep -q "^| \[$name\](./$name/SKILL.md)" "$readme" || { echo "readme   $name が README の管理表に無い"; findings=$((findings+1)); }
    done
    for name in $(grep -oE '^\| \[[^]]+\]\(\./[^/]+/SKILL\.md\)' "$readme" | sed -E 's/^\| \[([^]]+)\].*/\1/'); do
      [ -f "$SKILLS_DIR/$name/SKILL.md" ] || { echo "readme   管理表の $name に対応するディレクトリが無い"; findings=$((findings+1)); }
    done
  fi
  # 5. 置き場の側から見る: Skills の外を指すリンク・実体ディレクトリ・どこにも記されていない名前（1 エントリ 1 件）
  for target in "$CLAUDE_SKILLS_DIR" "$AGENTS_SKILLS_DIR"; do
    [ -d "$target" ] || continue
    for l in "$target"/*; do
      [ -e "$l" ] || [ -L "$l" ] || continue
      name="$(basename "$l")"; [ "${name#.}" = "$name" ] || continue
      # claude.ai の同期先は 3 で中身を見ている
      [ "$target" = "$CLAUDE_SKILLS_DIR" ] && [ "$name" = "synced" ] && continue
      # 壊れた symlink は 1 で報告済み
      [ -L "$l" ] && [ ! -e "$l" ] && continue
      in_list "$name" "$unmanaged" && continue
      if [ -L "$l" ]; then
        real="$(realpath_py "$l")"
        if in_list "$name" "$managed" && [ "$real" = "$(realpath_py "$SKILLS_DIR/$name")" ]; then
          continue
        fi
        if in_list "$name" "$ALLOW_EXTERNAL_SKILLS" && [ -f "$real/SKILL.md" ]; then
          echo "warn     $l -> ${real}（Skills の外を指す。ALLOW_EXTERNAL_SKILLS で許可中。試用が済んだら link-skills.sh で張り替える）"
        elif in_list "$name" "$managed"; then
          echo "outside  $l -> ${real}（正本 $SKILLS_DIR/${name} の外を指している）"; findings=$((findings+1))
        else
          echo "unlisted $l -> ${real}（Skills にも README の第三者製にも無い）"; findings=$((findings+1))
        fi
      elif in_list "$name" "$managed"; then
        echo "realdir  ${l}（symlink でない実体。symlink に置き換える）"; findings=$((findings+1))
      else
        echo "unlisted ${l}（Skills にも README の第三者製にも無い実体）"; findings=$((findings+1))
      fi
    done
  done
  if [ "$findings" -eq 0 ]; then echo "check: 問題なし"; return 0; fi
  echo "check: $findings 件"; return 1
}

case "${1:-}" in
  --check) do_check ;;
  "") do_link ;;
  *) echo "usage: $0 [--check]" >&2; exit 2 ;;
esac
