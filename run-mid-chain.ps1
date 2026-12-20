#Requires -Version 5.1
param(
    [switch]$WithClaude,
    [switch]$BugFixOnly,
    [switch]$CheckOnly,
    [string]$BranchPrefix = "ai-work"
)

[Console]::InputEncoding  = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding           = [System.Text.Encoding]::UTF8
$ErrorActionPreference    = "Stop"

Set-Location -LiteralPath $PSScriptRoot

if ($CheckOnly) {
    $cmds = @("git", "codex")
    if ($WithClaude) { $cmds += "claude" }
    foreach ($cmd in $cmds) {
        $found = Get-Command $cmd -ErrorAction SilentlyContinue
        if (-not $found) { throw "未在 PATH 中找到命令：$cmd，请先安装或重启终端/IDE。" }
        Write-Host "[OK] $cmd -> $($found.Source)" -ForegroundColor Green
    }
    exit 0
}

git rev-parse --is-inside-work-tree 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    git init | Out-Null
    Write-Host "已在 $PSScriptRoot 自动初始化 Git 仓库。" -ForegroundColor Cyan
}

if (-not (Test-Path ".gitignore") -or -not (Select-String -Path ".gitignore" -Pattern "^\.ai/?$" -Quiet)) {
    Add-Content -Path ".gitignore" -Value "`n.ai/" -Encoding UTF8
}

git rev-parse --verify HEAD 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    git add -A
    git commit --allow-empty -m "chore: initial workspace baseline" | Out-Null
}

$branch = (git branch --show-current).Trim()
if ($branch -in @("main", "master", "")) {
    $newBranch = "$BranchPrefix/$(Get-Date -Format 'yyyyMMdd-HHmm')"
    git checkout -b $newBranch
    Write-Host "已自动切出工作分支：$newBranch" -ForegroundColor Cyan
}

if (-not $BugFixOnly -and (git status --porcelain)) {
    git add -A
    git commit -m "wip: agy framework scaffold" | Out-Null
    Write-Host "已保存 Antigravity 框架基线检查点：wip: agy framework scaffold" -ForegroundColor Cyan
}

if ($BugFixOnly) {
    if (-not (Test-Path ".ai/bug_brief.md")) { throw "找不到 .ai/bug_brief.md" }
    Write-Host "`n[Escalation] 启动 Codex 根治深层后端 Bug..." -ForegroundColor Yellow
    $null | & codex exec --sandbox workspace-write "Read .ai/bug_brief.md and fix the root cause strictly in the listed backend files. Do NOT run any git commands. Keep the patch minimal."
    if ($LASTEXITCODE -ne 0) { throw "Codex 修复失败，退出码：$LASTEXITCODE" }
    Remove-Item ".ai/bug_brief.md" -ErrorAction SilentlyContinue
    git diff --stat
    exit 0
}

if (-not (Test-Path ".ai/backend_brief.md")) {
    throw "缺少 .ai/backend_brief.md，请先让 Antigravity 完成框架搭建与后端任务书编写。"
}

if ($WithClaude) {
    Write-Host "`n[Optional Stage] Claude 正在审查框架契约并收紧 backend_brief.md..." -ForegroundColor Magenta
    $null | & claude -p "Read ONLY .ai/context_map.md, .ai/spec.md, and .ai/backend_brief.md. Check edge cases, concurrency, error handling, and tighten .ai/backend_brief.md so Codex can implement it in one shot without running git commands." --permission-mode acceptEdits
    if ($LASTEXITCODE -ne 0) { throw "Claude 契约审查失败，退出码：$LASTEXITCODE" }
}

Write-Host "`n[Codex Stage] Codex 正在基于框架契约编写后端核心逻辑..." -ForegroundColor Yellow
$null | & codex exec --sandbox workspace-write "Read .ai/context_map.md, .ai/spec.md, and .ai/backend_brief.md. Implement the backend logic strictly in the target backend files listed in .ai/backend_brief.md. Respect the framework interfaces created by Antigravity. Do NOT touch frontend/scaffold entry files and do NOT execute any git commands."
if ($LASTEXITCODE -ne 0) { throw "Codex 后端实现失败，退出码：$LASTEXITCODE" }

if (git status --porcelain) {
    git add -A
    git commit -m "wip: codex backend core" | Out-Null
    Write-Host "已创建 Codex 检查点提交：wip: codex backend core" -ForegroundColor Green
}

if ($WithClaude) {
    Write-Host "`n[Optional Stage] Claude 正在基于 git diff 进行跨文件核对..." -ForegroundColor Magenta
    $null | & claude -p "Run 'git diff HEAD~1' and read .ai/spec.md. Wire the new backend core into callers and align typing/error handling." --permission-mode acceptEdits
    if ($LASTEXITCODE -ne 0) { throw "Claude 联调失败，退出码：$LASTEXITCODE" }
}

Write-Host "`n[DONE] 后端流水线执行完毕，控制权交回 Antigravity 进行联调测试与收尾。" -ForegroundColor Green
git show --stat HEAD