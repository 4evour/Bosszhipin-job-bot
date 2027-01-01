# 贡献指南

欢迎给本项目提 issue / PR。这份文档说清楚怎么帮忙、什么改动会被收、什么改动需要先讨论。

先读 [README.md](README.md)（安装与使用）、[README_TECH.md](README_TECH.md)（技术栈与构建）和 [CLAUDE.md](CLAUDE.md)（项目红线与协作约定）。

## 怎么帮忙最有用

| 能做什么 | 大概工作量 | 备注 |
|---|---|---|
| 跑一遍 README 的安装与首次运行步骤，把卡住的地方提 issue | 半小时 | **最有价值**，新用户视角看不到的盲点最多 |
| 报具体 bug + 复现步骤 | 几分钟到几小时 | 优先选 `bug` label 的 issue；附日志时记得脱敏 |
| 修文档错别字 / 不准确的描述 | 几分钟 | 直接发 PR 即可 |
| 给核心模块补单测 | 1-2 小时 | `tests/` 下选一个还没覆盖的函数；新公开函数至少补 happy-path 和 1 个边界 |
| 改进浏览器自动化 / 页面选择器 | 几小时 | 需要真实浏览器跑通 Dry-run，不能只看 mock |
| 改进 GUI / Tauri 交互 | 几小时到一周 | 改动大或涉及交互方向时先开 issue 讨论 |
| 新功能 / 架构调整 | 视范围 | 先开 issue，等维护者确认方向再动手 |

## 开工前

