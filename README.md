# Bosszhipin Job Bot

[中文](README.md) · [English](README_EN.md)

面向个人求职的 BOSS 直聘岗位筛选与固定招呼语沟通工具。0.2 版本开始，GUI 是主入口；CLI 保留给技术用户和自动化测试。

建议先在 BOSS 网页端手动筛选城市、学历、活跃状态等条件，再开始处理岗位。BOSS 网页端的推荐流和 App 端并不完全一致，直接使用默认推荐可能会出现岗位相关性不足的情况。

目前还没有自动发送附件简历的功能。招聘者要求简历时，请及时手动回复。如果需要在招呼语后附带一张固定图片（或只发送图片），可以使用下面的「发送图片」功能；图片消息不等同于 BOSS 的附件简历。

本项目主要做这些事：

- 打开 BOSS、复用独立 Chrome profile 登录态。
- 按本地关键词规则筛选岗位。
- 使用你自己填写的固定招呼语，在 `scan` / `review` / `auto` 模式下记录、审核或发送。
- 可选地附带一张固定图片：先发招呼语再发图，或只发图片。

本项目不再提供 LLM 生成招呼语、简历解析、RAG、向量库或 provider 配置。你不需要配置任何 AI API key。

> 本仓库最初参考 [`longsizhuo/BossZhiPin_Job_Search`](https://github.com/longsizhuo/BossZhiPin_Job_Search) 的浏览器自动化思路，但 0.2 已收敛为自己的固定招呼语和本地规则工作流。
> 源项目的一些问题在该项目上面也得到了解决

## 界面预览

界面基于真实运行状态展示，姓名已脱敏。点击图片可查看原始尺寸。

[![运行面板与岗位处理状态](docs/images/dashboard-runtime-overview-hires.png)](docs/images/dashboard-runtime-overview-hires.png)

[![页面筛选、固定招呼语与运行日志](docs/images/dashboard-runtime-filters-and-logs-hires.png)](docs/images/dashboard-runtime-filters-and-logs-hires.png)

## 免责声明

- 本项目是免费、开源的个人求职辅助工具，按 [MIT 许可证](LICENSE) 提供。
- 使用浏览器自动化访问 BOSS 直聘可能违反其服务条款。是否使用、如何使用，以及由此产生的账号风险或其他后果，均由使用者自行承担。
- 请仅用于个人求职，不要高频群发、骚扰招聘者，或用于任何商业化用途。
- `auto` 模式有账号风控风险。建议先用 `scan` 和 `review`，确认规则稳定后再小批量运行。

## 快速开始

### Windows 安装包（64 位）

在 [GitHub Releases](https://github.com/4evour/Bosszhipin-job-bot/releases/latest) 下载 `BOSS-Zhipin-Helper-*-x64-setup.exe` 并双击安装，再从开始菜单打开 **BOSS Zhipin Helper**。安装包已包含运行环境，不需要单独安装 Python。

1. 点击「打开 BOSS 页面」。自动选择优先使用受支持的系统默认浏览器，其次尝试 Edge，再尝试 Chrome。也可以手动选择。
2. 在工具打开的窗口扫码登录，再到网页选择城市和岗位。两个浏览器分别保存登录状态。
3. 回到工具，选择「扫描岗位」并点击「开始运行」。该模式只记录匹配岗位。

### Mac 测试版（Apple 芯片 / Intel）

在 [GitHub Releases](https://github.com/4evour/Bosszhipin-job-bot/releases) 找到标为 **Pre-release** 的 Mac 测试版，按「关于本机」里的芯片/处理器选择对应安装包：

- **Apple 芯片（M 系列）**：下载文件名含 `macOS-arm64` 的 `.dmg`。
- **Intel 芯片**：下载文件名含 `macOS-x64` 的 `.dmg`；需要 macOS 13（Ventura）或更新版本。

每个架构都有两个 `.dmg`，只需选一个：

- **`-lite.dmg`（轻量版）**：适合已经装了 Chrome 或 Edge 的用户。
- **`-full.dmg`（内置浏览器版）**：如果电脑只有 Safari，工具可启动自带的 Chromium，无需另外安装浏览器。已有 Chrome 或 Edge 时优先复用，不改变系统默认浏览器。

打开磁盘映像，把 **BOSS Zhipin Helper** 拖到「应用程序」。测试版未经过 Apple 公证，macOS 可能阻止首次打开；请勿关闭系统安全保护。测试版不会控制 Safari。

### 从源码运行

#### 环境要求

- Python >= 3.11
- Windows 和 macOS 界面支持 Edge 和 Chrome；命令行和 Linux 使用 Chrome
- Intel Mac 需要 macOS 13（Ventura）或更新版本
- [uv](https://docs.astral.sh/uv/)
- Windows / macOS / Linux

#### 安装

```bash
git clone https://github.com/4evour/Bosszhipin-job-bot.git
cd Bosszhipin-job-bot
uv sync
cp .env.example .env
```

#### 启动 GUI

```bash
uv run python -m boss_zhipin.tauri
```

GUI 中配置：

- 运行模式：`scan`、`review`、`auto`
- 岗位搜索词和本地筛选规则
- BOSS 起始页 URL（仅 CLI 自动启动时使用；GUI 运行时复用当前浏览器页面）
- 可选的必须包含关键词，留空表示不限制
- 方向关键词，默认 `后端开发,ai`
- 固定招呼语
- 发送图片（可选：上传一张固定图片，选择「先发招呼语，再发送图片」或「只发送图片」）
- 随机等待秒数、单次发送上限、每日发送上限
- 是否 dry-run、是否遇验证码停止

GUI 的正确流程是：先点击“打开手动浏览器”，在 BOSS 页面完成登录和网页筛选，再回到 GUI 点击“开始”。GUI 会复用当前受控浏览器页面，不会自动根据 `BOSS_START_URL` 跳转，也不会自动点击 profile 中的城市、学历等页面筛选控件。

源码运行时，Chrome 使用独立的 `./chrome_profile/`，Edge 使用 `./chrome_profile-edge/`。安装版将这些资料保存在当前 Windows 用户的应用数据目录。

## 运行模式

| 模式 | 行为 | 适合场景 |
|---|---|---|
| `scan` | 只扫描和记录命中岗位，不发送 | 调规则、看岗位质量 |
| `review` | 命中后展示岗位详情和招呼语，你确认后发送 | 边审核边发送，降低误发 |
| `auto` | 命中后按随机等待节奏发送固定招呼语 | 规则稳定后的小批量运行 |

建议顺序：

1. 先用 `scan`，确认岗位命中是否符合预期。
2. 再用 `review`，逐条确认发送。
3. 最后才用 `auto`，并设置保守的随机等待和发送上限。

## CLI 用法

CLI 保留给高级用户和测试。推荐使用 profile：

```bash
# 后端开发实习
uv run main.py --profile backend-intern

# AI 应用 / 大模型实习
uv run main.py --profile ai-intern
```

CLI 会按 profile 的 `search` 和 `page_filters` 配置自动打开起始页并尝试点击 BOSS 页面筛选；GUI 则使用上面介绍的“手动筛选当前页面”流程。

内置 profile：

| 文件 | 作用 |
|---|---|
| `profiles/base.yml` | 默认规则、发送模式、随机等待、日志路径 |
| `profiles/backend-intern.yml` | 后端开发实习 |
| `profiles/ai-intern.yml` | AI 应用 / 大模型实习 |
| `profiles/guangzhou-backend.yml` | 广州后端开发实习 |
| `profiles/shenzhen-ai.yml` | 深圳 AI 应用实习 |

profile 支持继承。例如 `backend-intern.yml` 只写和 `base.yml` 不同的部分。

请不要把个人求职条件、个人招呼语或其他本地配置提交到仓库。个人 profile 可以放在 `profiles/` 下使用，但应加入 `.gitignore`；仓库只提交不包含个人信息的示例配置。
GUI 会优先加载 `gui-default.yml`；如果该文件不存在，则加载 profile 列表中的第一个文件。首次使用前请确认当前选中的 profile 和筛选条件。

## Profile 配置

示例：

```yaml
extends: base.yml

search:
  query: 后端开发实习

filters:
  title:
    required:
      enabled: true
      scope: title
      match: contains
      case_sensitive: false
      keywords:
        - 实习

    any:
      enabled: true
      scope: title
      match: contains
      case_sensitive: false
      keywords:
        - 后端开发
        - ai

send:
  mode: review
  greeting_file: ./greetings/default.txt
  delay_min: 10
  delay_max: 60
  max_sent: 50
  daily_sent_limit: 80
  stop_on_captcha: true
```

`filters` 支持：

| 字段 | 可选值 |
|---|---|
| `scope` | `title` / `description` / `title_description` / `company` / `boss` / `location` / `all` |
| `match` | `contains` / `regex` / `exact` |
| `case_sensitive` | `true` / `false` |

匹配顺序固定为 `exclude -> required -> any`。默认建议只匹配 `title`，避免岗位详情里的页面噪声影响判断。

## 发送图片

GUI 的「发送图片」面板位于「固定招呼语」和「发送策略」之间。上传一张固定图片并勾选「启用发送图片」后，可以选择：

- **先发招呼语，再发送图片**：先按原流程发送固定招呼语，成功后紧接着发送这张图片；
- **只发送图片，不发送招呼语**：不发送固定招呼语，直接发送这张图片（此时固定招呼语不校验、可以为空）。

也可以直接在 profile 的 `send` 中配置：

```yaml
send:
  mode: review
  greeting_file: ./greetings/default.txt
  image_mode: with_greeting   # off | with_greeting | image_only
  image_file: ./send_images/gui-default/resume.png
```

- `image_mode: off`（默认）保持原有行为；`with_greeting` 会先发固定招呼语，再发图片；`image_only` 只发图片。
- GUI 上传的图片保存在 `./send_images/<profile>/`（已加入 `.gitignore`），profile 里保存本机路径（CLI 手工填写时也支持相对路径）；每个 profile 只保留一张图。
- 支持 JPG / PNG / GIF，单张不超过 10 MB；一张图随一次岗位触达发送，仍受单次/每日发送上限和随机等待约束。
- 扫描模式和 Dry-run 不发送图片；逐条审核模式会在确认卡片里显示将发送的图片预览。
- 图片通过 BOSS 网页聊天的图片入口发送。如果固定招呼语已经发出而图片发送失败，本次运行会停止并报错，不会记为完整成功。
- 「只发送图片」只表示本工具不发送固定招呼语；BOSS 在点击「立即沟通」时是否自动带出平台默认招呼语，属于平台行为，需要以实际页面为准。

## 页面筛选

profile 中可以配置 BOSS 页面筛选：

```yaml
page_filters:
  strict: false
  city:
    enabled: true
    values: [广州, 深圳]
  education:
    enabled: true
    values: [本科]
  boss_active:
    enabled: true
    values: [刚刚活跃, 今日活跃]
```

页面筛选只是减少噪声，本地 `filters` 才是最终兜底。默认 `strict: false`，页面控件点不上时只记录 warning 并继续；如果你希望页面筛选失败就停止，改成 `strict: true`。

上面的自动点击行为仅适用于 CLI。GUI 使用当前浏览器页面，因此请在 BOSS 网页端手动完成页面筛选；`boss_active` 配置仍会作为本地岗位规则参与判断。

## `.env` 字段速查

完整模板见 [`.env.example`](.env.example)。常用字段：

`.env` 主要用于 CLI。GUI 不会自动读取 `.env`，GUI 的运行配置以界面表单和保存的 profile 为准。

| 字段 | 作用 |
|---|---|
| `BOSS_USR_NAME` | 你的名字，用于运行前校验和记录 |
| `BOSS_LABEL` | 岗位搜索词 |
| `BOSS_START_URL` | CLI 的 BOSS 起始页 URL，可粘贴你手动筛好的搜索页；GUI 使用当前浏览器页面 |
| `BOSS_FIXED_GREETING` | 固定招呼语 |
| `BOSS_SEND_IMAGE_MODE` | `off` / `with_greeting` / `image_only`（通常由 profile 写入） |
| `BOSS_SEND_IMAGE_FILE` | 发送图片路径（通常由 profile 写入） |
| `BOSS_SCAN_ONLY` | `1` 表示扫描模式 |
| `BOSS_REVIEW_BEFORE_SEND` | `1` 表示逐条审核 |
| `BOSS_AUTO_SEND_FIXED_GREETING` | `1` 表示自动发送固定招呼语 |
| `BOSS_AUTO_TITLE_REQUIRED_TERMS` | 自动发送标题必需关键词 |
| `BOSS_AUTO_TITLE_KEYWORDS` | 自动发送标题方向关键词 |
| `BOSS_AUTO_SEND_DELAY_MIN` | 自动发送最小等待秒数 |
| `BOSS_AUTO_SEND_DELAY_MAX` | 自动发送最大等待秒数 |
| `BOSS_AUTO_SEND_MAX_SENT` | 单次运行发送上限 |
| `BOSS_AUTO_SEND_DAILY_LIMIT` | 每日发送上限 |
| `BOSS_STOP_ON_CAPTCHA` | 检测验证码或安全验证后停止 |
| `BOSS_SCAN_MAX_JOBS` | 扫描岗位上限 |
| `BOSS_CHROME_PROFILE` | Chrome profile 目录 |

`BOSS_CHROME_PROFILE`、`SCAN_MATCH_LOG_PATH` 和 `LETTER_LOG_PATH` 属于启动时读取的路径配置。CLI 如需自定义这些路径，建议在启动命令前设置进程环境变量；GUI 的运行配置以界面表单和 profile 为准。

如果 CLI 打开后总是本地城市，可以先在浏览器里手动选城市和岗位，再把最终 URL 填到 `BOSS_START_URL`。GUI 请点击“打开手动浏览器”，然后直接在 BOSS 页面完成导航和筛选。

## 日志

默认日志文件：

| 文件 | 内容 |
|---|---|
| `logs/scan_matches.jsonl` | 扫描命中的岗位 |
| `logs/seen_jobs.jsonl` | 已看过的岗位 key |
| `logs/sent_jobs.jsonl` | scan / dry-run / 已发送记录 |
| `logs/skipped_jobs.jsonl` | 跳过原因 |
| `logs/letters.jsonl` | 固定招呼语校验和发送审计 |

## 常见问题

### 我不想自动发送，怎么测试？

GUI 勾选 `Dry-run 测试，不真实发送`，或在 `.env` 设置：

```bash
DRY_RUN=1
```

### 为什么没有 AI 生成招呼语？

0.2 的目标是可控、可解释、可复用。招呼语由用户自己填写，系统只负责筛选、审核、节流和发送。

### 怎么避免发送太快？

设置：

```bash
BOSS_AUTO_SEND_DELAY_MIN=10
BOSS_AUTO_SEND_DELAY_MAX=60
BOSS_AUTO_SEND_MAX_SENT=50
BOSS_AUTO_SEND_DAILY_LIMIT=80
```

`auto` 模式每次发送后会在最小值和最大值之间随机等待。

`delay_min`、`delay_max`、`max_sent` 和 `daily_sent_limit` 主要用于 `auto` 模式；`scan` 模式的扫描数量由 `BOSS_SCAN_MAX_JOBS` 控制。`scan` 不需要填写固定招呼语，`review` 和 `auto` 才会校验招呼语；如果选择 `image_mode: image_only`，固定招呼语同样不需要。

### 发送后跳到聊天页怎么办？

当前流程会在发送后尝试回到岗位列表；如果 BOSS 弹出“留在此页”，会自动点击并继续处理下一条。

## 项目结构

```text
.
├── main.py
├── profiles/
├── greetings/
├── tauri-ui/
├── src-tauri/
├── src/boss_zhipin/
│   ├── cli.py
│   ├── config/
│   ├── website_oper/
│   ├── gui/
│   ├── audit/
│   └── tauri/
└── tests/
```

## 开发验证

```bash
uv run pytest -q
pnpm --dir tauri-ui test
pnpm --dir tauri-ui build
```

## 致谢

感谢原参考项目和所有开源贡献者。本仓库从 0.2 开始专注于固定招呼语、本地规则和可视化运行台。
