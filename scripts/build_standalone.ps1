# Phase D：Windows 上打 standalone .exe / NSIS（macOS .app 的等价物）。
#
# 跟 build_standalone.sh 平行——固化"嵌入式 Python 组装 + 业务包安装 +
# Rust 链接参数 + tauri bundle"整条流程。**不要手工拆步骤跑**：漏掉
# PYO3_PYTHON / RUSTFLAGS 会让 pyo3 自动探测到系统 Python，bundle 后启动
# 直接 LoadLibrary 失败（参考 macOS 同样的坑，见 ADR-005）。
#
# 用法（PowerShell）：
#   .\scripts\build_standalone.ps1
#   $env:BOSS_PYEMBED_REBUILD = '1'; .\scripts\build_standalone.ps1   # 强制重建 pyembed
#   $env:BOSS_UPDATER_ARTIFACTS = '1'; .\scripts\build_standalone.ps1 # 发布构建：生成并签名 updater 产物
#
# 产物：
#   src-tauri\target\bundle-release\boss-zhipin.exe                  （raw exe）
#   src-tauri\target\bundle-release\bundle\nsis\*-setup.exe          （NSIS 安装器）
#   src-tauri\target\bundle-release\bundle\nsis\*-setup.exe.sig      （仅 BOSS_UPDATER_ARTIFACTS=1）
#
# BOSS_UPDATER_ARTIFACTS=1 时会追加 --config src-tauri/tauri.updater.json
# （打开 bundle.createUpdaterArtifacts），并要求 TAURI_SIGNING_PRIVATE_KEY 已设置；
# 默认关闭，本地开发构建不需要 updater 签名密钥。
#
# 前置：
#   - Visual Studio Build Tools（含 "Desktop development with C++" workload）
#   - uv（用于装嵌入式 Python + 业务包）
#   - pnpm（前端构建）
#   - 不需要 install_name_tool / otool：Windows PE 解析 DLL 是同目录优先，
#     bundle 后 python313.dll 跟 boss-zhipin.exe 同级即可

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $RepoRoot

$PyembedDir   = Join-Path $RepoRoot 'src-tauri\pyembed'
$PythonSeries = '3.13'   # 跟 pyproject requires-python 对齐
$EmbedPy      = Join-Path $PyembedDir 'python\python.exe'

# ---------- 0. 前置工具链检查 ----------
# Cargo.lock 在 mac 端用 Cargo >=1.78 生成（lockfile v4），低版本直接
# "lock file version 4 ... does not understand"。在 step 5 才炸太晚——
# 已经花了几十分钟拉 torch 和编前端，这里 fail-fast。
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
    throw "找不到 cargo：请安装 Rust MSVC 工具链与 Visual Studio Build Tools 的 C++ 桌面开发组件"
}
$RustHost = (& rustc -vV | Select-String '^host: ' | Select-Object -First 1).Line
if ($RustHost -ne 'host: x86_64-pc-windows-msvc') {
    throw "Windows x64 安装包需要 x86_64-pc-windows-msvc Rust 工具链与 Visual Studio Build Tools ($RustHost)"
}
$CargoVersionLine = (& cargo --version) 2>$null
if ($LASTEXITCODE -ne 0 -or -not $CargoVersionLine) {
    throw "找不到 cargo——装 Visual Studio Build Tools + rustup 之后重跑"
}
if ($CargoVersionLine -match 'cargo (\d+)\.(\d+)') {
    $major = [int]$Matches[1]; $minor = [int]$Matches[2]
    if ($major -lt 1 -or ($major -eq 1 -and $minor -lt 78)) {
        throw "Cargo $major.$minor 太老（需要 >=1.78 解析 Cargo.lock v4），跑 ``rustup update stable``"
    }
}

# ---------- 1. 嵌入式 Python（python-build-standalone，经 uv 下载） ----------
if ($env:BOSS_PYEMBED_REBUILD -eq '1') {
    if (Test-Path $PyembedDir) {
        Write-Host "==> BOSS_PYEMBED_REBUILD=1，清空 $PyembedDir"
        Remove-Item -Recurse -Force $PyembedDir
    }
}

