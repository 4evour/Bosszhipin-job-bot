# BOSS 直聘求职助手

[中文](README.md) · [English](README_EN.md) · [下载最新版](https://github.com/4evour/Bosszhipin-job-bot/releases/latest) · [全部 Releases](https://github.com/4evour/Bosszhipin-job-bot/releases)

一个在本机运行的个人 BOSS 直聘求职辅助工具：用独立浏览器打开 BOSS 直聘，按本地规则筛选岗位，再用你自己写好的固定招呼语记录、审核或发送；也可以选择附带一张固定图片。

> **第一次用，只看三步：**
>
> 1. 按你的电脑，从下面的表格下载**对应的一个**安装包；
> 2. 安装后点「打开 BOSS 页面」，扫码登录，并在 BOSS 网页里手动筛选岗位；
> 3. 先选「扫描岗位」试跑，确认命中情况后再考虑发送。
>
> **不需要安装 Python，也不需要下载 Source code。**

0.2 起已移除 LLM 生成招呼语、简历解析、RAG、向量库和 provider 配置，因此不需要任何 AI API key。0.3 起同时提供 Windows 与 macOS 正式安装包。0.6 起支持应用内检查并安装更新。

## 目录

- [我该下载哪个安装包](#我该下载哪个安装包)
- [安装与首次打开](#安装与首次打开)
- [应用内更新](#应用内更新)
- [第一次运行](#第一次运行)
- [运行模式](#运行模式)
- [固定招呼语与图片](#固定招呼语与图片)
- [规则与 Profile](#规则与-profile)
- [数据与日志](#数据与日志)
- [常见问题](#常见问题)
- [从源码运行](#从源码运行)
- [免责声明与致谢](#免责声明与致谢)

## 我该下载哪个安装包

打开 **[最新正式版 Release](https://github.com/4evour/Bosszhipin-job-bot/releases/latest)**，展开 **Assets**，按你的电脑只选一个文件：

| 你的电脑 | 要下载的文件（当前正式版 `v0.6.0`） | 大小（约） | 系统与浏览器要求 |
| --- | --- | ---: | --- |
| Windows 10 / 11，64 位（Intel / AMD） | `BOSS.Zhipin.Helper_0.6.0_x64-setup.exe` | 29 MB | 需要 Google Chrome 或 Microsoft Edge |
| Mac，Apple 芯片（M1 / M2 / M3 / M4…） | `BOSS.Zhipin.Helper_0.6.0_aarch64.dmg` | 52 MB | 需要 Google Chrome 或 Microsoft Edge |
| Mac，Intel 芯片 | `BOSS.Zhipin.Helper_0.6.0_x64.dmg` | 52 MB | macOS 13 Ventura 或更新；需要 Chrome 或 Edge |
| Linux / Android / iOS / Windows ARM | 暂无官方安装包 | — | Linux 可从源码运行 CLI；移动端不支持 |

**当前最新正式版是 `v0.6.0`。** 后续版本沿用同一命名格式，只有版本号会变：

- Windows：`BOSS.Zhipin.Helper_<版本>_x64-setup.exe`
- Mac Apple 芯片：`BOSS.Zhipin.Helper_<版本>_aarch64.dmg`
- Mac Intel：`BOSS.Zhipin.Helper_<版本>_x64.dmg`

`x64` 在 Windows 和 Intel Mac 上都会出现，不要只看这三个字符，要结合文件扩展名区分。Windows 安装包只有 x64，没有 32 位或 ARM 版本。

不确定 Mac 是哪种芯片？点屏幕左上角菜单 →「关于本机」，看「芯片」或「处理器」：Apple M 系列选 `aarch64.dmg`，Intel 选 `x64.dmg`。

### 这些不是安装包

- `Source code (zip)`、`Source code (tar.gz)`：GitHub 自动附带的源码压缩包，下载后不能直接安装。
- `SHA256SUMS.txt`：校验和清单，用于核对下载是否完整，不是安装程序。
- `latest.json` 与各个 `.sig` 文件：应用内更新器使用的版本清单和签名，不需要手动下载安装。
- 旧 Mac 测试版（`v*-mac-preview.*`）：已被正式版取代，只有 Apple 芯片版本，并且曾分为 `-lite.dmg` 与 `-full.dmg`。**不要按旧教程再找 `lite` / `full` 包**；当前正式版不内置 Chromium，Mac 上同样需要先安装 Chrome 或 Edge。

> 日常使用请只取 **Latest** 正式版；Pre-release 仅用于试点测试。安装包文件名和大小可能随后续版本变化，以对应 Release 的 Assets 为准。

## 安装与首次打开

安装包自带 Python 运行环境和依赖，但**不包含浏览器**。开始前请确认电脑已安装 Google Chrome 或 Microsoft Edge；工具不会接管 Safari，也不会使用你日常浏览器的登录状态。

### Windows 10 / 11 x64

1. 下载并双击 `BOSS.Zhipin.Helper_0.6.0_x64-setup.exe`，按提示完成安装（为当前用户安装）。
2. 从开始菜单打开 **BOSS Zhipin Helper**。
3. 如果 Windows SmartScreen 提示「未知发布者」，先确认文件来自本仓库最新 Release，并核对 SHA-256 一致，再选择「更多信息 → 仍要运行」。不要为此关闭 Defender 或 SmartScreen。

### macOS（Apple 芯片 / Intel）

1. 按上面的表格确认芯片，下载对应的 `.dmg`。
2. 打开磁盘映像，把 **BOSS Zhipin Helper** 拖进「应用程序」，再推出磁盘映像。
3. 从「应用程序」启动。当前 macOS 包使用 ad-hoc 签名、未经 Apple 公证，首次打开可能被 Gatekeeper 拦截。先尝试右键应用 →「打开」→ 再点「打开」，或在「系统设置 → 隐私与安全性」中允许打开。
4. 如果仍提示无法验证或已损坏，**在确认下载自本仓库 Release 且 SHA-256 校验一致后**，可只为已安装的这一个应用移除隔离属性：

   ```bash
   xattr -dr com.apple.quarantine "/Applications/BOSS Zhipin Helper.app"
   ```

   然后重新打开。**不要关闭 Gatekeeper 或 SIP**；如果对来源或校验结果有疑虑，请不要安装。
5. Intel 版需要 macOS 13 Ventura 或更新版本。

### 下载后校验（可选）

v0.6.0 的 Release 附带 `SHA256SUMS.txt`，其中列出了三个安装包的 SHA-256。下载后建议与安装包比对：

在下载目录打开 Windows PowerShell：

```powershell
Get-FileHash .\BOSS.Zhipin.Helper_0.6.0_x64-setup.exe -Algorithm SHA256
Get-Content .\SHA256SUMS.txt
```

macOS Terminal（以 Apple 芯片版为例）：

```bash
cd ~/Downloads
shasum -a 256 BOSS.Zhipin.Helper_0.6.0_aarch64.dmg
cat SHA256SUMS.txt
```

两处哈希一致才安装。若版本号已变化，替换命令里的 `0.6.0`；不一致的文件请删除后重新下载。

### 安装版没有示例 profile 是正常的

安装版首次启动时，配置目录里还没有 profile，界面会以默认名称 `gui-default` 让你新建。填好规则和招呼语后点「保存 profile」，或直接点「开始运行」（会先保存当前表单）即可。仓库里的 `profiles/*.yml` 示例主要供源码运行和 CLI 使用。

## 应用内更新

从 `v0.6.0` 开始，安装版自带应用内更新：

1. 页头会显示当前版本号；点「检查更新」即可查询最新正式版。
2. 发现新版本时，界面会显示新版本号、发布日期和本次更新内容（新增功能、修复项等）。
3. 点「立即更新」后会自动下载并校验安装包；Windows 会运行安装器并重启，macOS 会替换应用并重启。更新前建议先停止正在运行的任务。

**旧版本需要最后手动下载一次。** 只有本身包含更新器的版本才能应用内升级。`v0.6.0` 之前的版本（包括 `v0.3.2`）没有更新入口，需要手动下载一次 `v0.6.0` 安装包；装好 `v0.6.0` 之后，后续版本就可以在应用内直接更新。

更新包使用签名校验，且只从本仓库 GitHub Release 获取。如果应用内更新因网络原因失败，可以到 [最新正式版 Release](https://github.com/4evour/Bosszhipin-job-bot/releases/latest) 手动下载安装包覆盖安装；profile、招呼语和浏览器登录态都会保留。

## 第一次运行

1. **打开 BOSS 页面并登录。** 在「浏览器」中保持「自动选择（优先使用系统默认浏览器）」，或手动选择 Edge / Chrome，点「打开 BOSS 页面」。工具会启动一个独立的受控浏览器窗口；首次使用请在该窗口扫码登录。自动选择会优先使用受支持的系统默认浏览器，否则尝试已安装的另一个受支持浏览器。
2. **在 BOSS 网页里手动筛选。** 在受控浏览器中选择城市、学历、活跃状态和搜索词，停留在岗位列表页。GUI 会从你当前停留的页面继续读取，**不会自动点击页面筛选控件，也不会使用 `BOSS_START_URL` 跳转**。
3. **回到工具填写配置。** 填「你的名字」，选择运行模式，按需配置岗位规则、固定招呼语和发送图片。填好后点「保存 profile」，或直接开始运行。
4. **先选「扫描岗位」试跑。** 点「开始运行」，右侧的「运行面板」会显示已读取、已跳过和匹配原因；扫描模式不发送任何消息，也不发送图片。
5. **再进入审核或自动发送。** 「逐条审核」会在每个命中岗位处暂停，展示岗位详情、将发送的招呼语和图片预览，由你点「发送」或「跳过」；「自动发送」会按等待区间和上限发送。建议先用 Dry-run 和少量岗位验证规则。
6. **下次运行。** 选择之前保存的 profile 即可继续；登录状态保存在工具专用浏览器 profile 中，通常在 cookie 失效前不需要重复扫码。Chrome 与 Edge 各自保存一份登录状态。

界面截图来自真实运行状态，姓名已脱敏；不同版本或系统下布局可能略有差异。

[![运行面板：当前岗位、匹配原因、跳过原因和运行日志](docs/images/dashboard-runtime-overview-hires.png)](docs/images/dashboard-runtime-overview-hires.png)

[![页面筛选、固定招呼语与运行日志](docs/images/dashboard-runtime-filters-and-logs-hires.png)](docs/images/dashboard-runtime-filters-and-logs-hires.png)

## 运行模式

| 界面选项 | profile 值 | 行为 | 适合场景 |
| --- | --- | --- | --- |
| 扫描岗位 | `scan` | 只读取、匹配并记录岗位，不发送消息 | 调规则、看岗位质量 |
| 逐条审核 | `review` | 命中后暂停，展示岗位详情和将发送内容，你确认后发送 | 边审核边发送，降低误发 |
| 自动发送 | `auto` | 命中规则后按随机等待节奏发送固定招呼语或图片 | 规则稳定后的小批量运行 |

建议按 **扫描岗位 → 逐条审核 → 自动发送** 的顺序使用；期间可以配合勾选「Dry-run 测试，不真实发送」演练流程。

- `review` 和 `auto` 必须填写固定招呼语；如果选择 `image_only`（只发送图片），固定招呼语可以不填、不校验。
- `auto` 模式还要求至少一个「任一命中关键词」，并按最小/最大等待秒数、单次发送上限和每日发送上限执行。发送图片与招呼语属于同一次触达，同样受这些上限和等待时间约束。
- 「扫描岗位」模式与 Dry-run 不发送图片。
- 建议保持「检测验证码或安全验证后停止」开启。随机等待和发送上限只能降低风险，不能保证账号安全。

## 固定招呼语与图片

### 固定招呼语

- 招呼语完全由你自己填写，位于 GUI 的「固定招呼语」面板，或 profile 的 `greeting_file`（默认 `greetings/default.txt`）；不调用大模型生成。
- 每次发送前都会在本地校验长度区间、是否包含中文、是否命中黑名单（如 `Error`、`As an AI`、代码围栏等）。校验不通过时不会发送，并写入日志。
- 招呼语和 profile 属于个人求职信息，不要提交到公开仓库；仓库只保留示例。

### 发送图片

在 GUI 的「发送图片」面板上传一张固定图片并勾选「启用发送图片」，然后选择发送方式：

| 配置值 | GUI 选项 | 行为 |
| --- | --- | --- |
| `off` | 未启用 | 不发送图片，只发固定招呼语（默认） |
| `with_greeting` | 先发招呼语，再发送图片 | 先发送固定招呼语，成功后紧接着发送图片 |
| `image_only` | 只发送图片，不发送招呼语 | 本次不发送固定招呼语，直接发送图片 |

- 每个 profile 只保存一张图；支持 JPG / PNG / GIF，单张不超过 10 MB。图片保存在本机，发送时通过 BOSS 聊天页面发出，不会上传到其他第三方服务。
- 每个命中岗位最多发送 1 张图；`with_greeting` 下，如果固定招呼语已经发出而图片发送失败，本次运行会停止并报错，不会记为完整成功。
- `image_only` 只表示本工具不发送固定招呼语；点击「立即沟通」时 BOSS 是否会自动带出平台默认招呼语，以实际页面为准。
- 图片消息不等同于 BOSS 附件简历。本工具不解析简历，也不会自动发送附件简历；招聘者要求简历时，请及时手动回复。

## 规则与 Profile

### 本地规则

岗位是否命中由本地规则决定。GUI 的「岗位规则」面板和 profile 的 `filters` 使用同一套配置，判断顺序固定为：**排除 `exclude` → 必需 `required` → 任一 `any`**。

- `exclude`：命中任一关键词就跳过该岗位。
- `required`：所有关键词都命中才继续。
- `any`：至少命中一个关键词才继续。

匹配字段：

- `scope`：`title`（岗位名称）、`description`（岗位正文）、`title_description`（名称 + 正文）、`company`、`boss`、`location`、`all`。
- `match`：`contains`（包含）、`regex`（正则）、`exact`（完全等于）。
- `case_sensitive`：`true` / `false`。

默认建议只匹配岗位名称，避免岗位正文里的页面噪声造成误判。规则命中的岗位才进入审核或发送流程；GUI 会显示通过或跳过的原因。

### 页面筛选

- GUI 不会自动操作 BOSS 页面筛选控件。请先在受控浏览器里手动筛好城市、学历、活跃状态和搜索词，再回到 GUI 开始运行。
- CLI 会按 profile 的 `page_filters` 尝试点击城市、学历等页面控件；默认 `strict: false` 表示失败后记录 warning 并继续，设为 `true` 则页面筛选失败时停止。
- `page_filters.boss_active` 始终按本地规则生效：所选活跃状态中任意一个命中即可；未选择时不按活跃状态过滤。

### Profile 示例

一个 profile 对应一个 YAML 文件，支持用 `extends` 继承。GUI 会优先加载 `gui-default.yml`，不存在时加载列表中的第一个 profile；安装版首次启动时列表为空，直接新建并保存即可。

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
      keywords: [实习]
    any:
      enabled: true
      scope: title
      match: contains
      case_sensitive: false
      keywords: [后端开发, ai]
    exclude:
      enabled: true
      scope: title
      match: contains
      case_sensitive: false
      keywords: [销售, 客服, 培训]

send:
  mode: review
  greeting_file: ./greetings/default.txt
  image_mode: off
  delay_min: 10
  delay_max: 60
  max_sent: 50
  daily_sent_limit: 80
  stop_on_captcha: true
```

仓库内置示例 profile：

| 文件 | 用途 |
| --- | --- |
| `profiles/base.yml` | 默认规则、发送模式、等待时间、日志路径 |
| `profiles/backend-intern.yml` | 后端开发实习 |
| `profiles/ai-intern.yml` | AI 应用 / 大模型实习 |
| `profiles/guangzhou-backend.yml` | 广州后端开发实习 |
| `profiles/shenzhen-ai.yml` | 深圳 AI 应用实习 |

请不要把个人求职条件、个人招呼语或其他本地配置提交到公开仓库。可以在本地新建 profile；越具体的个人配置越应留在本机。

## 数据与日志

安装版会把配置、登录态、图片和日志写入当前用户的应用数据目录：

| 运行方式 | 数据目录 |
| --- | --- |
| Windows 安装版 | `%APPDATA%\com.longsizhuo.boss-zhipin\` |
| macOS 安装版 | `~/Library/Application Support/com.longsizhuo.boss-zhipin/` |
| 从源码运行 | 仓库根目录（源码运行时的默认相对路径） |

数据目录中通常包含：

- `profiles/`：保存的 profile；`gui-default.yml` 是 GUI 默认文件名。
- `greetings/default.txt`：固定招呼语。
- `send_images/<profile>/`：每个 profile 上传的固定图片。
- `chrome_profile/`、`chrome_profile-edge/`：Chrome 与 Edge 各自的专用登录态。
- `logs/`：运行日志。

默认日志文件：

| 文件 | 内容 |
| --- | --- |
| `logs/scan_matches.jsonl` | 扫描命中的岗位 |
| `logs/seen_jobs.jsonl` | 已看过的岗位 |
| `logs/sent_jobs.jsonl` | scan、dry-run 和已发送记录 |
| `logs/skipped_jobs.jsonl` | 跳过原因 |
| `logs/letters.jsonl` | 固定招呼语校验和发送审计 |

`.env` **只供 CLI 和源码运行使用**，GUI 不会读取 `.env`；GUI 的配置以界面表单和保存的 profile 为准。

升级时退出应用后直接安装新版本即可（macOS 用新版应用替换「应用程序」中的旧版）。升级前建议先备份数据目录；更换安装包不会主动删除这个目录。要彻底卸载或重置，请先退出应用、卸载程序，再按需删除上面的数据目录；删除后配置和登录态都会丢失，下次需要重新登录。

## 常见问题

### 我还是不知道该下哪一个文件，怎么办？

按「我该下载哪个安装包」的表格对号入座，只认 `.exe` 或 `.dmg`：Windows 64 位选 `x64-setup.exe`；Mac Apple 芯片选 `aarch64.dmg`；Mac Intel 选 `x64.dmg`。`Source code`、`SHA256SUMS.txt` 和旧 `-lite` / `-full` Mac 测试包都不是当前要下载的安装程序。

### 为什么 Mac 找不到以前教程里的 `lite` / `full` 包？

那是 0.3 之前的 Mac 测试版命名。当前正式版不再分 `lite` / `full`，也不内置 Chromium；Apple 芯片和 Intel 各有一个 DMG，两者都需要电脑已安装 Chrome 或 Edge。请不要再从 Pre-release 里下载旧测试版。

### 安装版打开后没有示例 profile，是坏了吗？

不是。安装版从空白配置开始，直接填写并保存为 `gui-default`（或其他名字）即可；仓库里的示例 profile 主要供源码/CLI 使用。

### macOS 提示「无法验证开发者」或「已损坏」怎么办？

先按「macOS（Apple 芯片 / Intel）」中的右键「打开」或在系统设置中放行。如果仍被拦截，只有在确认来自本仓库 Release 且 SHA-256 校验一致时，才使用 `xattr -dr com.apple.quarantine "/Applications/BOSS Zhipin Helper.app"` 移除隔离属性后重试。不要关闭 Gatekeeper 或 SIP。

### Windows 提示未知发布者怎么办？

先确认安装包来自本仓库 Release 且 SHA-256 一致，再点「更多信息 → 仍要运行」。不要关闭 Defender 或 SmartScreen；校验不一致时不要运行。

### 还需要 Python、uv 或 AI API key 吗？

不需要。安装包已带运行环境和依赖；本项目不调用大模型，也不需要 API key。需要准备的是 Chrome 或 Edge 浏览器。

### 为什么没有 AI 生成招呼语了？

0.2 起项目已移除 LLM 生成招呼语、简历解析、RAG 和 provider 配置，改为固定招呼语、本地规则和可视化审核。招呼语由你填写，系统负责筛选、审核、节流和发送。

### 会不会自动发消息？怎么避免发太快？

默认建议先用「扫描岗位」或勾选 Dry-run。只有「逐条审核」和「自动发送」会发送消息；自动发送会真实点击「立即沟通」。把最小/最大等待秒数设得保守、限制单次/每日发送量，并保持验证码检测开启；发送过快或规则过宽可能触发平台风控。

### 发送图片和发送附件简历是一回事吗？

不是。图片是聊天中的一张图片消息，不会作为 BOSS 附件简历发送。本工具不解析简历，也不自动发送附件简历；招聘者索要简历时请手动回复。

### 发送后跳到聊天页怎么办？

工具会尝试回到岗位列表继续处理；如果 BOSS 弹出「留在此页」，会自动点击并继续。若页面行为变化导致无法返回，可以先停止运行，确认当前页面后再继续。

### 运行出错看不懂怎么办？

新版会把报错显示成「错误码 + 中文标题 + 发生了什么 + 可能原因 + 建议操作」，例如 `[E-SEND-002] 进入聊天页超时`。在运行面板点「复制运行日志」即可拿到完整信息；各错误码的含义见 [错误码与日志阅读指南](docs/wiki/errors.md)。如果仍然无法判断，请把运行时显示的完整错误和页面截图一并发给维护者。

### 支持 Linux、Android、iOS 或 Windows ARM 吗？

官方安装包只有 Windows 10/11 x64、macOS Apple 芯片和 macOS Intel 三种。Linux 可以从源码运行 CLI（使用 Chrome）；Android、iOS 和 Windows ARM 没有官方安装包。

## 从源码运行

只使用安装版的用户不需要这一节。源码方式适合开发者、CLI 高级用户，或需要查看/修改实现的人。

### 环境要求

- Windows、macOS 或 Linux。
- Python >= 3.11 和 [uv](https://docs.astral.sh/uv/)。
- 从源码运行 GUI 还需要 Node.js 与 pnpm（CI 使用 Node 24 / pnpm 10）来构建前端。
- Windows / macOS GUI 需要 Chrome 或 Edge；Linux CLI 使用 Chrome。

### 启动 GUI

```bash
git clone https://github.com/4evour/Bosszhipin-job-bot.git
cd Bosszhipin-job-bot
uv sync
pnpm --dir tauri-ui install --frozen-lockfile
pnpm --dir tauri-ui build
uv run python -m boss_zhipin.tauri
```

首次从克隆的源码启动 GUI 前，需要先构建前端（上面两条 `pnpm` 命令）；直接从旧检出运行而前端目录为空时，窗口无法加载界面。源码运行会读取仓库里的 `profiles/` 示例，数据默认也写在仓库根目录。

### 命令行用法

CLI 保留给高级用户和自动化测试；它使用 profile 和 `.env`，并会按 profile 自动打开起始页、尝试点击页面筛选控件：

```bash
cp .env.example .env
uv run main.py --profile backend-intern
uv run main.py --profile ai-intern
```

内置 profile 见上文「Profile 示例」，也可以直接编辑 `.env`。GUI 不读取 `.env`，优先级以 GUI 保存的 profile 为准。

`.env` 常用字段（完整说明见 [`.env.example`](.env.example)）：

| 字段 | 作用 |
| --- | --- |
| `BOSS_USR_NAME` | 你的名字，用于运行前校验和日志记录 |
| `BOSS_LABEL` | 岗位搜索词 |
| `BOSS_START_URL` | CLI 的 BOSS 起始页 URL |
| `BOSS_FIXED_GREETING` | 固定招呼语 |
| `BOSS_SEND_IMAGE_MODE` / `BOSS_SEND_IMAGE_FILE` | 图片发送方式（`off` / `with_greeting` / `image_only`）与路径；通常由 profile 管理 |
| `BOSS_SCAN_ONLY` / `BOSS_REVIEW_BEFORE_SEND` / `BOSS_AUTO_SEND_FIXED_GREETING` | 三种运行模式的开关（三选一） |
| `DRY_RUN` | 设为 `1` 时只演练，不真实发送 |
| `BOSS_AUTO_TITLE_REQUIRED_TERMS` / `BOSS_AUTO_TITLE_KEYWORDS` | 自动发送的标题必需关键词 / 方向关键词 |
| `BOSS_AUTO_SEND_DELAY_MIN` / `BOSS_AUTO_SEND_DELAY_MAX` | 自动发送的最小 / 最大等待秒数 |
| `BOSS_AUTO_SEND_MAX_SENT` / `BOSS_AUTO_SEND_DAILY_LIMIT` | 单次 / 每日发送上限 |
| `BOSS_STOP_ON_CAPTCHA` | 检测到验证码或安全验证后停止 |
| `BOSS_SCAN_MAX_JOBS` | 扫描岗位上限 |
| `BOSS_CHROME_PROFILE` | 专用 Chrome profile 目录 |
| `SCAN_MATCH_LOG_PATH` / `LETTER_LOG_PATH` 等 | 各类日志路径 |

### 开发验证

```bash
uv run pytest -q
pnpm --dir tauri-ui test
pnpm --dir tauri-ui build
```

更多开发约定见 [CONTRIBUTING.md](CONTRIBUTING.md)、[AGENTS.md](AGENTS.md) 与 [docs/wiki](docs/wiki/README.md)。

### 发布新版（维护者）

- 发版前先读 [AGENTS.md](AGENTS.md) 与 [自动更新设计文档](docs/wiki/designs/auto-update.md)。更新弹窗里的「更新内容」会自动取自上一个稳定 tag 到本次 tag 的提交主题（加上 GitHub 自动生成的变更说明），所以 commit 主题要按“给用户看的更新说明”来写清楚。
- 推送 `vX.Y.Z` 标签（正式 tag 必须打在 `main` 上）会触发 [Release workflow](.github/workflows/release.yml)：构建 Windows x64、Mac Apple 芯片、Mac Intel 三个安装包与 updater 更新包，生成全部 `.sig`、`latest.json` 和 `SHA256SUMS.txt`，并创建 **draft Release**。
- 等 Windows / macOS arm64 / macOS Intel 三个 build job 和 release job 全部成功后，核对 draft Release 里的三个安装包、两个 macOS `*.app.tar.gz`、所有 `.sig`、`latest.json` 和 `SHA256SUMS.txt`，确认无误再 **Publish** 并标记 **Latest**。只停在 draft 不会让用户收到更新。
- Release 正文由固定模板 [`.github/release-notes-template.md`](.github/release-notes-template.md)、提交历史和 GitHub 自动变更说明组成；安装包文件名、大小、校验值由 [`scripts/release_metadata.py`](scripts/release_metadata.py) 填入；缺任一平台更新包或签名会直接失败。更新说明里没有任何提交级条目时，workflow 也会拒绝创建 Release。
- 发布前同步核对本 README / README_EN 中「我该下载哪个安装包」的版本号、文件名与大小，并补 CHANGELOG 最新条目；发布后打开 `https://github.com/4evour/Bosszhipin-job-bot/releases/latest/download/latest.json` 核对 `version`、`notes` 和三平台 URL。
- 更新签名私钥与密码只在 GitHub Secrets（`TAURI_SIGNING_PRIVATE_KEY` / `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`）和本机备份，不提交、不随意轮换；已发布 tag 不移动、不删除、不复用。旧 `v*-mac-preview.*` 标签对应历史 Mac 测试版流程，不要和正式版 `vX.Y.Z` 混用。

## 免责声明与致谢

- 本项目是免费、开源的个人求职辅助工具，按 [MIT 许可证](LICENSE) 提供。
- 使用浏览器自动化访问 BOSS 直聘可能违反其服务条款。是否使用、如何使用，以及由此产生的账号风险或其他后果，均由使用者自行承担。
- 请仅用于个人求职，不要高频群发、骚扰招聘者，或用于任何商业化用途。
- `auto` 模式有账号风控风险。建议先用 `scan` 和 `review`，确认规则稳定后再小批量运行。
- 本工具不绕过验证码或平台安全机制；遇到验证码或安全验证时建议停止并人工处理。
- 本项目最初参考 [`longsizhuo/BossZhiPin_Job_Search`](https://github.com/longsizhuo/BossZhiPin_Job_Search) 的浏览器自动化思路，0.2 起收敛为固定招呼语、本地规则和可视化运行台。感谢原项目及所有开源贡献者。
