#!/usr/bin/env bash
set -Eeuo pipefail

die() { echo "$*" >&2; exit 1; }
[[ $# -ge 2 ]] || die '用法: bash corebase-flow.sh "本次需求" 测试程序 [参数...]'
task=$1
shift
for tool in git agy claude codex "$1"; do
  command -v "$tool" >/dev/null || die "找不到命令: $tool"
done
repo=$(git rev-parse --show-toplevel) || die '请先进入 CoreBase 仓库'
base=$(git -C "$repo" rev-parse HEAD)
work=$(mktemp -d "${repo}-flow-XXXXXX")
branch="ai/flow-${work##*-}"
git -C "$repo" worktree add -b "$branch" "$work" "$base"
cd "$work"
notes=".ai/${branch#ai/}"
mkdir -p "$notes"
logs=$(mktemp -d)
echo "本次代码目录: $work"
echo "本地分支: $branch"
echo "日志: $logs"
trap 'echo "流程停止（第 $LINENO 行）。现场保留在 $work，日志在 $logs" >&2' ERR
common="仅处理本次项目任务。Git 分支、暂存、提交和推送均由外部管理。遇到阻塞请说明。"
stage() { echo; echo "[$1/5] $2"; }
need() { [[ -s "$1" ]] || die "缺少交付文件 $1，请检查 $logs"; }

stage 1 'agy 分析项目并整理需求'
agy --mode accept-edits -p "$common 需求如下：$task
阅读相关仓库代码，分别写入 $notes/context_map.md（模块和路径）、$notes/spec.md（验收标准）、$notes/draft.md（后端目标文件、接口和约束）。本阶段只写这三份文档。" </dev/null | tee "$logs/1.txt"
for name in context_map spec draft; do need "$notes/$name.md"; done

stage 2 'Claude 确定接口'
cat "$notes/context_map.md" "$notes/spec.md" "$notes/draft.md" |
  claude -p --tools "" '根据输入直接输出给开发者的完整 Markdown 实施说明，保留文件路径，明确接口签名、数据类型、错误处理和验收条件。标明需要核实的假设。' > "$notes/backend_brief.md"
need "$notes/backend_brief.md"

stage 3 'Codex 实现核心逻辑'
codex exec --sandbox workspace-write "$common 阅读 $notes/backend_brief.md，只查看列出的目标文件和必要依赖。实现核心逻辑与关键断言。说明修改了哪些文件。" </dev/null | tee "$logs/3.txt"
git add -N -- .
git diff --stat "$base"

stage 4 'Claude 联调并审查'
git diff --no-ext-diff "$base" -- . ":(exclude)$notes/**" |
  claude -p --permission-mode acceptEdits --tools 'Read,Edit,Write,Glob,Grep' "$common 标准输入是本次代码差异。阅读 $notes/spec.md 和 $notes/backend_brief.md，对照验收项检查实现，按需修改调用方、配置和接口衔接。把已完成与仍有疑问的项目写入 $notes/review.md。" |
  tee "$logs/4.txt"
need "$notes/review.md"

stage 5 'agy 补测试，脚本运行实际测试命令'
agy --mode accept-edits -p "$common 根据 $notes/spec.md 和 $notes/review.md，为本次改动补必要的测试与模拟数据，按需更新使用文档。测试由外部脚本执行。" </dev/null | tee "$logs/5.txt"
if ! "$@" > "$logs/test.log" 2>&1; then
  tail -n 80 "$logs/test.log"
  tail -n 200 "$logs/test.log" |
    claude -p --tools "" '从测试输出提取失败用例、关键堆栈、实际与预期，形成简短修复说明。区分环境和实现问题。' > "$notes/bug_brief.md"
  need "$notes/bug_brief.md"
  codex exec --sandbox workspace-write "$common 按 $notes/bug_brief.md 和 $notes/spec.md 修复失败原因。保留验收标准和原测试强度。若为环境问题则报告。外部脚本将重跑同一测试。" </dev/null | tee "$logs/fix.txt"
  "$@" > "$logs/retest.log" 2>&1 || { tail -n 80 "$logs/retest.log"; die "复测仍失败。查看 $logs/retest.log"; }
fi
git add -N -- .
git diff --check "$base"
git diff --stat "$base"
echo "测试命令已通过。代码与交接文档: $work"
echo "本地分支: $branch（修改待审阅、提交）。日志: $logs"
