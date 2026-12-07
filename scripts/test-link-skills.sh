#!/usr/bin/env bash
# link-skills.sh の動作確認。一時ディレクトリに置き場を作って link と --check を検証する。
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd -P)"
# macOS の mktemp -d は /var/... を返すが /var は /private/var への symlink なので、
# realpath との比較が食い違う。物理パスに正規化してから使う。
T0="$(mktemp -d)"
[ -n "$T0" ] && [ -d "$T0" ] || { echo "NG: 一時フォルダを作れない"; exit 1; }
T="$(cd "$T0" && pwd -P)"
trap 'rm -rf "$T"' EXIT
export SKILLS_DIR="$T/Skills" CLAUDE_SKILLS_DIR="$T/claude" AGENTS_SKILLS_DIR="$T/agents" CODEX_SKILLS_DIR="$T/codex" REPO_DIR="$T/repo"
mkdir -p "$SKILLS_DIR"/{alpha,beta,docs,scripts,archive/old} "$CODEX_SKILLS_DIR/.system" "$REPO_DIR/.agents/skills/gamma" "$REPO_DIR/.claude/skills"
echo x > "$SKILLS_DIR/alpha/SKILL.md"; echo x > "$SKILLS_DIR/beta/SKILL.md"; echo x > "$SKILLS_DIR/archive/old/SKILL.md"
echo x > "$REPO_DIR/.agents/skills/gamma/SKILL.md"; ln -s ../../.agents/skills/gamma "$REPO_DIR/.claude/skills/gamma"
cat > "$SKILLS_DIR/README.md" <<'EOF'
| skill | 説明 |
|-------|------|
| [alpha](./alpha/SKILL.md) | a |
| [beta](./beta/SKILL.md) | b |
EOF
fail() { echo "NG: $*"; exit 1; }

# 1. link: 両置き場に symlink ができる
"$HERE/link-skills.sh" >/dev/null
[ "$(python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "$CLAUDE_SKILLS_DIR/alpha")" = "$SKILLS_DIR/alpha" ] || fail "claude/alpha"
[ "$(python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "$AGENTS_SKILLS_DIR/beta")" = "$SKILLS_DIR/beta" ] || fail "agents/beta"
[ ! -e "$CLAUDE_SKILLS_DIR/old" ] && [ ! -e "$CLAUDE_SKILLS_DIR/docs" ] || fail "archive/docs が対象になっている"

# 2. check: 正常なら exit 0
"$HERE/link-skills.sh" --check >/dev/null || fail "正常系の --check が非 0"

# 3. check: 壊れた symlink・未配置・同名の別実体・README 漏れを検出して exit 1
ln -s "$T/nowhere" "$CLAUDE_SKILLS_DIR/ghost"
rm "$AGENTS_SKILLS_DIR/beta"
mkdir -p "$CODEX_SKILLS_DIR/alpha"; echo y > "$CODEX_SKILLS_DIR/alpha/SKILL.md"
mkdir -p "$SKILLS_DIR/delta"; echo x > "$SKILLS_DIR/delta/SKILL.md"
out="$("$HERE/link-skills.sh" --check 2>&1)" && fail "異常系の --check が 0"
echo "$out" | grep -q 'broken.*ghost'      || fail "壊れた symlink 未検出: $out"
echo "$out" | grep -q 'missing.*agents.*beta' || fail "未配置 未検出: $out"
echo "$out" | grep -q 'duplicate.*alpha'   || fail "同名の別実体 未検出: $out"
echo "$out" | grep -q 'readme.*delta'      || fail "README 漏れ 未検出: $out"
echo "$out" | grep -q 'gamma' && fail "repo の symlink 対を重複と誤検出: $out"

# 3b. check: claude.ai から同期された同名 skill（~/.claude/skills/synced/<bucket>/<name>）を検出する
mkdir -p "$CLAUDE_SKILLS_DIR/synced/bucket1/beta" "$CLAUDE_SKILLS_DIR/synced/bucket1/docs"
echo y > "$CLAUDE_SKILLS_DIR/synced/bucket1/beta/SKILL.md"; echo y > "$CLAUDE_SKILLS_DIR/synced/bucket1/docs/SKILL.md"
out="$("$HERE/link-skills.sh" --check 2>&1)" && fail "同期された同名 skill で --check が 0"
echo "$out" | grep -q 'duplicate.*beta' || fail "同期された同名 skill 未検出: $out"
echo "$out" | grep -q 'claude.ai' || fail "同期元の案内なし: $out"
echo "$out" | grep -q 'duplicate.*docs' && fail "同名でない同期 skill を誤検出: $out"
rm -rf "$CLAUDE_SKILLS_DIR/synced"

