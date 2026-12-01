#!/usr/bin/env bash
# Run in Git Bash, inside the target repository.
set -Eeuo pipefail
die() { printf '%s\n' "$*" >&2; exit 1; }
model=gemini-4-neon-high
resume=false
if [[ ${1:-} == --resume ]]; then
  (( $# >= 2 )) || die '用法: --resume 工作目录 [测试命令及参数]'
  cd "$2"
  shift 2
  resume=true
  work=$(git rev-parse --show-toplevel)
  cd "$work"
  branch=$(git branch --show-current)
  [[ $branch == ai/neon-* ]] || die '请指定原先的 Neon 工作目录。'
  notes=".ai/${branch#ai/}"
  [[ -s "$notes/task.md" && -s "$notes/spec.md" ]] || die '第 1 阶段记录不完整。'
  [[ ! -s "$notes/brief.md" ]] || die '此恢复入口仅用于第 2 阶段开始前。'
  task=$(cat "$notes/task.md")
elif (( $# )); then
  task=$1
  shift
else
  read -r -p '本次要开发什么？输入需求后按回车：' task
fi
[[ -n ${task//[[:space:]]/} ]] || die '需求为空。'
if (( ! $# )); then set -- bash test.sh; fi
for cli in git agy claude codex "$1"; do
  command -v "$cli" >/dev/null || die "Git Bash 找不到 $cli"
done
if [[ $resume == false ]]; then
repo=$(git rev-parse --show-toplevel) || die '请在项目的 Git 仓库内运行。'
base=$(git -C "$repo" rev-parse --verify HEAD) || die '请先创建首次 Git 提交。'
models=$(agy models) || die 'agy models 失败，请在同一终端运行 agy 检查登录。'
grep -Eq "(^|[^[:alnum:]_-])$model([^[:alnum:]_-]|$)" <<< "$models" || die "当前 agy models 未列出 $model，请检查登录账号和 CLI 版本。"
work=$(mktemp -d "${repo}-neon-XXXXXX")
branch="ai/neon-${work##*-}"
git -C "$repo" worktree add -b "$branch" "$work" "$base"
cd "$work"
notes=".ai/${branch#ai/}"
mkdir -p "$notes"
printf '%s\n' "$task" > "$notes/task.md"
fi
printf '模型：%s\n工作目录：%s\n分支：%s\n' "$model" "$work" "$branch"
trap 'echo "流程停止，第 $LINENO 行。文件保留在 $work/$notes" >&2' ERR
# Supply inputs directly. Bash owns redirection and commands.
neon() {
  local output=$1 instruction=$2 evidence=$3
  local marker=NEON_RESPONSE_END
  local prompt="仅使用下面提供的材料。不要调用工具、执行命令或访问文件。$instruction
最后独立一行输出 $marker。
材料：
$evidence"
  agy --mode default --model "$model" -p "$prompt" </dev/null > "$output.tmp" 2> "$output.stderr" ||
    { cat "$output.stderr" >&2; die "agy 调用失败：$work/$output.stderr"; }
  tr -d '\r' < "$output.tmp" > "$output.raw"
  if ! grep -qx "$marker" "$output.raw"; then
    cat "$output.stderr" >&2
    die "Neon 未返回完整交付内容。请看 $work/$output.raw 和 $output.stderr"
  fi
  sed "/^$marker$/,$ d" "$output.raw" > "$output"
  grep -q '[^[:space:]]' "$output" || die "Neon 输出为空：$output"
}
if [[ $resume == false ]]; then
echo '[1/5] Neon High 分析需求，选择技术'
files=$(git ls-files | sed -n '1,80p' | cut -c1-120)
neon "$notes/spec.md" '给出项目结构、技术选择、实施范围和可测试的验收标准。目录清单可能截断，未知细节标明待核实。'   "$task
已提交的文件（节选）：${files:0:2200}"
fi
echo '[2/5] Claude 核实接口和目标文件'
claude -p --tools 'Read,Glob,Grep' -- "阅读 $notes/task.md、$notes/spec.md 及相关源码，输出可执行的接口、目标文件和测试方案。最终测试命令为 $(printf '%q ' "$@")。只输出方案。" </dev/null > "$notes/brief.md"
grep -q '[^[:space:]]' "$notes/brief.md" || die 'Claude 未返回实施说明。'
echo '[3/5] Codex 实现功能与可运行的测试'
codex exec --sandbox workspace-write "按 $notes/task.md、spec.md 和 brief.md（均在 $notes 目录）实现功能和真实测试，用 $(printf '%q ' "$@") 运行测试。按需给出使用文档。保留修改供审阅，不做 Git 提交。" </dev/null
echo '[4/5] Claude 联调并审查'
claude -p --permission-mode acceptEdits --tools 'Read,Glob,Grep,Edit,Write' -- "阅读 $notes 内需求和实施方案，检查代码和测试，按需修正衔接问题。检查测试入口确实执行断言并传播退出码。输出变更、剩余问题和验证建议。" </dev/null > "$notes/review.md"
grep -q '[^[:space:]]' "$notes/review.md" || die 'Claude 未返回审查说明。'
echo '[5/5] Bash 运行测试，Neon High 分析结果'
run_tests() {
  if "$@" > "$notes/tests.log" 2>&1; then result=0; else result=$?; fi
  tail -n 20 "$notes/tests.log"
}
run_tests "$@"
if (( result )); then
  neon "$notes/bug.md" '分析实际失败，提取复现条件和修复建议。'     "退出码 $result；测试输出末尾：$(tail -c 2400 "$notes/tests.log")"
  cp "$notes/tests.log" "$notes/first-failure.log"
  codex exec --sandbox workspace-write "按 $notes/bug.md 和 $notes/first-failure.log 修复失败，保留原验收标准和断言。外部脚本将复测。" </dev/null
  run_tests "$@"
fi
neon "$notes/result.md" '根据测试退出码及审查摘要，说明已验证内容和仍需手动验证的项目。'   "退出码 $result。测试输出：$(tail -c 1600 "$notes/tests.log")
审查摘要：$(head -c 1200 "$notes/review.md")"
cat "$notes/result.md"
(( result == 0 )) || die "复测失败，详见 $work/$notes/tests.log"
echo "测试命令通过。请打开 $work 查看成品；交接文档在 $notes。"
