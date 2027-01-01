# BOSS Zhipin Helper

[中文](README.md) · [English](README_EN.md) · [Download latest](https://github.com/4evour/Bosszhipin-job-bot/releases/latest) · [All releases](https://github.com/4evour/Bosszhipin-job-bot/releases)

A local, personal job-search helper for BOSS Zhipin. It opens BOSS Zhipin in a dedicated browser, filters jobs with your own local rules, and logs, reviews, or sends your own fixed greeting through `scan`, `review`, and `auto` modes. You may optionally attach one fixed image.

> **First time? Just three steps:**
>
> 1. Use the table below to download the **one** installer that matches your computer.
> 2. Install it, click **Open BOSS page**, sign in by QR code, and filter jobs manually on the BOSS website.
> 3. Start with **Scan Jobs** and check the matches before sending anything.
>
> **You do not need Python, and you do not need to download the Source code.**

Since version 0.2, LLM-generated greetings, resume parsing, RAG, vector stores, and provider settings have been removed; no AI API key is required. Version 0.3 introduced official installers for both Windows and macOS. Version 0.6 adds in-app update checks and installation.

## Contents

- [Which installer should I download?](#which-installer-should-i-download)
- [Install and first launch](#install-and-first-launch)
- [In-app updates](#in-app-updates)
- [Your first run](#your-first-run)
- [Run modes](#run-modes)
- [Fixed greeting and image](#fixed-greeting-and-image)
- [Rules and profiles](#rules-and-profiles)
- [Data and logs](#data-and-logs)
- [FAQ](#faq)
- [Run from source](#run-from-source)
- [Disclaimer and acknowledgements](#disclaimer-and-acknowledgements)

## Which installer should I download?

Open the **[latest stable release](https://github.com/4evour/Bosszhipin-job-bot/releases/latest)**, expand **Assets**, and download only the file that matches your computer:

| Your computer | File to download (current stable `v0.6.1`) | Size (approx.) | System and browser requirements |
| --- | --- | ---: | --- |
| Windows 10 / 11, 64-bit (Intel / AMD) | `BOSS.Zhipin.Helper_0.6.1_x64-setup.exe` | 29 MB | Google Chrome or Microsoft Edge required |
| Mac with Apple silicon (M1 / M2 / M3 / M4…) | `BOSS.Zhipin.Helper_0.6.1_aarch64.dmg` | 52 MB | Google Chrome or Microsoft Edge required |
| Mac with Intel chip | `BOSS.Zhipin.Helper_0.6.1_x64.dmg` | 52 MB | macOS 13 Ventura or later; Chrome or Edge required |
| Linux / Android / iOS / Windows on ARM | No official installer | — | Linux can run the CLI from source; mobile is not supported |

**The current stable release is `v0.6.1`.** Future versions keep the same filename patterns; only the version number changes:

- Windows: `BOSS.Zhipin.Helper_<version>_x64-setup.exe`
- Mac with Apple silicon: `BOSS.Zhipin.Helper_<version>_aarch64.dmg`
- Mac with Intel chip: `BOSS.Zhipin.Helper_<version>_x64.dmg`

`x64` appears for both Windows and Intel Macs, so always check the extension as well. The Windows installer is x64 only; there is no 32-bit or ARM build.

Not sure which Mac chip you have? Open the Apple menu in the top-left corner → **About This Mac** and check **Chip** or **Processor**: choose `aarch64.dmg` for Apple M-series, or `x64.dmg` for Intel.

### These are not installers

- `Source code (zip)` and `Source code (tar.gz)` are GitHub's source archives. They are not installable applications.
- `SHA256SUMS.txt` is a checksum manifest for verifying downloads. It is not an installer.
- `latest.json` and the `.sig` files are updater metadata and signatures. You do not need to download them manually.
- Old Mac previews (`v*-mac-preview.*`) are superseded by the stable release. They were Apple-silicon-only and used `-lite.dmg` and `-full.dmg` variants. **Do not look for `lite` or `full` packages from old instructions.** The current stable release does not bundle Chromium, so Mac users also need Chrome or Edge installed.

> For normal use, download only a **Latest** stable release. Pre-releases are for testing. Exact filenames and sizes may change in later versions; always match them against the Assets of the corresponding release.

## Install and first launch

The installers include the Python runtime and dependencies, but **no browser**. Before starting, make sure Chrome or Edge is installed. The tool does not control Safari and does not use your everyday browser profile.

### Windows 10 / 11 x64

1. Download and run `BOSS.Zhipin.Helper_0.6.1_x64-setup.exe`. Follow the installer prompts; it installs for the current user.
2. Launch **BOSS Zhipin Helper** from the Start menu.
3. If Windows SmartScreen says the publisher is unknown, first confirm the file came from this repository's latest release and that its SHA-256 matches `SHA256SUMS.txt`, then choose **More info → Run anyway**. Do not turn off Defender or SmartScreen for this.

### macOS (Apple silicon / Intel)

1. Confirm your chip using the table above and download the matching `.dmg`.
2. Open the disk image, drag **BOSS Zhipin Helper** into Applications, then eject the disk image.
3. Launch it from Applications. The macOS build is ad-hoc signed and not notarized by Apple, so Gatekeeper may block the first launch. Try right-clicking the app → **Open** → **Open**, or allow it in **System Settings → Privacy & Security**.
4. If macOS still says the app cannot be verified or is damaged, **only after confirming it came from this repository's release and the SHA-256 matches**, remove the quarantine attribute from this installed copy:

   ```bash
   xattr -dr com.apple.quarantine "/Applications/BOSS Zhipin Helper.app"
   ```

   Then open the app again. **Do not disable Gatekeeper or SIP.** If you have any doubt about the source or checksum, do not install it.
5. The Intel build requires macOS 13 Ventura or later.

### Verify the download (optional)

The v0.6.1 release includes `SHA256SUMS.txt` with SHA-256 hashes for all three installers. After downloading, compare its values with the file you downloaded.

In the download folder, open Windows PowerShell:

```powershell
Get-FileHash .\BOSS.Zhipin.Helper_0.6.1_x64-setup.exe -Algorithm SHA256
Get-Content .\SHA256SUMS.txt
```

macOS Terminal (Apple-silicon example):

```bash
cd ~/Downloads
shasum -a 256 BOSS.Zhipin.Helper_0.6.1_aarch64.dmg
cat SHA256SUMS.txt
```

Install only when the hashes match. If the version number has changed, replace `0.6.1` in the command; delete and re-download any file whose hash does not match.

### The installed app starts without sample profiles

On first launch, the installed app has no profiles in its data directory and offers the default name `gui-default`. Fill in your rules and greeting, then click **Save profile** (or click **Start**, which saves the current form first). The sample `profiles/*.yml` files in this repository are mainly for running from source and for the CLI.

## In-app updates

Starting with `v0.6.0`, the installed app can update itself:

1. The header shows the current version. Click **Check for updates** to query the latest stable release.
2. When a new version is available, the dialog shows its version, release date, and what changed (new features and fixes).
3. Click **Update now** to download and verify the package. Windows runs the installer and restarts the app; macOS replaces the app and restarts it. Stop any running task before updating.

**Older versions need one final manual download.** Only builds that already contain the updater can update in-app. Versions before `v0.6.0` (including `v0.3.2`) have no update entry point, so install `v0.6.0` manually once. After that, future releases can be installed from inside the app.

Updates are signature-verified and come only from this repository's GitHub Releases. If an in-app update fails because of the network, download the installer manually from the [latest stable release](https://github.com/4evour/Bosszhipin-job-bot/releases/latest) and install it over the current version; profiles, greetings, and browser login state are preserved.

## Your first run

1. **Open BOSS and sign in.** Leave Browser on **Automatic (prefer system default)**, or pick Edge / Chrome manually, then click **Open BOSS page**. The tool opens a separate controlled browser window; scan the QR code to sign in on first use. Automatic mode prefers a supported system default browser, and otherwise tries the other supported browser if installed.
2. **Filter jobs manually on the BOSS website.** Choose the city, education, activity status, and search terms in the controlled browser and stay on the job list. The GUI continues from the page you are on; it **does not click page filter controls and does not navigate to `BOSS_START_URL`**.
3. **Return to the app and fill in the form.** Enter **Your name**, choose a run mode, and configure job rules, your fixed greeting, and an optional image. Click **Save profile**, or start directly.
4. **Try Scan Jobs first.** Click **Start**. The Run Panel shows jobs read, skipped, and the match reason. Scan Jobs sends no messages and no images.
5. **Move on to review or auto send.** **Review One By One** pauses on each matched job and shows the job details, the greeting, and an image preview; click **Send** or **Skip**. **Auto Send** sends using the wait range and limits. Start with Dry-run and a small number of jobs to validate your rules.
6. **Next time.** Select the profile you saved. Login state stays in the tool's dedicated browser profile and normally survives between runs until cookies expire. Chrome and Edge keep separate login profiles.

The screenshots below show real runs with the user name redacted. Layout may differ slightly between versions and operating systems.

[![Run Panel: current job, match reason, skip reason, and logs](docs/images/dashboard-runtime-overview-hires.png)](docs/images/dashboard-runtime-overview-hires.png)

[![Page filters, fixed greeting, and logs](docs/images/dashboard-runtime-filters-and-logs-hires.png)](docs/images/dashboard-runtime-filters-and-logs-hires.png)

## Run modes

| GUI option | Profile value | Behavior | Best for |
| --- | --- | --- | --- |
| Scan Jobs | `scan` | Read, match, and log jobs only; never send messages | Tuning rules and checking job quality |
| Review One By One | `review` | Pause after a match and show details and outgoing content; send only after confirmation | Reviewing while sending to reduce mistakes |
| Auto Send | `auto` | Send the fixed greeting or image to matched jobs with random waits | Small batches once rules are stable |

Use them in the order **Scan Jobs → Review One By One → Auto Send**. You can also enable **Dry-run, do not really send** to rehearse the flow.

- `review` and `auto` require a fixed greeting. If you choose `image_only`, the greeting is optional and is not validated.
- `auto` also requires at least one any-match keyword and obeys the minimum/maximum wait, per-run send limit, and daily limit. An image and greeting count as one outreach for limits and waits.
- Scan Jobs and Dry-run do not send images.
- Keep **Stop when captcha or security check appears** enabled. Random waits and send limits reduce risk; they do not guarantee account safety.

## Fixed greeting and image

### Fixed greeting

- You write the greeting yourself in the **Fixed Greeting** panel, or in the profile's `greeting_file` (default `greetings/default.txt`). It is not generated by an LLM.
- Before sending, the tool validates length, requires Chinese text, and checks a blocklist (such as `Error`, `As an AI`, and code fences). Invalid greetings are not sent and are recorded in the log.
- Greetings and profiles are personal job-search data. Do not commit them to a public repository; the repository keeps only samples.

### Sending an image

Upload one fixed image in the **Send Image** panel, tick **Enable image sending**, then choose a mode:

| Config value | GUI option | Behavior |
| --- | --- | --- |
| `off` | Not enabled | No image; send only the fixed greeting (default) |
| `with_greeting` | Send greeting, then image | Send the fixed greeting first, then the image after it succeeds |
| `image_only` | Send image only (no greeting) | Skip the fixed greeting this time and send the image directly |

- Each profile stores one image; JPG, PNG, and GIF are supported up to 10 MB each. Images are stored on this computer and sent through the BOSS chat page; they are not uploaded to any other third-party service.
- At most one image is sent per matched job. In `with_greeting` mode, if the greeting has been sent and the image fails, the run stops with an error and is not recorded as a complete success.
- `image_only` means only that this tool does not send the fixed greeting. Whether BOSS adds its own default greeting when you click the contact button depends on the live page.
- An image message is not a BOSS attached resume. The tool does not parse resumes or send resume attachments; reply manually when a recruiter asks for one.

## Rules and profiles

### Local rules

A match is decided by your local rules. The GUI's **Job Rules** panel and a profile's `filters` use the same settings, evaluated in this order: **exclude → required → any**.

- `exclude`: skip the job if any keyword matches.
- `required`: all keywords must match to continue.
- `any`: at least one keyword must match to continue.

Match fields:

- `scope`: `title`, `description`, `title_description`, `company`, `boss`, `location`, or `all`.
- `match`: `contains`, `regex`, or `exact`.
- `case_sensitive`: `true` or `false`.

Matching only the job title is the safest default because text elsewhere in a job page can add noise. Only matched jobs enter review or sending, and the GUI shows why a job matched or was skipped.

### Page filters

- The GUI does not operate BOSS page filters for you. Filter city, education, activity status, and search terms manually in the controlled browser before starting.
- The CLI follows a profile's `page_filters` and tries to click page controls such as city and education. `strict: false` (default) logs a warning and continues on failure; `strict: true` stops when a page filter fails.
- `page_filters.boss_active` always works as a local OR filter: a job matches if any selected activity status is found. If none are selected, activity status is not filtered.

### Example profile

Each profile is one YAML file and can inherit with `extends`. The GUI prefers `gui-default.yml` and otherwise loads the first profile in the list; an installed app starts with an empty list, so create and save one directly. The example below uses Chinese keywords because BOSS Zhipin job listings are in Chinese.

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

Sample profiles in the repository:

| File | Purpose |
| --- | --- |
| `profiles/base.yml` | Default rules, send mode, waits, log paths |
| `profiles/backend-intern.yml` | Backend development internships |
| `profiles/ai-intern.yml` | AI application / LLM internships |
| `profiles/guangzhou-backend.yml` | Backend internships in Guangzhou |
| `profiles/shenzhen-ai.yml` | AI application internships in Shenzhen |

Do not commit personal job criteria, greetings, or other local settings. Keep specific profiles on your own machine.

## Data and logs

The installed app stores configuration, login state, images, and logs in your user application data directory:

| How it runs | Data directory |
| --- | --- |
| Windows installer | `%APPDATA%\com.longsizhuo.boss-zhipin\` |
| macOS installer | `~/Library/Application Support/com.longsizhuo.boss-zhipin/` |
| From source | Repository root (default relative paths) |

The data directory typically contains:

- `profiles/`: saved profiles; `gui-default.yml` is the GUI default name.
- `greetings/default.txt`: the fixed greeting.
- `send_images/<profile>/`: the fixed image uploaded for each profile.
- `chrome_profile/` and `chrome_profile-edge/`: dedicated login state for Chrome and Edge.
- `logs/`: run logs.

Default log files:

| File | Contents |
| --- | --- |
| `logs/scan_matches.jsonl` | Jobs matched during scans |
| `logs/seen_jobs.jsonl` | Jobs already seen |
| `logs/sent_jobs.jsonl` | Scan, dry-run, and sent records |
| `logs/skipped_jobs.jsonl` | Skip reasons |
| `logs/letters.jsonl` | Fixed-greeting validation and send audit |

`.env` is **for the CLI and running from source only**; the GUI does not read it. GUI settings live in the form and the saved profile.

To upgrade, quit the app and install the new version (on macOS, replace the old app in Applications). Back up the data directory first; replacing the app does not intentionally remove it. To uninstall completely or reset, quit and uninstall the app, then remove the data directory above if you also want to erase settings and login state. Deleting that directory loses profiles and login sessions, so you will need to sign in again.

## FAQ

### I still do not know which file to download.

Use the table in **Which installer should I download?** and look only for an `.exe` or `.dmg`: Windows 64-bit uses `x64-setup.exe`; Apple silicon Mac uses `aarch64.dmg`; Intel Mac uses `x64.dmg`. `Source code`, `SHA256SUMS.txt`, and the old `-lite` / `-full` Mac previews are not the current installers.

### Why can I not find the old `lite` / `full` Mac packages?

Those were preview names used before version 0.3. The current stable release has no `lite` / `full` split and no bundled Chromium. There is one DMG for Apple silicon and one for Intel, and both require Chrome or Edge to be installed. Do not download old previews from Pre-releases.

### The installed app has no sample profiles. Is it broken?

No. The installer starts with a clean configuration. Fill in the form and save it as `gui-default` or another name. The sample profiles are mainly for running from source and for the CLI.

### macOS says "cannot verify the developer" or "is damaged". What now?

First try right-click → Open, or allow it in System Settings as described under **macOS**. If it is still blocked, and only after confirming the file came from this repository's release and its SHA-256 matches, run `xattr -dr com.apple.quarantine "/Applications/BOSS Zhipin Helper.app"` and try again. Do not disable Gatekeeper or SIP.

### Windows says the publisher is unknown. What now?

Confirm the installer came from this repository's release and that its SHA-256 matches `SHA256SUMS.txt`, then choose **More info → Run anyway**. Do not turn off Defender or SmartScreen, and do not run a file whose checksum does not match.

### Do I still need Python, uv, or an AI API key?

No. The installers include the runtime and dependencies. The project does not call an LLM or need an API key. You only need Chrome or Edge installed.

### Why is there no AI-generated greeting?

Version 0.2 removed LLM greeting generation, resume parsing, RAG, and provider settings. You supply the greeting; the tool handles local rules, review, throttling, and sending.

### Will it send messages automatically? How do I avoid sending too fast?

Start with Scan Jobs or Dry-run. Only Review One By One and Auto Send send messages, and Auto Send really clicks the contact button. Use conservative wait ranges, limit sends per run and per day, and keep captcha detection on. Sending too fast or matching too broadly may trigger platform controls.

### Is sending an image the same as sending an attached resume?

No. It is an image message in the chat, not a BOSS attached resume. The tool does not parse or attach resumes; reply manually when a recruiter asks for one.

### What if the page jumps to a chat after sending?

The tool tries to return to the job list and continue; if BOSS shows a "Stay on this page" prompt, it clicks it automatically. If a page change prevents returning, stop the run, check the page, and continue.

### Is Linux, Android, iOS, or Windows on ARM supported?

Official installers exist only for Windows 10/11 x64, macOS Apple silicon, and macOS Intel. Linux can run the CLI from source with Chrome. Android, iOS, and Windows on ARM have no official installer.

## Run from source

If you use an installer, you can skip this section. Running from source is for developers, CLI users, and people who want to inspect or modify the implementation.

### Requirements

- Windows, macOS, or Linux.
- Python >= 3.11 and [uv](https://docs.astral.sh/uv/).
- Node.js and pnpm to build the GUI frontend (CI uses Node 24 / pnpm 10).
- Chrome or Edge for the Windows/macOS GUI; Chrome for the Linux CLI.

### Start the GUI

```bash
git clone https://github.com/4evour/Bosszhipin-job-bot.git
cd Bosszhipin-job-bot
uv sync
pnpm --dir tauri-ui install --frozen-lockfile
pnpm --dir tauri-ui build
uv run python -m boss_zhipin.tauri
```

Build the frontend before the first GUI launch from a fresh clone; without those two `pnpm` commands, the window has no interface to load. Running from source reads the sample profiles under `profiles/`, and its data defaults to the repository root.

### CLI

The CLI is kept for advanced users and automated tests. It uses a profile and `.env`, automatically opens the start page, and tries to click page filters:

```bash
cp .env.example .env
uv run main.py --profile backend-intern
uv run main.py --profile ai-intern
```

Built-in profiles are listed under **Example profile**. You can also edit `.env`; the GUI does not read `.env`, so its saved profile is the source of truth there. See [`.env.example`](.env.example) for the complete commented list, including the mode, rule, image, throttling, and log-path variables.

### Development checks

```bash
uv run pytest -q
pnpm --dir tauri-ui test
pnpm --dir tauri-ui build
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [AGENTS.md](AGENTS.md), and [docs/wiki](docs/wiki/README.md) for more conventions.

### Publishing a release (maintainers)

- Read [AGENTS.md](AGENTS.md) and the [in-app update design](docs/wiki/designs/auto-update.md) before releasing. The update dialog's "What's new" text is generated automatically from commit subjects since the previous stable tag, plus GitHub's generated notes, so write commit subjects as user-facing release notes.
- Pushing a `vX.Y.Z` tag on `main` triggers the [Release workflow](.github/workflows/release.yml): it builds the Windows x64, Mac Apple-silicon, and Mac Intel installers and updater packages, generates every `.sig`, `latest.json`, and `SHA256SUMS.txt`, and creates a **draft Release**.
- After all three build jobs (Windows, macOS arm64, macOS Intel) and the release job succeed, verify the three installers, both macOS `*.app.tar.gz` files, every `.sig`, `latest.json`, and `SHA256SUMS.txt`, then **Publish** and mark **Latest**. A draft alone does not deliver updates.
- The release body combines the fixed [`.github/release-notes-template.md`](.github/release-notes-template.md), commit history, and GitHub-generated notes. [`scripts/release_metadata.py`](scripts/release_metadata.py) fills in filenames, sizes, and checksums and fails if any platform is missing an updater package or signature. The workflow also refuses to create a release when there is no commit-level update content.
- Before publishing, update the version, filenames, and sizes in both READMEs and add the latest CHANGELOG entry. After publishing, check `https://github.com/4evour/Bosszhipin-job-bot/releases/latest/download/latest.json` for `version`, `notes`, and all three platform URLs.
- Keep the updater signing key and password only in GitHub Secrets (`TAURI_SIGNING_PRIVATE_KEY` / `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`) and an offline backup; never commit them or rotate them casually. Never move, delete, or reuse a published tag. Old `v*-mac-preview.*` tags belong to the historical Mac preview pipeline; do not mix them with stable `vX.Y.Z` releases.

## Disclaimer and acknowledgements

- This is a free, open-source personal job-search helper provided under the [MIT License](LICENSE).
- Browser automation against BOSS Zhipin may violate its terms of service. You decide whether and how to use it and accept all account or other consequences.
- Use it only for personal job seeking. Do not mass-message recruiters, harass them, or use it commercially.
- `auto` mode carries account-control risk. Start with `scan` and `review`, then use small batches once your rules are stable.
- This tool does not bypass captchas or platform security. Stop and handle captchas or security checks manually.
- The project was originally inspired by [`longsizhuo/BossZhiPin_Job_Search`](https://github.com/longsizhuo/BossZhiPin_Job_Search). Since 0.2, it has focused on a fixed greeting, local rules, and a visual run panel. Thanks to the original project and all open-source contributors.