# 4. link: 既存の実体ディレクトリは上書きしない
mkdir -p "$CLAUDE_SKILLS_DIR/delta"; echo z > "$CLAUDE_SKILLS_DIR/delta/SKILL.md"
out="$("$HERE/link-skills.sh" 2>&1)" || true
[ ! -L "$CLAUDE_SKILLS_DIR/delta" ] || fail "実体を symlink で上書きした"
echo "$out" | grep -q 'skip.*delta' || fail "上書き回避の報告なし: $out"

# 5〜11. 置き場の側から見る検査。前の手順の残りに左右されないよう、置き場を作り直してから確かめる
reset() {
  rm -rf "$SKILLS_DIR" "$CLAUDE_SKILLS_DIR" "$AGENTS_SKILLS_DIR" "$CODEX_SKILLS_DIR" "$REPO_DIR" "$T/wt"
  mkdir -p "$SKILLS_DIR"/{alpha,beta} "$T/wt"/{alpha,newbie,nofile}
  for d in "$SKILLS_DIR/alpha" "$SKILLS_DIR/beta" "$T/wt/alpha" "$T/wt/newbie"; do echo x > "$d/SKILL.md"; done
  cat > "$SKILLS_DIR/README.md" <<'EOF2'
| skill | 説明 |
|-------|------|
| [alpha](./alpha/SKILL.md) | a |
| [beta](./beta/SKILL.md) | b |

## 第三者製（管理外。場所と出所だけ記す）

| skill | 場所 | 出所 |
|---|---|---|
| gog | `~/.claude/skills/gog`（実体） | x |
| orca-cli, orchestration | `~/.agents/skills/` | y |

## 次の節
EOF2
  "$HERE/link-skills.sh" >/dev/null
  "$HERE/link-skills.sh" --check >/dev/null || fail "作り直した置き場の --check が非 0"
}
count() { echo "$out" | grep -c "$1" || true; }

# 5. Skills の skill のリンクが両方の置き場で worktree を指す → 置き場ごとに outside を 1 件（missing を重ねない）
reset
ln -sfn "$T/wt/alpha" "$CLAUDE_SKILLS_DIR/alpha"; ln -sfn "$T/wt/alpha" "$AGENTS_SKILLS_DIR/alpha"
out="$("$HERE/link-skills.sh" --check 2>&1)" && fail "outside で --check が 0"
echo "$out" | grep -q "outside.*claude/alpha -> $T/wt/alpha" || fail "outside 未検出: $out"
echo "$out" | grep -q "outside.*agents/alpha -> $T/wt/alpha" || fail "outside 未検出: $out"
echo "$out" | grep -q 'missing' && fail "outside に missing を重ねた: $out"
echo "$out" | grep -q 'check: 2 件' || fail "outside の件数: $out"

# 5b. 片方の置き場だけ worktree を指す → outside の 1 件だけ（duplicate を重ねない）。許可すれば exit 0
reset
ln -sfn "$T/wt/alpha" "$CLAUDE_SKILLS_DIR/alpha"
out="$("$HERE/link-skills.sh" --check 2>&1)" && fail "片方だけの outside で --check が 0"
echo "$out" | grep -q 'outside.*claude/alpha' || fail "片方だけの outside 未検出: $out"
echo "$out" | grep -q 'duplicate' && fail "片方だけの outside に duplicate を重ねた: $out"
echo "$out" | grep -q 'check: 1 件' || fail "片方だけの outside の件数: $out"
ALLOW_EXTERNAL_SKILLS="alpha" "$HERE/link-skills.sh" --check >/dev/null || fail "片方だけの許可したリンクで --check が非 0"

# 6. Skills に無い名前のリンク（マージ前の新しい skill を worktree から試すとき）→ unlisted
reset
ln -s "$T/wt/newbie" "$AGENTS_SKILLS_DIR/newbie"
out="$("$HERE/link-skills.sh" --check 2>&1)" && fail "unlisted リンクで --check が 0"
echo "$out" | grep -q "unlisted.*agents/newbie -> $T/wt/newbie" || fail "unlisted リンク 未検出: $out"
echo "$out" | grep -q 'check: 1 件' || fail "unlisted リンクの件数: $out"

