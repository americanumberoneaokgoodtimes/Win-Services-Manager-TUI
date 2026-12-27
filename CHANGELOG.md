# Changelog

## [2.1.0] — 2026-12-27

### Changed
- **Modularized TUI & Backend**: Removed duplicated `ServiceSorter` and `ServiceLoadMonitor` classes from `win-services-tui.py`, importing them from `service_sorter.py` and `service_load.py` with reconciled `threads` and `conns` proration.
- **Extracted `service_manager.py`**: Moved PowerShell CIM inventory queries and `sc` configuration/state commands into `WindowsServiceManager`.
- **Decomposed `ServicesTUI.render`, `ServicesTUI.run`, and `ServiceLoadMonitor.fetch_metrics`**: Extracted `_render_header`, `_render_status_bar`, `_render_service_row`, `_cycle_tier_filter`, `_handle_key`, and `_collect_process_metrics`.

### Fixed
- **SAST `CWE-78`**: Replaced `os.system('')` VT100 initialization with Win32 `ctypes.windll.kernel32.SetConsoleMode`.
- **Silent profile-directory error**: `_ensure_profile_dir` now catches `OSError` and reports failures in `_status_msg`.

### Changed (UI Polish & Responsiveness)
- **Non-blocking `load_profile`**: Applying a profile (`1`-`5`) now runs in a background thread with `_pending_op` busy-guard and live status-bar progress.
- **Status bar & tier-filter header alignment**: Fixed column header line-wrapping when a tier filter is active and prevented ANSI `RESET` truncation on narrow terminals.
- **`F5` refresh feedback**: Status bar now updates to `"Refreshed (N services)"` after reload completes.

### Added
- **Fast navigation**: `PageUp`, `PageDown`, `Home`, and `End` keys in the service list.
- **Unit tests** (`tests/test_win_services.py`) covering sorting, shared-`svchost` metric proration, `WindowsServiceManager`, non-blocking `load_profile`, status-bar width/ANSI integrity, and TUI navigation/filter/search/Boot-System guards.
- **Architecture rules** (`.gortex.yaml`) and developer status doc (`STATE.md`).

---

## [1.1.0] — 2026-12-17

### Added
- **Search (`/`)** across service names and descriptions; `ENTER` jumps to next match (wraps), `ESC` exits.
- **build.ps1 / build.bat**: compile to a standalone exe with PyInstaller (`--onefile --uac-admin`).

### Fixed
- **Screen flicker while navigating**: frames are buffered and written once with per-line erase instead of a full-screen clear on every keypress.

## 2026-12-11 (previously Unreleased)

### Added
- **Non-blocking start/stop** (`toggle_run_state`): sc start/stop runs in a background `threading.Thread`; the UI remains responsive during the operation. Live `"Starting…"` / `"Stopping…"` / `"Timeout"` / `"Failed"` feedback in the status bar. Busy-guard prevents queuing overlapping ops.
- **Status bar**: one-line message row above the column header replaces the previous silent failure model. Shows sc command results, profile apply summaries, tier filter state, and pending op indicator `[…]`.
- **Service detail pane** (`D` key): full-screen overlay showing name, mode, state, tier, description, Requires, and all 8 psutil metrics. Press any key to return.
- **Tier filter** (`T` key): cycles None → [1] Core OS → [2] … → [8] Telemetry/Xbox → None. All navigation, search, and operations apply to the filtered `_view`. Status bar reports match count on each cycle.
- **F5 refresh**: force-reload all services, dependencies, and metrics without restarting.
- **psutil missing warning**: on startup shows an install hint (`pip install psutil`) and waits for keypress instead of silently showing zero metrics.
- **`Boot/System` start-mode** (`MAGENTA`): kernel-adjacent services (StartMode=boot/system) now shown in magenta instead of incorrectly red. SPACE on them shows an informational status message.
- **`_view` filtered list**: `ServicesTUI` maintains `self._view` (a tier-filtered slice of `self.services`). Navigation, search, and display all operate on `_view`; `self.services` remains the canonical sorted full list.
- **Service tier flags** (`[1]`–`[8]`) before each service name, color-coded by criticality:
  - Gradient: `[1]` dark gray (Core OS, critical) → `[5]` white (midpoint) → `[8]` bright red (Telemetry/Xbox).
  - 248-entry `SERVICE_TIERS` dict sourced from *Windows 11 Services Sorted by Necessity*.
  - `TIER_COLORS` dict mapping tiers 1–8 to ANSI codes. Unknown services show 3 spaces.

### Fixed
- **"Dependents" label was wrong** — `$s.RequiredServices` are prerequisites. Renamed to `"Requires:"`.
- **Boot/System modes mapped to Disabled** — entries with StartMode=boot/system now classified as `"Boot/System"` and rendered in magenta.
- **`shell=True` subprocess calls** — all sc commands use argument-list form; no shell injection surface.
- **threads and connections not prorated** — both metrics now divided by `shared_count` for shared svchost containers, consistent with mem/cpu/io.
- **Tight idle CPU loop** — `run()` sleeps `16ms` per idle iteration and `150ms` between pending-op re-renders.
- **`visible_slots` could go negative on tiny terminals** — guarded with `max(0, term_lines - 13) // 2`.
- **`os.get_terminal_size()` called twice per frame** — cached into a single call per render.
- **Unbounded `search_query`** — capped at `term_cols - 20` characters.
- **Profile load silently swallowed failures** — now reports applied/failed/skipped counts in the status bar.
- **Profile `save_profile` had no feedback** — now shows `"Profile N saved (X services)"` in status bar.

---

## [1.0.0] — 2026-10-23

### Added
- Initial release: standalone `win-services-tui.py` merging `service_sorter.py` and `service_load.py`.
- Interactive ANSI TUI with VT100 color-coding per startup mode.
- Three sort modes: Name / Running / Startup-type.
- Per-service resource telemetry: MEM, CPU (60min), THREADS, IO, CONNECTIONS, NICE.
- `svchost.exe` shared container footprint proration.
- Profile system: 5 save/load slots via `%APPDATA%\WinServicesTUI\profiles.json`.
- Inline search mode (`/`) with wrap-around match navigation.
- UAC auto-elevation on launch.
- PyInstaller `.spec` for standalone `.exe` build.
- `Manage-WinServices.ps1` companion script (Audit / Backup / Optimize / Restore).
