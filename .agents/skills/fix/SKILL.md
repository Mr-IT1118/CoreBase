---
name: fix
description: >-
  压缩报错堆栈并呼叫 Codex 定点修复深层后端 Bug。当用户输入 /fix 或要求把后端复杂 Bug 交给 Codex 根治时使用。
---

# 呼叫 Codex 定点修复后端 Bug

1. 定位用户给出的报错日志或失败测试：若仅是前端、配置、路径或简单导入问题，由 Antigravity 直接修复并验证。
2. 若属于深层后端核心逻辑、状态机或并发 Bug：将目标后端文件路径、复现条件与关键堆栈压缩在 30 行以内写入 `.ai/bug_brief.md`，明确注明**禁止 Codex 执行任何 `git` 命令**。
3. 在终端执行（若沙盒拦截 CLI 鉴权文件则用 `BypassSandbox: true`）：

    powershell -NoProfile -ExecutionPolicy Bypass -File .\run-mid-chain.ps1 -BugFixOnly

4. 脚本完成后重新运行复现命令或单元测试，确认问题彻底解决并汇报。