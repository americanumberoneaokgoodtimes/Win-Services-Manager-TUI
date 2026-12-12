# Changelog

## [Unreleased] — 2026-12-11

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
