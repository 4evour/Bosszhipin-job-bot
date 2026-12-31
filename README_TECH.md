# 技术说明

面向开发者和想了解实现的人。安装、日常使用与常见问题先看 [README.md](README.md)；如何参与开发见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 技术栈

- **语言与依赖**：Python >= 3.11，使用 `uv` 管理环境和锁文件；运行时核心依赖是 `nodriver`、`PyYAML`、`python-dotenv`。
- **浏览器自动化**：`nodriver` 通过 CDP 启动并控制独立 profile 的 Chrome 或 Edge，不动用户的日常浏览器。
- **桌面界面**：Tauri 2 + PyTauri；前端位于 `tauri-ui/`，使用 React、TypeScript 和 Vite。CLI 与 GUI 共用同一条 Python 主循环。
- **打包**：Windows 用 NSIS，macOS 用 DMG；安装包内嵌 Python 运行环境和依赖，并带 `pytauri` standalone 运行时。构建脚本是 `scripts/build_standalone.ps1` 和 `scripts/build_standalone.sh`。
- **自动化**：GitHub Actions 负责 Python 测试、Rust 检查和正式版发布。

## 运行时流程

1. GUI 或 CLI 加载 profile，并校验运行模式和固定招呼语。
2. `website_oper.browser_choice` 选择可用的浏览器，`website_oper.finding_jobs` 启动受控浏览器并复用专用 profile 的登录态。
3. 用户先在 BOSS 网页里筛选好城市、学历、活跃状态和搜索词；GUI 从当前页面继续读取，CLI 可按 profile 的 `page_filters` 自动点击页面筛选。
4. 主循环逐个读取岗位，`config.filter_rules` 按 `exclude → required → any` 做本地匹配。
5. 命中后按模式处理：`scan` 只记录，`review` 展示岗位与将发送内容，`auto` 按随机等待和上限发送。
6. 发送前，固定招呼语必须通过 `audit.validate_letter` 的长度、中文和黑名单校验；可选发送一张固定图片。
7. 已看、跳过、命中、发送和校验结果分别写入 `logs/*.jsonl`；GUI 通过事件通道展示进度。

当前版本只使用用户填写的固定招呼语和本地规则，不解析简历、不维护向量库，也不调用外部大模型服务。

## 主要目录

```text
main.py                          # CLI 兼容入口（转发到 boss_zhipin.cli）
src/boss_zhipin/
  cli.py                         # CLI 参数、profile 加载与主循环入口
  paths.py                       # 源码 / standalone 数据目录解析
  config/
    profiles.py                  # profile 加载、继承与合并
    filter_rules.py              # 本地规则匹配与中文解释
  website_oper/
    browser_choice.py            # Chrome / Edge 定位与选择
    finding_jobs.py              # 浏览器、登录、岗位抓取与页面操作
    write_response.py            # 主循环、审核、发送、图片与日志
  audit/                         # 固定招呼语校验和审计
  gui/                           # GUI 与后端之间的事件、profile、运行状态
  tauri/                         # PyTauri IPC 与桌面入口
tauri-ui/                        # React 前端
src-tauri/                       # Tauri / PyTauri Rust 外壳与打包配置
scripts/                         # 打包、发布元数据与调试脚本
tests/                           # pytest 单测
docs/wiki/                       # 架构、FAQ、故障排查和 ADR
```

更细的模块边界见 [架构总览](docs/wiki/architecture.md) 和 [ADR 索引](docs/wiki/README.md)。

## 配置与数据

- Profile 是一份 YAML，可通过 `extends` 继承；`profiles/base.yml` 是默认配置，其余文件是不同求职方向的示例。
- GUI 优先加载 `gui-default.yml`；安装版首次启动时数据目录为空，直接填写并保存即可。
- 安装版启动后会把工作目录切到用户应用数据目录：Windows 是 `%APPDATA%\com.longsizhuo.boss-zhipin\`，macOS 是 `~/Library/Application Support/com.longsizhuo.boss-zhipin/`。源码运行使用仓库根目录。
- `.env` 只用于 CLI 和测试，GUI 不读取 `.env`；GUI 的配置以表单和 profile 为准。

## 构建与验证

从源码准备环境并构建前端：

```bash
uv sync
pnpm --dir tauri-ui install --frozen-lockfile
pnpm --dir tauri-ui build
uv run python -m boss_zhipin.tauri
```

日常验证：

```bash
uv run pytest -q
pnpm --dir tauri-ui test
pnpm --dir tauri-ui build
```

需要真实浏览器才能确认的流程（特别是 `website_oper/` 下的改动）不要用 mock 代替端到端验证；请按 README 的 Dry-run 方式在真实浏览器里手动跑一遍并检查日志。

Windows 打包：

```powershell
pwsh -File scripts/build_standalone.ps1
```

macOS 打包（需要 macOS 和对应架构的工具链）：

```bash
bash scripts/build_standalone.sh
```

具体产物路径、前置工具和签名自检见脚本头部注释与 [ADR-005](docs/wiki/adr/005-pytauri-standalone.md)。

## 发布流程

- 推送 `vX.Y.Z` 标签触发 [Release workflow](.github/workflows/release.yml)，分别构建 Windows x64、macOS Apple 芯片和 macOS Intel 三个安装包。
- `scripts/release_metadata.py` 校验三类产物是否恰好各有一个，生成 `SHA256SUMS.txt` 和 draft Release 的 `release-notes.md`。
- 安装包说明固定在 [`.github/release-notes-template.md`](.github/release-notes-template.md)，变更说明由 GitHub 自动生成；模板里的版本、文件名、大小和校验值由脚本填入。
- Draft Release 需要维护者核对后才手动发布；日常使用入口始终是 README 的「我该下载哪个安装包」。

## 进一步阅读

- [README.md](README.md)：安装、使用、常见问题
- [CONTRIBUTING.md](CONTRIBUTING.md)：贡献流程、分支与测试要求
- [docs/wiki/architecture.md](docs/wiki/architecture.md)：架构总览与模块职责
- [CLAUDE.md](CLAUDE.md)：给 AI 协作者的项目约定
