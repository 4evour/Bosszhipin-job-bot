# BOSS 直聘助手 {{VERSION}}

## 安装包

按你的电脑选择**一个**文件下载：

| 平台 | 要下载的文件 | 大小 |
| --- | --- | ---: |
{{INSTALL_ROWS}}

- 安装包自带 Python 运行环境和依赖，不需要单独安装 Python。
- Windows 和 macOS 都需要先安装 Google Chrome 或 Microsoft Edge；本版本不内置浏览器。
- `Source code (zip)` / `Source code (tar.gz)` 是源码，不是安装包；`SHA256SUMS.txt` 是校验清单，不是安装包。
- 旧 Mac 测试版不再区分 `lite` / `full`：Apple 芯片选 `aarch64.dmg`，Intel 选 `x64.dmg`。
- 完整安装步骤、macOS 首次打开的 Gatekeeper 处理、校验方法和常见问题，见 [README 安装说明](https://github.com/4evour/Bosszhipin-job-bot/blob/main/README.md#安装与首次打开)。

### SHA-256 校验值

附件 `SHA256SUMS.txt` 与下面的值一致：

```text
{{CHECKSUMS}}
```

---

{{CHANGES}}