if (-not (Test-Path $EmbedPy)) {
    Write-Host "==> 下载嵌入式 Python $PythonSeries（python-build-standalone）"
    New-Item -ItemType Directory -Path $PyembedDir -Force | Out-Null
    $DownloadDir = Join-Path $PyembedDir '_download'
    $env:UV_PYTHON_INSTALL_DIR = $DownloadDir
    try {
        uv python install $PythonSeries
        if ($LASTEXITCODE -ne 0) { throw "uv python install 失败（exit $LASTEXITCODE）" }
        # uv 落盘布局随版本变：有时是 cpython-3.13.x-.../python.exe（扁平），
        # 有时 python.exe 嵌在再下一层（cpython-.../install/python.exe）。
        # 别假设 cpython-*/ 根下就是 python.exe（2026-06-09 CI 实测 python.exe
        # 不在 pyembed\python\ 根下，bundle 后续路径全错）。
        # 做法：递归找 python.exe，取**最浅**的那个（venv 模板里的 python.exe
        # 深埋在 Lib\venv\... 下，路径更长会被排到后面），把它所在目录整个
        # 规范成 pyembed\python\，保证 pyembed\python\python.exe 成立。
        $RealPyExe = Get-ChildItem -Path $DownloadDir -Recurse -Filter 'python.exe' -File -ErrorAction SilentlyContinue |
                     Sort-Object { $_.FullName.Length } | Select-Object -First 1
        if (-not $RealPyExe) { throw "下载目录里没找到 python.exe：$DownloadDir" }
        Move-Item -Path $RealPyExe.Directory.FullName -Destination (Join-Path $PyembedDir 'python')
        Remove-Item -Recurse -Force $DownloadDir
    } finally {
        Remove-Item Env:UV_PYTHON_INSTALL_DIR -ErrorAction SilentlyContinue
    }
}

# 规范化之后 $EmbedPy（= pyembed\python\python.exe）必须成立；不成立就把
# 实际目录树打出来便于诊断 uv 布局，而不是丢一个含糊的 "term not recognized"。
if (-not (Test-Path -PathType Leaf $EmbedPy)) {
    Write-Host "==> 预期的 $EmbedPy 不存在，pyembed\python 实际布局（前 40 项）："
    Get-ChildItem -Path (Join-Path $PyembedDir 'python') -Recurse -ErrorAction SilentlyContinue |
        Select-Object -First 40 | ForEach-Object { Write-Host "    $($_.FullName)" }
    throw "嵌入式 python.exe 路径不对：$EmbedPy（见上方实际布局）"
}
$PyVersion = & $EmbedPy --version
if ($LASTEXITCODE -ne 0) { throw "嵌入式 python.exe 跑不起来：$EmbedPy" }
Write-Host "==> 嵌入式 Python: $PyVersion"

# ---------- 2. macOS：libpython install_name 打 @rpath 补丁 ----------
# Windows 不需要。PE 加载器优先在 exe 同目录找 DLL，pyembed 的 python313.dll
# 在 bundle 里跟 boss-zhipin.exe 拷一起就行（见 tauri.bundle.json resources）。