# 7. ALLOW_EXTERNAL_SKILLS で名前を指定したリンクは warn にとどめ、exit 0
reset
for d in "$CLAUDE_SKILLS_DIR" "$AGENTS_SKILLS_DIR"; do ln -sfn "$T/wt/alpha" "$d/alpha"; ln -s "$T/wt/newbie" "$d/newbie"; done
out="$(ALLOW_EXTERNAL_SKILLS="alpha,newbie" "$HERE/link-skills.sh" --check 2>&1)" || fail "許可したリンクで --check が非 0: $out"
[ "$(count 'warn')" -eq 4 ] || fail "warn が 4 件でない: $out"
out="$(ALLOW_EXTERNAL_SKILLS="alpha" "$HERE/link-skills.sh" --check 2>&1)" && fail "指定していない名前まで許可した"
echo "$out" | grep -q 'unlisted.*newbie' || fail "指定していない名前の unlisted 未検出: $out"

# 8. 許可しても、壊れたリンクは broken、SKILL.md の無い先は unlisted のまま
reset
ln -s "$T/wt/gone" "$CLAUDE_SKILLS_DIR/gone"
out="$(ALLOW_EXTERNAL_SKILLS="gone" "$HERE/link-skills.sh" --check 2>&1)" && fail "壊れたリンクを許可した"
echo "$out" | grep -q 'broken.*gone' || fail "壊れたリンクの broken 未検出: $out"
echo "$out" | grep -q 'check: 1 件' || fail "壊れたリンクを二重に数えた: $out"
rm "$CLAUDE_SKILLS_DIR/gone"; ln -s "$T/wt/nofile" "$CLAUDE_SKILLS_DIR/nofile"
out="$(ALLOW_EXTERNAL_SKILLS="nofile" "$HERE/link-skills.sh" --check 2>&1)" && fail "SKILL.md の無い先を許可した"
echo "$out" | grep -q 'unlisted.*nofile' || fail "SKILL.md の無い先 未検出: $out"

# 9. Skills の skill の名前の実体ディレクトリ → realdir。許可しても realdir のまま
reset
rm "$CLAUDE_SKILLS_DIR/beta"; mkdir "$CLAUDE_SKILLS_DIR/beta"; echo y > "$CLAUDE_SKILLS_DIR/beta/SKILL.md"
out="$(ALLOW_EXTERNAL_SKILLS="beta" "$HERE/link-skills.sh" --check 2>&1)" && fail "実体ディレクトリで --check が 0"
echo "$out" | grep -q 'realdir.*claude/beta' || fail "realdir 未検出: $out"
echo "$out" | grep -q 'missing' && fail "realdir に missing を重ねた: $out"
echo "$out" | grep -q 'check: 1 件' || fail "realdir の件数: $out"

# 10. Skills にも第三者製にも無い実体ディレクトリ → unlisted
reset
mkdir -p "$AGENTS_SKILLS_DIR/unknown-tool"
out="$("$HERE/link-skills.sh" --check 2>&1)" && fail "記されていない実体で --check が 0"
echo "$out" | grep -q 'unlisted.*agents/unknown-tool' || fail "記されていない実体 未検出: $out"

# 11. README の第三者製（1 行に複数の名前を含む）・隠しファイル・synced は報告しない。synced の同名は従来どおり duplicate
reset
mkdir -p "$CLAUDE_SKILLS_DIR/gog" "$AGENTS_SKILLS_DIR/orca-cli" "$AGENTS_SKILLS_DIR/orchestration" "$CLAUDE_SKILLS_DIR/.trash"
ln -s ../agents/orca-cli "$CLAUDE_SKILLS_DIR/orca-cli"
ln -sfn ../Skills/alpha "$CLAUDE_SKILLS_DIR/alpha"   # 正本への相対リンクは正常
mkdir -p "$SKILLS_DIR/zzz-wip"                     # SKILL.md の無いフォルダが名前順の最後に来ても止まらない
mkdir -p "$CLAUDE_SKILLS_DIR/synced/bucket1/pptx"; echo y > "$CLAUDE_SKILLS_DIR/synced/bucket1/pptx/SKILL.md"
out="$("$HERE/link-skills.sh" --check 2>&1)" || fail "第三者製・隠しファイル・synced を報告した: $out"
mkdir -p "$CLAUDE_SKILLS_DIR/synced/bucket1/alpha"; echo y > "$CLAUDE_SKILLS_DIR/synced/bucket1/alpha/SKILL.md"
out="$("$HERE/link-skills.sh" --check 2>&1)" && fail "synced の同名で --check が 0"
echo "$out" | grep -q 'duplicate.*alpha' || fail "synced の同名 未検出: $out"
echo "$out" | grep -qE 'unlisted|realdir|outside' && fail "synced を置き場の検査で誤報告: $out"
echo "OK"
