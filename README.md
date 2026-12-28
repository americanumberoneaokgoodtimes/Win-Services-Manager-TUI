# Win-Services-Manager-TUI

A fast, interactive, keyboard-driven Windows Services Manager Terminal User Interface (TUI) featuring real-time process resource telemetry, dynamic multi-mode sorting, and instant service lifecycle configuration.

---

## Features

- **Interactive ANSI Terminal UI**: Clean VT100 ANSI color-coded interface with zero terminal line-wrapping, smooth viewport scrolling, and real-time status indicators (`*` for running services).
- **Dynamic Multi-Mode Sorting (`S` key)**:
  - **`Name`**: Alphabetical ordering ($A \to Z$).
  - **`Running`**: Active services grouped first (prioritized by resource footprint descending), followed by stopped services.
  - **`Startup-type`**: Ordered by startup configuration lifecycle (`Automatic` $\to$ `Delayed` $\to$ `Manual` $\to$ `Disabled`).
  - *Maintains active cursor selection across sort reorderings.*
- **Granular Per-Service Resource Telemetry**: Displays concrete resource impact after each service's dependency entry:
  ```text
  (Requires: LanmanWorkstation) MEM: 66 MB, CPU: (60min) 0.03, THREADS: 5, IO: 589108, CONNECTIONS: 4, NICE: HIGH
  ```
  - **`MEM`**: Memory Working Set (RSS) in megabytes.
  - **`CPU: (60min)`**: Average CPU utilization percentage over the last 60 minutes (or elapsed process uptime).
  - **`THREADS`**: Total active OS execution threads.
  - **`IO`**: Combined read and write transfer bytes (`read_bytes + write_bytes`).
  - **`CONNECTIONS`**: Active socket count.
  - **`NICE`**: Process priority class name (`NORMAL`, `HIGH`, `BELOW_NORMAL`, `ABOVE_NORMAL`, `IDLE`, `REALTIME`).
- **Container Footprint Attribution**: Automatically prorates memory, CPU time, and handle counts for services co-hosted in shared `svchost.exe` or `lsass.exe` instances so individual services are not falsely charged for the entire container.
- **Flicker-free rendering**: each frame is built in memory and written in a single operation (no full-screen clear), so holding UP/DOWN does not flicker.
- **Search (`/`)**: query across service names and descriptions; `ENTER` jumps to the next match (wraps), `ESC` exits.
- **Tier flags**: `[1]`-`[8]` criticality badge before each service name (Core OS to Telemetry/Xbox) with a `T` tier filter.
- **Detail pane (`D`)** and **refresh (`F5`)**.
- **Non-Blocking Profiles (`1`-`5` / `SHIFT+1`-`5`)**: Save and apply startup-mode snapshots across 5 slots (`%APPDATA%\WinServicesTUI\profiles.json`). Applying a profile runs in a background thread with live status-bar progress and skips `Boot/System` services safely.
- **In-Place Service Management**:
  - Toggle startup mode directly via `sc config` (`Auto` $\to$ `Delayed` $\to$ `Manual` $\to$ `Disabled`), with protection against modifying `Boot/System` drivers.
  - Start or stop services without blocking the UI (runs in a background thread with live `[…]` status-bar feedback).
  - Automatic Windows UAC privilege elevation check and Win32 VT100 console mode initialization upon launch.
- **Companion PowerShell Script (`Manage-WinServices.ps1`)**: Standalone script for auditing, backing up, and bulk-configuring Windows services.

---

## Keyboard Controls

| Key | Action | Description |
|---|---|---|
| **`UP` / `DOWN`** | Navigate | Move cursor up and down through the service list with automatic scrolling. |
| **`PGUP` / `PGDN` / `HOME` / `END`** | Fast Navigate | Jump 10 services up/down or jump to the first/last service in the current view. |
| **`SPACEBAR`** | Toggle Startup Type | Cycle startup mode: `Auto` $\to$ `Delayed` $\to$ `Manual` $\to$ `Disabled`. |
| **`S`** | Cycle Sort Mode | Switch list order: `Name` $\to$ `Running` $\to$ `Startup-type`. |
| **`R` / `ENTER`** | Start / Stop Service | Starts a stopped service or stops a running service (`*` designates running). In search mode, `ENTER` jumps to the next match instead. |
| **`/`** | Search | Search service names and descriptions. Type a query, `ENTER` = next match, `BACKSPACE` edits, `ESC` exits search. |
| **`D`** | Detail pane | Full-screen detail for the selected service; any key returns. |
| **`T`** | Tier filter | Cycle filter: all, tier 1 ... tier 8, all. |
| **`F5`** | Refresh | Reload services, dependencies, and metrics. |
| **`1`-`5`** | Load profile | Apply saved startup modes from the slot. |
| **`SHIFT+1`-`5`** | Save profile | Save current startup modes to the slot. |
| **`Q`** | Quit | Clears the terminal and exits cleanly. |