# ---------- 3. 把业务包 + 依赖装进嵌入式环境 ----------
# --break-system-packages：uv 把自己装的 python-build-standalone 标成 PEP 668
# "externally managed"，默认拒绝 pip 写入。本场景就是要往里写，加 flag 放行。
# （macOS 的 .sh 没踩到大概是早期 uv 没强制，新版 uv 两边都会拦。）
Write-Host "==> 安装 boss_zhipin + 依赖到 pyembed"
$env:PYTAURI_STANDALONE = '1'
uv pip install --exact --compile-bytecode --break-system-packages `
    "--python=$EmbedPy" `
    --reinstall-package=bosszhipin-job-bot `
    "$RepoRoot[standalone]"
if ($LASTEXITCODE -ne 0) { throw "uv pip install 失败（exit $LASTEXITCODE）" }

# ---------- 3.5 删掉 pyembed 里的 BUILD 标记文件 ----------
# python-build-standalone 自带一个 8 字节的 BUILD 元数据文件。Windows 文件系统
# 大小写不敏感，tauri-build 的 copy_resources 把它拷到 target\bundle-release\BUILD
# 时正好撞上 cargo 自己的 build\ 目录，fs::copy 往目录上写 → "拒绝访问 (os error 5)"。
# Python 运行时不读这个文件，删掉无副作用。
$BuildMarker = Join-Path $PyembedDir 'python\BUILD'
if (Test-Path -PathType Leaf $BuildMarker) {
    Write-Host "==> 删除 pyembed BUILD 标记文件（避开 cargo build\ 目录大小写冲突）"
    Remove-Item -Force $BuildMarker
}

# ---------- 4. Rust 链接参数 ----------
# PYO3_PYTHON：不设的话 pyo3 自动探测系统 Python → 链到 PATH 上的 python.exe
# 或注册表里的 Python → bundle 后启动 LoadLibrary 拿错版本。
# RUSTFLAGS -L：python313.lib 在 python-build-standalone 的 libs/ 子目录下，
# 给 pyo3 链接期找 import library 用。
$env:PYO3_PYTHON = $EmbedPy
$PythonLibs = Join-Path $PyembedDir 'python\libs'
if (-not (Test-Path $PythonLibs)) {
    throw "$PythonLibs 不存在——python-build-standalone 该带 libs/python313.lib 给 pyo3 链"
}
$env:CARGO_ENCODED_RUSTFLAGS = "-L$([char]31)native=$PythonLibs"

# ---------- 5. 前端 + tauri bundle ----------
Write-Host "==> pnpm install（tauri-ui）"
$TauriUiDir = Join-Path $RepoRoot 'tauri-ui'
$env:TAURI_FRONTEND_PATH = $TauriUiDir
pnpm --dir $TauriUiDir install --frozen-lockfile
if ($LASTEXITCODE -ne 0) { throw "pnpm install 失败（exit $LASTEXITCODE）" }

Write-Host "==> tauri build（bundle-release profile）"
# --config tauri.bundle.json：把 pyembed/python 作为 resources 打进 bundle；
# 必须从 repo root 跑——tauri CLI 只往**子目录**找 src-tauri/tauri.conf.json。
$TauriBin = Join-Path $TauriUiDir 'node_modules\.bin\tauri.cmd'
if (-not (Test-Path $TauriBin)) { throw "tauri CLI 没装：$TauriBin（pnpm install 失败？）" }

# 自动更新默认关闭：只有显式 BOSS_UPDATER_ARTIFACTS=1（CI 的 tag 发布）才
# 追加 --config tauri.updater.json，让 tauri CLI 生成 .sig 并启用
# createUpdaterArtifacts。本地构建没配签名密钥时保持原行为，不会失败。
$UpdaterArtifacts = $env:BOSS_UPDATER_ARTIFACTS -eq '1'
$UpdaterConfig = Join-Path $RepoRoot 'src-tauri\tauri.updater.json'
$TauriArgs = @('build', '--config', (Join-Path $RepoRoot 'src-tauri\tauri.bundle.json'))
if ($UpdaterArtifacts) {
    if (-not (Test-Path -PathType Leaf $UpdaterConfig)) {
        throw "BOSS_UPDATER_ARTIFACTS=1 但找不到 updater 配置：$UpdaterConfig"
    }
    if ([string]::IsNullOrWhiteSpace($env:TAURI_SIGNING_PRIVATE_KEY)) {
        throw "BOSS_UPDATER_ARTIFACTS=1 需要设置 TAURI_SIGNING_PRIVATE_KEY（Tauri updater 签名私钥）"
    }
    Write-Host "==> 启用 updater artifacts（追加 --config $UpdaterConfig）"
    $TauriArgs += @('--config', $UpdaterConfig)
} else {
    Write-Host "==> 未启用 updater artifacts（需要 BOSS_UPDATER_ARTIFACTS=1 才生成 .sig）"
}
$TauriArgs += @('--bundles', 'nsis', '--', '--profile', 'bundle-release')
& $TauriBin @TauriArgs
if ($LASTEXITCODE -ne 0) { throw "tauri build 失败（exit $LASTEXITCODE）" }

# ---------- 6. 产物自检 ----------
$TargetRoot = Join-Path $RepoRoot 'src-tauri\target'
$ExeMatches = Get-ChildItem -Path $TargetRoot -Recurse -Filter 'boss-zhipin.exe' `
    -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -match 'bundle-release' }
if (-not $ExeMatches) { throw "没找到 boss-zhipin.exe 产物——cargo build 没成？" }
$Exe = $ExeMatches[0].FullName
Write-Host "==> raw exe: $Exe"

$NsisDir = Join-Path $TargetRoot 'bundle-release\bundle\nsis'
$Installers = @(Get-ChildItem -LiteralPath $NsisDir -Filter '*-setup.exe' -File -ErrorAction SilentlyContinue)
if (-not $Installers) { throw "未生成可分发的 NSIS 安装器：$NsisDir" }
foreach ($Installer in $Installers) {
    Write-Host "[OK] 安装器：$($Installer.FullName)"
}
if ($UpdaterArtifacts) {
    # updater 签名是 latest.json 的必填项：安装器缺 .sig 就直接失败，别等
    # release job 生成清单时才发现无法自动更新。
    foreach ($Installer in $Installers) {
        $Signature = "$($Installer.FullName).sig"
        if (-not (Test-Path -LiteralPath $Signature -PathType Leaf)) {
            throw "已启用 updater artifacts，但安装器缺少签名：$Signature"
        }
        if ((Get-Item -LiteralPath $Signature).Length -eq 0) {
            throw "更新签名为空：$Signature"
        }
        Write-Host "[OK] 更新签名：$Signature"
    }
}
