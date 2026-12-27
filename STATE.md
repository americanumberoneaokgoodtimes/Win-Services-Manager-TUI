# Developer State (`Win_Services_agy`)

## Project Purpose
Interactive, keyboard-driven Windows Services Manager TUI with real-time `psutil` process resource telemetry, shared `svchost.exe` footprint proration, tier-based criticality badges/filtering, and 5-slot profile snapshots.

## Current Status
- **Verified Runtime**: Python `3.10.11` on Windows.
- **Test Suite**: `python -m unittest discover -s tests -v` (8 unit tests passing).
- **Static & Graph Health**: `0` dependency cycles, `0` SAST errors (`os.system('')` replaced with Win32 `SetConsoleMode`).

## Architecture & Module Inventory
Layer boundaries are enforced in [.gortex.yaml](.gortex.yaml) (`tui` -> `domain`, `tests` -> `{tui, domain}`):

- `win-services-tui.py`: Presentation & event loop (`ServicesTUI`, `_enable_vt100_ansi`, `is_admin`, `SERVICE_TIERS`, `TIER_COLORS`). Delegates sorting, telemetry, and SCM operations to domain modules.
- `service_sorter.py`: `ServiceSorter` (`Name`, `Running`, `Startup-type` sorting and mode cycling).
- `service_load.py`: `ServiceLoadMonitor` (live `psutil` metrics collection, `_collect_process_metrics` with `svchost.exe` proration, and `attach_load_to_services`).
- `service_manager.py`: `WindowsServiceManager` (PowerShell CIM inventory query/parsing and `sc config` / `sc start` / `sc stop` wrappers).
- `tests/test_win_services.py`: Unit tests for sorting, shared-process metric proration, service inventory normalization, `sc` command wrappers, and TUI filter/search/Boot-System guards.
- `Manage-WinServices.ps1`: Companion PowerShell script for service inventory, backup, and startup configuration.
- `build.ps1` / `build.bat`: PyInstaller build scripts for `dist\win-services-tui.exe`.
