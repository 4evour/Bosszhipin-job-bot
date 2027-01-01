# 应用内更新（Tauri Updater）

从 v0.6.0 起，安装版可以在应用内检查、下载、校验并安装新版本，并在更新弹窗里展示本次更新内容。

## 关键限制：旧版本必须最后手动升级一次

只有已经包含更新器的版本才能应用内升级。当前公开发布的 v0.3.2 及更早版本没有更新入口，用户需要手动下载一次 v0.6.0 安装包。装好 v0.6.0 之后，后续版本才能点击「检查更新」直接升级。

这一点无法由代码绕过：旧版本里不存在执行更新的代码。README 已明确说明。

## 组件

- **Rust 插件**：`src-tauri/Cargo.toml` 的 `pytauri` 打开 `plugin-updater` 与 `plugin-process` feature；`src/boss_zhipin/tauri/__init__.py` 在构建 Tauri app 时通过 `EXT_MOD.pytauri_plugins` 注册 updater 和 process 插件（wheel / standalone 两种模式共用）。
- **Tauri 配置**：`src-tauri/tauri.conf.json`（standalone）与 `src/boss_zhipin/tauri/Tauri.toml`（wheel）的 `plugins.updater` 保存相同的公钥、更新端点和 Windows 安装模式；两者权限都包含 `updater:default` 与 `process:default`。
- **更新端点**：`https://github.com/4evour/Bosszhipin-job-bot/releases/latest/download/latest.json`。GitHub 的 `latest` 只解析**已发布**且非 prerelease 的 Release，草稿或 prerelease 不会触发更新。
- **清单生成**：`scripts/release_metadata.py` 在发布 job 中扫描三平台产物与 `.sig`，生成 `latest.json`。Windows 对应 `windows-x86_64`（NSIS 安装器），macOS 对应 `darwin-aarch64` / `darwin-x86_64`（`*.app.tar.gz`）。缺少任一签名都会让发布失败。
- **macOS 双架构命名**：Tauri 默认把两个 macOS 架构的更新包都叫 `<ProductName>.app.tar.gz`，直接上传会互相覆盖。`build_standalone.sh` 会重命名为 `<ProductName>_<version>_<arch>.app.tar.gz`（`.sig` 同步改名）；`release_metadata.py` 也会在跨平台资产名重复时直接失败。
- **签名**：私钥只放在 GitHub Secrets（`TAURI_SIGNING_PRIVATE_KEY`、`TAURI_SIGNING_PRIVATE_KEY_PASSWORD`），公钥写在应用配置里。应用下载更新包后先做 minisign 验签，再安装。
- **前端**：`get_app_info` 返回当前版本和 `standalone`；仅安装版显示版本号、更新入口与更新弹窗。更新内容来自 `latest.json` 的 `notes`：release job 会合并「上一个稳定 tag 到当前 tag 的提交列表」和 GitHub 自动生成的变更说明（含 Full Changelog 链接）；直接推到 main 的提交也能出现在更新弹窗里。

## 更新说明来源与发版规范

- 更新弹窗的「更新内容」不是手工维护的：release job 用 `git log --no-merges` 列出上一个稳定
  tag 到当前 tag 的提交主题，再拼接 GitHub generate-notes 的变更说明，写入 `latest.json` 的
  `notes`。因此 **commit 主题就是用户看到的更新说明**，写 commit 时就要写清楚改了什么。
- release workflow 在生成更新说明后会检查至少存在一条 `* ...` 提交级条目；没有就直接失败，
  避免发出版本却没有可展示的更新内容。
- 稳定 tag、必须 Publish 为 Latest、签名密钥与 tag 不可变等完整强制规则见
  [AGENTS.md](../../../AGENTS.md)。发版前按该文件执行。

## 发布步骤

1. 确认 GitHub 仓库 Secrets 中已有 `TAURI_SIGNING_PRIVATE_KEY` 和 `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`。
2. 推送 `vX.Y.Z` tag。release workflow 会通过 `scripts/set_version.py` 统一注入版本，并以 `BOSS_UPDATER_ARTIFACTS=1` 启用 updater 产物签名。
3. 等 Windows / macOS arm64 / macOS x64 三个 build job 和 release job 成功。release job 会创建 **draft** Release，包含三个安装包、`.app.tar.gz`、`.sig`、`latest.json`、`SHA256SUMS.txt`。
4. 在 GitHub 上检查并 **Publish** 该 draft Release。发布之前 `releases/latest/download/latest.json` 返回 404，客户端「检查更新」会报网络错误。
5. 发布后打开 `https://github.com/4evour/Bosszhipin-job-bot/releases/latest/download/latest.json`，确认 version 与 `platforms` 三平台 URL 正确。

> 正式更新请使用稳定 tag（`vX.Y.Z`）。`-rc` 等预发布 tag 仅用于构建预检：`scripts/set_version.py` 为了 MSI 兼容会把 `tauri.conf.json` 的版本写成去掉预发布段的纯数字核，而 `latest.json` 的 version 来自完整 tag，两者可能不一致，更新器会把预发布版判成不比当前版本新。

## 签名密钥备份

更新签名私钥位于维护者本机 `%USERPROFILE%\.tauri\boss-zhipin-updater.key`，密码位于同目录的 `boss-zhipin-updater.password`。签名密钥和密码必须离线备份并保密；丢失后无法再为已有用户签发可验证的更新，只能让所有用户手动重装。

轮换公钥意味着旧版本内置的旧公钥无法验证新签名，因此轮换前需要评估所有在网版本。

## 验证与注意

- Windows：NSIS 更新使用 `passive` 模式（`/P /UPDATE /R`），安装完成后自动重启应用；更新过程中应用会退出。
- macOS：更新包是 `*.app.tar.gz`，安装后需调用 process 插件的 `relaunch()` 重启。当前 macOS 构建使用 ad-hoc 签名、未公证；自动化更新尚未在真机 Mac 上完成端到端验证，发布后应安排一次人工升级测试。
- 应用内更新只在 standalone 安装版显示；`uv run python -m boss_zhipin.tauri` 等源码 / wheel 模式不会提示更新。
- 手动检查无更新时显示「已是最新版本」；检查失败显示可重试错误；下载中断或安装失败不会破坏当前版本。
