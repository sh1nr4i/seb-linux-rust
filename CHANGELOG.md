# Changelog

All notable changes to **Safe Exam Browser for Linux (Rust)** are documented in this file.

## [v0.6.6] - 2026-12-17

### Fixed
- Fixed `RefCell already borrowed` panic when closing or selecting items in custom in-pane `<select>` / WebView popups by releasing `active_web_popup` borrow before emitting WebKit `close`/`activate_item` signals (`819903b`).
- Fixed `gtk_widget_draw: assertion '!widget->priv->alloc_needed' failed` critical warning during Screen Proctoring captures and taskbar/switcher previews by flushing GTK layout (`check_resize()`) before every Cairo draw (`819903b`).
- Included active in-pane web popups (`<select>` dropdowns and custom context menus) in Screen Proctoring overlay compositing (`819903b`).

### Key Commits
- `819903b` `fix(browser): prevent RefCell re-entrancy panic on web popups and flush GTK layout before Cairo draw`

---

## [v0.6.5] - 2026-12-17

### Added
- **Browser Chrome & Popups**:
  - Website favicon and title in the `26px` top-left window title bar (removed redundant title next to Reload).
  - Browser Menu (`☰`) popup with Page/Text Zoom controls (`-` / `100%` / `+`), Find in Page (`Ctrl+F`), and docked Developer Console.
  - Live Downloads (`↓`) popup with progress, status, Open, and Cancel controls.
  - Inline PDF viewer supporting authenticated exam cookies/SEB headers and Back navigation.
  - Localization (`en` / `id`) with automatic locale detection and `--lang <en|id>` override.
- **Privacy-First Mode & Custom Hostname**:
  - `--privacy-first` masks OS telemetry, HTTP `User-Agent`, `window.SafeExamBrowser.version`, and JS `navigator.platform`/`appVersion` to match official Windows SEB (`Windows 10`, `DESKTOP-XXXXXXX`, `SEB/3.10.2`), disables disk logging and battery/WLAN telemetry, hides full file system paths, and forces an ephemeral profile.
  - `--hostname <NAME>` allows setting a custom Windows-style machine hostname (e.g. `DESKTOP-EXAM01`).
  - Minimal Verificator QR code (`v`, `ck`, `bek`, random session nonce) with zero personal/device identifiers.
- **Configuration & CLI Utilities**:
  - Expanded `.seb` flag parity (`allowFind`, `allowDeveloperConsole`, `allowPrint`, `allowUploads`, `allowCustomDownUploadLocation`, `browserShowFileSystemElementPath`, `showSideMenu`, `showQRVerifyButton`, `userInterfaceMode`, relative window sizing, in-memory embedded TLS CA verification, external app SHA-256 signature verification, and redacted logging).
  - Non-UI CLI utilities: `--check-config`, `--generate-config` + `--set`, `--password`, `--reset-client-config`, `--log-level`, `--log-file`.
- **Local Testing**:
  - Added interactive zero-dependency local Python SEB test server (`scripts/local_seb_server.py`) with exam portal, `/admin` control panel, SEB Server v1 API, SPS timeline viewer, WebRTC live video/audio proctoring room, and a native in-SEB Numpad calculator.

### Changed
- **Zero Native OS GTK Popups / Dialogs**:
  - Replaced `window.print()` (`GtkPrintUnixDialog`) and proctoring flush (`gtk::Dialog`) with custom frameless SEB overlay modals.
  - Replaced WebKitGTK HTML `<select>` (`GtkMenu`), WebView right-click context menu (`GtkMenu`), HTML `<input type="color">` (`GtkColorChooserDialog`), and `GtkEntry`/`GtkTextView` right-click menus with custom in-SEB light-palette UI.
  - Locked WebInspector / DevTools strictly docked inside the SEB pane (blocking detached OS GTK windows) and suppressed OS web notifications.
  - Removed unnecessary client-facing explanatory hint labels across dialogs and tools.
- **CI & Automated Releases**:
  - Removed `.github/dependabot.yml` to disable automated dependency PRs.
  - Switched `.github/workflows/release.yml` to GitHub's built-in `gh release create` with automatic `SEB_VERSION` resolution from tags, `CHANGELOG.md` notes extraction, and commit list generation.

### Fixed
- Fixed load-error page navigation (`LOAD_ERROR_HTML` / `BLOCKED_PAGE_HTML` / `TLS_ERROR_HTML`) with 1-click Back and Retry via `load_alternate_html`.
- Fixed sandboxed `FileSystemDialog` click/pointer grab responsiveness by deferring `run-file-chooser` asynchronously and enforcing canonical directory containment.
- Fixed taskbar active/inactive indicator synchronization when switching between Main Browser, Additional Resources, and minimized panes.
- Fixed Screen Proctoring multi-pane z-order capture (including sub-windows, floating Camera PiP, menus, and modals) and HiDPI scaling without cropping.
- Fixed SEB Server `SEB_FORCE_LOCK_SCREEN` opaque overlay visibility, Exam Selector focus/activation, and external whitelisted app raising on Wayland/XWayland without duplicate instances.

### Key Commits
- `03c6ae4` `feat(config): expand SEB config parity, add i18n (en/id), and CLI utilities`
- `119d532` `feat(browser): move favicon/title to title bar, add menu/downloads popups, inline PDF & custom web popups`
- `a25441f` `feat(ui): replace native GTK dialogs with frameless SEB modals, add QR verificator & sync taskbar`
- `0ae0941` `feat(privacy): mask OS/UA/JS as Windows SEB under --privacy-first with --hostname and fix proctoring`
- `d48570f` `feat(test-server): add local Python SEB test server with WebRTC proctoring and in-SEB calculator`
- `5417629` `ci(release): remove Dependabot config and automate releases with CHANGELOG and commit log`

---

## [v0.6.4-beta] - 2026-12-04

### Fixed & Changed
- Fixed WebKitGTK cross-site cookie readback and WebView freeze recovery (`8db3676`).
- Preserved system clipboard copy/paste policy (`9ca3286`).
- Added multi-architecture `x86_64` and `ARM64 (aarch64)` Linux release packaging and `poppler`/`poppler-utils` dependencies (`2e85f92`, `b76a167`).

---

## [v0.6.3-beta] - 2026-11-26

### Added & Fixed
- Added custom frameless SEB Print dialog, live Application Log window (`Alt+Tab` / `Alt+F4`), and sidebar/modal polish (`28590c5`).
- Added pre-flight OS camera portal permission and GStreamer media stability (`980c312`, `e7ce537`).
- Auto-cleared stale session records and forwarded `Alt+F4` via lockdown IPC (`b1c5a28`).

---

## [v0.6.2-beta] - 2026-11-25

- Full SEB Linux Pure Rust parity, 42 bug fixes, and UI/lockdown polish (`df0a83b`).

---

## [v0.6.1-beta] - 2026-11-25

- Initial Pure Rust 9-crate workspace (`seb-app`, `seb-config`, `seb-filter`, `seb-security`, `seb-lockdown-helper`, `seb-platform`, `seb-server`, `seb-proctoring`, `seb-web-extension`) with multi-distro Docker packaging (`1e21435`..`b87cffb`).
