# AGENTS.md

本文件是仓库的通用 AI coding agent 入口（Codex / Cursor / Copilot / DSH 等）。
项目背景、历史设计决策和完整开发红线见 [CLAUDE.md](CLAUDE.md)。**开工前两份都要读。**

## 立刻要记住的约束

- 每个会话用自己的 git worktree + 独立分支；不要在 `main` 直接改代码，也不要动别人的 worktree / 未提交改动。
- 不写提速、并发、绕反爬；这是个人求职辅助工具。
- 不提交敏感产物（`.env` / `chrome_profile*/` / `logs/` / `resume/*.pdf` / `send_images/` 等）；不要改 `.gitignore` 放出它们。
- 不用 mock 浏览器自动化或真 LLM 冒充端到端验证；浏览器自动化改动用真实 `DRY_RUN` 手测。
- 改完跑相关测试；新增公开函数补 happy path + edge case；前端改动跑 `pnpm --dir tauri-ui test` 和 `pnpm --dir tauri-ui build`。
- 变量名 / 函数名用英文，注释可以中文；不要把 AI 协作者写进 commit 的 `Co-Authored-By` trailer。

## 版本发布与自动更新（强制）

v0.6.0 起安装版支持应用内更新。更新弹窗里的「更新内容」不是手工维护的：
release workflow 会把**上一个稳定 tag 到当前 tag 的提交主题**，和 GitHub 自动生成的
变更说明合并，写入 `latest.json` 的 `notes`。

所以：**commit 主题就是用户看到的更新说明，写 commit 时就要按用户能读懂的方式写。**

### 写 commit

- 面向用户的提交用一句可读的中文说明，例如
  `feat(ui): 更新弹窗展示新增与修复内容`、`fix: 修复更新下载中断后无法重试`；
  不要用 `wip` / `update` / `fix bug` / `misc` 这类放进更新弹窗毫无信息量的标题。
- 一个 commit 只做一件事；用户可见的改动不要藏在无法理解的批量提交里。
- `chore:` / `docs:` 也要写清楚；不要用空泛标题掩盖真实改动。

### 打 tag 与构建

- 正式发版用稳定 tag `vX.Y.Z`（如 `v0.6.1`、`v0.7.0`），**必须打在 `main` 的提交上**。
  版本号由 CI 的 `scripts/set_version.py` 从 tag 注入，不要手动改
  `pyproject.toml` / `Cargo.toml` / `tauri.conf.json` / `Tauri.toml` 来发版。
- 不要用 `-rc` / `-preview` 等 tag 走正式更新链路：`set_version.py` 为了 MSI 兼容会去掉
  预发布段，导致应用内版本与 `latest.json` 版本不一致。预检 tag 用完必须删除对应
  draft Release 和远端 / 本地 tag。
- 已发布的 tag 不要移动、删除或复用；`latest.json` 里的下载 URL 固定指向该 tag 的资产。
- 推 tag 前确认 GitHub Secrets `TAURI_SIGNING_PRIVATE_KEY` /
  `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` 已配置，且与配置里的 `plugins.updater.pubkey` 配对。
- 私钥 / 密码只放本机备份和 GitHub Secrets，绝不提交、绝不发到聊天 / 日志里；
  丢失或轮换私钥会让旧版本无法验证后续更新。维护者本机备份路径为
  `%USERPROFILE%\.tauri\boss-zhipin-updater.key` 与同目录的密码文件。

### 发布 Release

- 推 tag 后等 Release workflow 的 Windows / macOS arm64 / macOS Intel 三个 build job 和
  release job **全部成功**。
- 检查 draft Release：三个安装包、两个 macOS `*.app.tar.gz`、所有 `.sig`、`latest.json`、
  `SHA256SUMS.txt` 齐全；更新说明包含本次提交。
- **必须手动 Publish，并标记 Latest**。只创建 draft 不发布，用户端
  `https://github.com/4evour/Bosszhipin-job-bot/releases/latest/download/latest.json`
  仍指向旧版，用户收不到更新。
- 发布后访问公网 `latest.json`，核对 `version`、`notes` 和三平台 URL 可下载。
  不要手工修改已上传的 `latest.json` 或 `.sig`。
- 如果 tag 在正式发布前失败：在分支修复并合入 `main` 后，删除失败 run 对应的 tag 与
  未发布的 draft，重新打 tag；已正式发布的 tag 不要动，修好后续发新版本。

### 发版文档

- 发版前更新 README / README_EN：「我该下载哪个安装包」的版本号、文件名、大小；
  确认 CHANGELOG 最新条目已补。
- 更新说明与发布机制细节见 [docs/wiki/designs/auto-update.md](docs/wiki/designs/auto-update.md)。
- 改了发布脚本或 workflow，至少跑：

  ```bash
  uv run pytest tests/test_release_metadata.py tests/test_macos_packaging.py -v
  uv run pytest tests/ -q
  pnpm --dir tauri-ui test
  pnpm --dir tauri-ui build
  ```

### 自动守卫

release workflow 在生成 `dist/generated-notes.md` 后会检查至少存在一条 `* ...` 提交级更新内容；
没有就直接失败，不会创建空白更新说明的 Release。不要绕过这个检查。
