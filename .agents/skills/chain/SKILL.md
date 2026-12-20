---
name: chain
description: >-
  启动 Antigravity（搭建框架与契约 + 联调测试）与 Codex（专注后端核心实现）串联开发流水线。
  当用户输入 /chain 或要求按串联流水线开发新架构/新功能时使用。
---

# Antigravity + Codex 串联开发流水线

严格按以下三阶段执行：

## Stage 1：Antigravity 搭建框架与后端契约
1. **建立项目框架**：创建或更新目录结构、依赖配置、前端界面/路由外壳，以及供后端对接的接口定义/桩文件（Interface / Schema / Stubs）。**不要在此阶段编写属于 Codex 负责的后端核心业务实现**。
2. **输出三份上下文契约到 `.ai/`**：
   - `.ai/context_map.md`：项目目录结构、技术栈、已建好的框架入口与接口位置（写出工作区绝对路径 `G:\CoreBase`）。
   - `.ai/spec.md`：完整功能规格、数据流与端到端验收标准。
   - `.ai/backend_brief.md`（控制在 180 行以内）：只列需要 Codex 新建或修改的**精确后端文件路径、函数/类签名、输入输出约束与边界条件**，并明确写上：**“禁止执行任何 `git` 命令，禁止修改前端与框架外壳文件，只通过文件系统读写目标后端文件”**。

## Stage 2：移交 Codex 实现后端核心
在终端运行脚本（若沙盒拦截外部 CLI 登录配置或网络，使用 `BypassSandbox: true` 重试该命令）：

    powershell -NoProfile -ExecutionPolicy Bypass -File .\run-mid-chain.ps1

## Stage 3：Antigravity 联调测试与收尾
1. 等脚本返回退出码 `0` 后，执行 `git show HEAD` 或读取后端变更文件，检查与框架接口是否严丝合缝。
2. 将后端实现接入前端/路由配置，编写并运行测试验证。
3. 简单导入、类型或配置小问题直接修复；若遇到深层后端逻辑或并发 Bug，不要反复盲改——将 30 行以内的精确文件路径、复现步骤与堆栈写入 `.ai/bug_brief.md`（注明禁止跑 `git`），然后执行：

    powershell -NoProfile -ExecutionPolicy Bypass -File .\run-mid-chain.ps1 -BugFixOnly

4. 全部验证通过后向用户汇报框架结构、后端改动与测试结果。