---

## Directory Structure

```text
Win-Services-Manager-TUI/
├── win-services-tui.py        # Main TUI presentation & event loop
├── service_sorter.py          # ServiceSorter (Name / Running / Startup-type)
├── service_load.py            # ServiceLoadMonitor (psutil telemetry & svchost proration)
├── service_manager.py         # WindowsServiceManager (PowerShell CIM & sc.exe backend)
├── tests/
│   └── test_win_services.py   # Unit test suite (unittest)
├── .gortex.yaml               # Layer boundary rules (tui -> domain)
├── STATE.md                   # Developer architecture & status reference
├── requirements.txt           # Python & system dependencies
├── build_exe.py               # Python PyInstaller build script -> dist\win-services-tui.exe
├── build.ps1 / build.bat      # PowerShell/Batch wrappers to build dist\win-services-tui.exe
├── CHANGELOG.md               # Release notes
└── README.md                  # Project documentation & usage guide
```

---

## Testing

```powershell
python -m unittest discover -s tests -v
```

---

## Installation & Setup

### Prerequisites
- **Operating System**: Windows 10, Windows 11, or Windows Server (x64)
- **Python**: Python 3.8 or newer
- **Permissions**: Administrator privileges are recommended to inspect all system processes and modify service configurations. The script will automatically trigger a Windows UAC prompt if elevation is needed.

### Build a standalone executable

```powershell
# Option 1: Python build script (requires pyinstaller & psutil)
pip install -r requirements.txt pyinstaller
python build_exe.py

# Option 2: PowerShell / Batch wrapper (auto-installs dependencies unless -SkipInstall is passed)
.\build.ps1      # or .\build.ps1 -SkipInstall, or build.bat
```

Output: `dist\win-services-tui.exe` (single-file console executable that prompts for UAC elevation on launch).

### Usage

1. **Launch**: Run `python win-services-tui.py` (or `dist\win-services-tui.exe`). If not elevated, accept the Windows UAC prompt so `sc.exe` and `psutil` can inspect and configure all services.
2. **Browse & Filter**: Use `UP`/`DOWN` or `PGUP`/`PGDN`/`HOME`/`END` to scroll. Press `T` to cycle tier criticality filters (`[1]` Core OS through `[8]` Telemetry/Xbox) and `S` to sort by `Name`, `Running` (by memory footprint), or `Startup-type`.
3. **Search**: Press `/` and type a service name or description substring, `ENTER` to jump through matches, and `ESC` to exit search.
4. **Inspect & Manage**: Press `D` for full process metrics (`PID`, shared `svchost` count, `RSS`, 60-min CPU, threads, I/O, connections, priority), `SPACEBAR` to cycle startup mode, or `R`/`ENTER` to start/stop a service in the background.
5. **Profiles**: Press `SHIFT+1`–`SHIFT+5` to snapshot all service startup modes to `%APPDATA%\WinServicesTUI\profiles.json`, and `1`–`5` to apply a saved profile in the background.

### Clone and Run

```powershell
# Clone the repository
git clone https://github.com/americanumberoneaokgoodtimes/Win-Services-Manager-TUI.git
cd Win-Services-Manager-TUI

# Install dependencies
pip install -r requirements.txt

# Run the TUI
python win-services-tui.py
```

---

## Architecture & Calculation Details

### 1. Rolling 60-Minute CPU Percentage
Because Windows does not retain historical kernel CPU timeseries per process without active ETW tracing, the 60-minute metric evaluates accumulated CPU execution time (user + kernel mode) against the process active execution window:

$$\text{cpu\_percent} = \frac{\text{user\_seconds} + \text{kernel\_seconds}}{\min(3600\text{s}, \text{uptime})} \times 100$$

### 2. Shared Container (`svchost.exe`) Attribution
Windows bundles certain system services into shared `svchost.exe` instances. Rather than attributing the host's entire Working Set RAM or handle table to every hosted service, `ServiceLoadMonitor` groups services by PID and divides the container footprint evenly across active hosted services.

### 3. Native Speed
Process and service enumeration leverages `psutil` C-level bindings, retrieving the entire running system state in under 50 milliseconds without polling lag.

---

## License

MIT License. See repository for full terms.