需要 Python >= 3.11、[uv](https://docs.astral.sh/uv/)；改前端或从源码启动 GUI 还需要 Node.js 和 pnpm。CI 使用 Python 3.13、Node 24 / pnpm 10；浏览器自动化使用 Chrome 或 Edge。

```bash
# 1. fork 后 clone 自己的仓库，或直接为当前仓库提分支
git clone https://github.com/4evour/Bosszhipin-job-bot.git
cd Bosszhipin-job-bot

# 2. 安装依赖（改前端时再装并构建前端）
uv sync --python 3.13
pnpm --dir tauri-ui install --frozen-lockfile

# 3. 起独立分支
git switch -c fix/browser-selector

# 4. 写改动并验证（具体命令见下方「测试要求」）
uv run pytest tests/ -v
```

同时开多个会话 / 多个任务时，不要共用目录切分支，见下方「多会话 / 并行开发」。

## 分支命名

- `fix/<简短描述>` —— bug 修复
- `feat/<简短描述>` —— 新功能
- `docs/<简短描述>` —— 文档
- `chore/<简短描述>` —— 杂活（CI / lint / 依赖升级）
- `refactor/<简短描述>` —— 重构（不改外部行为）

## 多会话 / 并行开发

同一台机器同时开多个会话（人或 AI）开发不同任务时，**不要共用一个工作目录切分支**：所有会话共享同一个检出，`git checkout` / `git switch` 会互相影响，未提交改动也会混在一起。每个任务使用独立 worktree（独立目录 + 独立分支）：

```bash
# 在仓库根目录执行；<task> 用分支名里的简短描述
git worktree add -b feat/<task> .agents/worktrees/<task> main
cd .agents/worktrees/<task>
uv sync --python 3.13   # 新 worktree 不含 .venv / .env / chrome_profile 等被忽略文件

# ... 开发、测试、提交 ...

# 合并后清理 worktree（分支保留）
git worktree remove .agents/worktrees/<task>
```

- 只在自己的 worktree 里改文件；不要切主工作区的分支，不要动其他 worktree，不要提交或清理别人留在主工作区的未提交改动。
- 带前端改动时在 worktree 内另跑 `pnpm --dir tauri-ui install --frozen-lockfile`。
- 合并前先同步 `main`（`git fetch origin && git rebase origin/main`），在各自分支解决冲突。
- 主工作区的 `main` 保持干净，只做集成；`.agents/worktrees/` 已被内部 `.gitignore` 忽略。
- 使用 DSH Desktop 时，可在插件页启用官方「变更请求与工作树」，新建会话勾选「新建工作树」即可自动创建 worktree 与分支（详见 [`CLAUDE.md`](CLAUDE.md)）。

## Commit 信息

中英文都行，但要**讲清楚 why 而不是 what**。差的例子：

```
Update finding_jobs.py
Fix bug
```

好的例子：

```
登录页选择器失效：BOSS 改版后结构化 XPath 不再匹配，改用可见文本匹配

之前定位登录入口用的是按 DOM 层级写死的 XPath，页面嵌套一变就断。
现在按可见文案匹配并保留原有等待与重试逻辑。
```

每个 commit 限定在一件事 —— review 难度跟 diff size 是平方关系，把 5 件事打成 5 个 commit 比堆一个大 commit 容易看得多。不要使用带 AI 协作者署名的 `Co-Authored-By` trailer。

## 发版与自动更新

从 v0.6.0 起，安装版会在应用内展示「更新内容」。它不是手写的：release workflow 会把
上一个稳定 tag 到本次 tag 的提交主题和 GitHub 自动生成的变更说明写进 `latest.json` 的
`notes`，所以 **commit 主题就是用户看到的更新说明**。

- 面向用户的 commit 主题写成一句能直接展示给用户的变更说明（如 `feat(ui): ...`、
  `fix: ...`），不要用 `wip` / `update` / `fix bug`；一个 commit 只做一件事。
- 正式发版用稳定 tag `vX.Y.Z`，且打在 `main` 上；不要用 `-rc` / `-preview` tag 走正式更新
  链路，预检完要删除对应 draft Release 和 tag。
- 推 tag 后等 Release workflow 三个 build job 和 release job 全部成功；创建的是 draft
  Release，必须核对资产与 `latest.json` 后手动 **Publish** 并标记 **Latest**，否则用户收不到更新。
- 更新签名私钥 / 密码只放 GitHub Secrets 和本机备份，不提交、不随意轮换；已发布 tag
  不移动或复用。
- 发版前同步 README / README_EN 的版本号、安装包名与大小，以及 CHANGELOG 最新条目；
  发布后检查公网 `latest.json`。

完整规范和检查清单见 [AGENTS.md](AGENTS.md) 与
[docs/wiki/designs/auto-update.md](docs/wiki/designs/auto-update.md)。

## PR 描述

模板（不强制，建议跟）：

```markdown
## 解决的问题
（issue 链接 / 一句话描述）

## 怎么改的
（关键设计决策、影响范围）

## 测试
- [ ] uv run pytest tests/ -v
- [ ] 改了前端时运行 pnpm --dir tauri-ui test 和 pnpm --dir tauri-ui build
- [ ] 改了浏览器自动化时，在真实浏览器里跑过 DRY_RUN 并说明结果
- [ ] 改了 GUI 时附上脱敏前后的截图
```

## 安全红线

**永远不要提交这些文件**（相关路径已在 `.gitignore`，但提醒一下）：

- `.env` —— 本机运行配置，可能含姓名、个人招呼语等
- 含个人求职条件或招呼语的 profile —— 仓库只保留脱敏示例
- `chrome_profile/`、`chrome_profile-*/` —— 含 BOSS 登录 cookie
- `logs/` —— 含真实岗位、招呼语和发送记录
- `send_images/` —— 含个人上传的图片
- `resume/*.pdf` —— 含个人简历

发 issue、PR 或截图前先脱敏：不要贴出 cookie、姓名、联系方式、真实招呼语或其他个人求职信息。CI 的 `no-leak` job 会检查常见敏感路径是否被 Git 跟踪。

如果不小心把登录态、个人资料等敏感内容推到了远端：先撤下内容并清理 Git 历史，再让相关登录会话失效；不要只追加一个“删除文件”的 commit 就当作处理完成。

## 代码风格

- Python `>=3.11`，使用 type hint；变量名、函数名用英文，注释和文档可以用中文。
- 模块顶部 docstring 写 **为什么需要这个文件**；函数 docstring 写调用约定和边界情况，别写空泛的复述。
- 注释解释 **为什么这么写**，不逐行复述代码在做什么。
- 业务路径统一用 `logging.getLogger(__name__)`，不要散落 `print()`。
- 异常处理要么处理完整（log + 兜底返回），要么交给上层，不要写 `except Exception: pass`。
- 不做提高发送频率、绕过风控或平台验证的改动；本项目是个人求职辅助工具，不是高频自动化工具。
- 前端代码在 `tauri-ui/`；与后端交互通过 `src/boss_zhipin/tauri/__init__.py` 的 IPC 合约，改接口时同步更新 `tauri-ui/src/lib/ipc.ts` 和测试。

## 测试要求

- 新增公开函数：至少补 happy-path + 1 个边界 case。
- 修 bug：先补一个能复现问题的测试，再让它通过。
- `src/boss_zhipin/config/`、`audit/`、`utils/retry.py`、`gui/profile_io.py` 等纯逻辑模块应保持充分覆盖。
- 浏览器自动化（`website_oper/finding_jobs.py`、`write_response.py`）的端到端验证靠真实浏览器的 Dry-run，**不要 mock 出一份“通过”的端到端结果**。为隔离逻辑写的单元测试可以做，但不能替代真实运行。
- 前端改动运行 `pnpm --dir tauri-ui test` 和 `pnpm --dir tauri-ui build`。
- 新增或删除核心模块时，同步更新 `.github/workflows/ci.yml` 里的 Smoke import check 列表。

常用命令：

```bash
uv run pytest tests/ -v
pnpm --dir tauri-ui test
pnpm --dir tauri-ui build
```

改浏览器自动化后，按 README 的 CLI 说明准备好 profile 和 `.env`，再在真实浏览器里跑一遍（至少能进入扫描/识别岗位的流程），不要用 mock 结果冒充真实验证：

```bash
DRY_RUN=1 uv run main.py --profile backend-intern
```

## CI 通过条件

PR 合并前，至少保证：

- [ ] `uv run pytest tests/ -v` 全过
- [ ] 前端改动通过 `pnpm --dir tauri-ui test` 和 `pnpm --dir tauri-ui build`
- [ ] Smoke import check 通过（新增核心模块时更新清单）
- [ ] `no-leak` 通过（没有把敏感产物带进来）
- [ ] 改了 `src-tauri/` 时，Rust workflow 的 `cargo check --lib` 通过
- [ ] 改浏览器自动化时，提供真实浏览器的 Dry-run 验证说明

目前 GitHub Actions 的 `CI` 自动跑 Python 测试、Smoke import 和 `no-leak`；`Rust (src-tauri)` 在相关路径改动时跑 `cargo check`。前端测试/构建和正式安装包流程需要按上面的命令本地验证；发版流程见 [README_TECH.md](README_TECH.md) 与 [Release workflow](.github/workflows/release.yml)。

## 跟 AI 协作（Claude / Copilot / Cursor）

允许用 AI 写代码，但是：

1. **代码合并前自己 review 一遍**。AI 经常在边界条件、等待时间、错误处理上写出看似合理但实际不对的代码，不读就 push 等于把 review 工作丢给维护者。
2. **AI 生成的注释/docstring 要瘦身**。“This function does X by calling Y”这类废话不要留。
3. **不要把 AI 写成 commit 的 `Co-Authored-By` trailer** —— 仓库 owner 明确偏好 commit history 由人署名。
4. **不要用 AI 批量生成没有验证过的测试或截图**；提交的测试必须真的能拦住回归。

## 维护者联系

- GitHub issue / PR：日常问题首选；提 issue 时附上复现步骤、系统版本和相关日志（务必脱敏）。
- 涉及登录 cookie、个人资料等敏感信息时，不要公开发在 issue 里。

---

谢谢你愿意花时间帮忙。
