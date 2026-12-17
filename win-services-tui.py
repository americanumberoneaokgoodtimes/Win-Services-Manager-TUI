import os
import sys
import subprocess
import msvcrt
import json
import ctypes
import time
import threading
from typing import List, Dict, Any, Optional
from collections import defaultdict

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

# Enable VT100 ANSI escape sequences in Windows console
os.system('')

# Raw ANSI Color Codes
# Avoid flashing a console window behind the TUI when spawning child processes.
CREATE_NO_WINDOW = 0x08000000
RED = "\033[91m"
GREEN = "\033[92m"
CYAN = "\033[96m"  # Light Blue
YELLOW = "\033[93m"
MAGENTA = "\033[95m"  # Boot/System services
RESET = "\033[0m"
INVERT = "\033[7m"

# Windows Priority Class Map
NICE_MAP = {
    32: "NORMAL",
    64: "IDLE",
    128: "HIGH",
    256: "REALTIME",
    16384: "BELOW_NORMAL",
    32768: "ABOVE_NORMAL",
}

MODE_ORDER = {
    "Automatic": 0,
    "Delayed": 1,
    "Manual": 2,
    "Disabled": 3
}

# Tier color gradient: [1]=dark gray(critical) → [5]=white(medium) → [8]=bright red(safe to disable)
TIER_COLORS = {
    1: "\033[90m",   # dark gray    — Core OS (critical)
    2: "\033[37m",   # gray         — Security
    3: "\033[97m",   # bright white — Networking
    4: "\033[97m",   # bright white — Shell & I/O
    5: "\033[97m",   # white        — Updates & Diagnostics (midpoint)
    6: "\033[93m",   # yellow       — Peripherals & VMs
    7: "\033[33m",   # dark yellow  — Enterprise & Legacy
    8: "\033[91m",   # bright red   — Telemetry & Xbox (safe to disable)
}

# Service tier lookup (source: Windows 11 Services Sorted by Necessity)
SERVICE_TIERS: Dict[str, int] = {
    # 1 — Core OS
    "DcomLaunch": 1, "RpcSs": 1, "RpcEptMapper": 1, "LSM": 1, "PlugPlay": 1,
    "Power": 1, "BrokerInfrastructure": 1, "SystemEventsBroker": 1,
    "CoreMessagingRegistrar": 1, "ProfSvc": 1, "UserManager": 1, "SamSs": 1,
    "EventLog": 1, "EventSystem": 1, "SENS": 1, "Schedule": 1, "Winmgmt": 1,
    "gpsvc": 1, "StateRepository": 1, "TimeBrokerSvc": 1, "DeviceInstall": 1,
    "CryptSvc": 1, "KeyIso": 1, "VaultSvc": 1, "Appinfo": 1, "AppXSvc": 1,
    "camsvc": 1, "BFE": 1, "MpsSvc": 1, "sppsvc": 1, "ClipSVC": 1,
    "LicenseManager": 1, "TrustedInstaller": 1, "msiserver": 1,
    # 2 — Security
    "WinDefend": 2, "MdCoreSvc": 2, "WdNisSvc": 2, "SecurityHealthService": 2,
    "wscsvc": 2, "SgrmBroker": 2, "AppIDSvc": 2, "BDESVC": 2, "EFS": 2,
    "IKEEXT": 2, "PolicyAgent": 2, "WbioSrvc": 2, "NgcSvc": 2, "NgcCtnrSvc": 2,
    "TokenBroker": 2, "wlidsvc": 2, "CredentialEnrollmentManagerUserSvc": 2,
    "ConsentUxUserSvc": 2, "CertPropSvc": 2,
    # 3 — Networking
    "nsi": 3, "Dhcp": 3, "Dnscache": 3, "NlaSvc": 3, "netprofm": 3,
    "Wcmsvc": 3, "WlanSvc": 3, "dot3svc": 3, "WinHttpAutoProxySvc": 3,
    "iphlpsvc": 3, "Netman": 3, "NcbService": 3, "LanmanWorkstation": 3,
    "LanmanServer": 3, "lmhosts": 3, "W32Time": 3, "RasMan": 3, "RasAuto": 3,
    "SstpSvc": 3, "Eaphost": 3, "WwanSvc": 3, "SharedAccess": 3, "icssvc": 3,
    "ALG": 3, "DusmSvc": 3, "fdPHost": 3, "FDResPub": 3, "SSDPSRV": 3,
    "upnphost": 3, "NcdAutoSetup": 3, "lltdsvc": 3, "NetSetupSvc": 3,
    # 4 — Shell & I/O
    "AudioEndpointBuilder": 4, "Audiosrv": 4, "DispBrokerDesktopSvc": 4,
    "DisplayEnhancementService": 4, "Themes": 4, "FontCache": 4,
    "ShellHWDetection": 4, "StorSvc": 4, "vds": 4, "VSS": 4, "swprv": 4,
    "defragsvc": 4, "smphost": 4, "TieringEngineService": 4,
    "DeviceAssociationService": 4, "DsmSvc": 4, "DevQueryBroker": 4,
    "hidserv": 4, "FrameServer": 4, "FrameServerMonitor": 4,
    "TextInputManagementService": 4, "TabletInputService": 4, "SysMain": 4,
    "PcaSvc": 4, "AppReadiness": 4, "UdkUserSvc": 4, "cbdhsvc": 4,
    "NPSMSvc": 4, "CaptureService": 4, "WSearch": 4, "TrkWks": 4,
    "COMSysApp": 4, "MSDTC": 4, "PerfHost": 4, "pla": 4, "GraphicsPerfSvc": 4,
    # 5 — Updates & Diagnostics
    "wuauserv": 5, "UsoSvc": 5, "WaaSMedicSvc": 5, "BITS": 5, "DoSvc": 5,
    "InstallService": 5, "PushToInstall": 5, "WpnService": 5, "WpnUserService": 5,
    "DPS": 5, "WdiServiceHost": 5, "WdiSystemHost": 5, "diagsvc": 5, "WerSvc": 5,
    "TroubleshootingSvc": 5, "SDRSVC": 5, "wbengine": 5, "fhsvc": 5,
    "CloudBackupRestoreSvc": 5, "AarSvc": 5, "McpManagementService": 5,
    "edgeupdate": 5, "edgeupdatem": 5, "MicrosoftEdgeElevationService": 5,
    # 6 — Peripherals & VMs
    "Spooler": 6, "PrintNotify": 6, "PrintWorkflowUserSvc": 6, "StiSvc": 6,
    "WiaRpc": 6, "bthserv": 6, "BTAGService": 6, "BthAvctpSvc": 6,
    "BluetoothUserService": 6, "DeviceAssociationBrokerSvc": 6,
    "DevicesFlowUserSvc": 6, "DevicePickerUserSvc": 6, "WMPNetworkSvc": 6,
    "vmcompute": 6, "HvHost": 6, "CmService": 6, "P9RdrService": 6,
    "vmickvpexchange": 6, "vmicguestinterface": 6, "vmicshutdown": 6,
    "vmicheartbeat": 6, "vmicvmsession": 6, "vmicrdv": 6, "vmictimesync": 6,
    "vmicvss": 6, "SensorService": 6, "SensrSvc": 6, "SensorDataService": 6,
    "PenService": 6, "SEMgrSvc": 6, "lfsvc": 6, "tzautoupdate": 6,
    "autotimesvc": 6, "WpcMonSvc": 6, "NaturalAuthentication": 6, "PhoneSvc": 6,
    "TapiSrv": 6, "SmsRouter": 6,
    # 7 — Enterprise & Legacy
    "TermService": 7, "SessionEnv": 7, "UmRdpService": 7, "WinRM": 7,
    "RemoteRegistry": 7, "RemoteAccess": 7, "ssh-agent": 7, "Netlogon": 7,
    "KtmRm": 7, "AppMgmt": 7, "EntAppSvc": 7, "DmEnrollmentSvc": 7,
    "dmwappushservice": 7, "WManSvc": 7, "AssignedAccessManagerSvc": 7,
    "shpamsvc": 7, "embeddedmode": 7, "DialogBlockingService": 7,
    "PeerDistSvc": 7, "CscService": 7, "WorkFolders": 7, "MSiSCSI": 7,
    "SNMPTRAP": 7, "WEPHOSTSVC": 7, "HgClientService": 7, "SCardSvr": 7,
    "ScDeviceEnum": 7, "SCPolicySvc": 7, "AxInstSV": 7, "AJRouter": 7,
    "Fax": 7, "Browser": 7, "RpcLocator": 7, "NetTcpPortSharing": 7,
    "WPDBusEnum": 7, "WebClient": 7, "Wisvc": 7, "MixedRealityOpenXRSvc": 7,
    "perceptionsimulation": 7, "spectrum": 7, "WarpJITSvc": 7, "dcsvc": 7,
    "WalletService": 7,
    # 8 — Telemetry & Xbox
    "CDPSvc": 8, "CDPUserSvc": 8, "OneSyncSvc": 8, "UserDataSvc": 8,
    "UnistoreSvc": 8, "PimIndexMaintenanceSvc": 8, "MessagingService": 8,
    "DsSvc": 8, "FileSyncHelper": 8, "MapsBroker": 8, "DiagTrack": 8,
    "diagnosticshub.standardcollector.service": 8, "RetailDemo": 8,
    "BcastDVRUserService": 8, "GameInputSvc": 8, "GamingServices": 8,
    "GamingServicesNet": 8, "XboxGipSvc": 8, "XblAuthManager": 8,
    "XblGameSave": 8, "XboxNetApiSvc": 8,
}

# Profile Configuration
PROFILE_SLOTS = 5
PROFILE_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "WinServicesTUI")
PROFILE_FILE = os.path.join(PROFILE_DIR, "profiles.json")

# SHIFT+number key mappings (Windows console produces shifted chars)
SHIFT_SAVE_KEYS = {b'!': 1, b'@': 2, b'#': 3, b'$': 4, b'%': 5}  # SHIFT+1 through SHIFT+5
LOAD_KEYS = {b'1': 1, b'2': 2, b'3': 3, b'4': 4, b'5': 5}        # 1 through 5


class ServiceSorter:
    """Handles cycling and sorting of Windows services across different modes."""
    MODES = ["Name", "Running", "Startup-type"]

    def __init__(self, default_mode: str = "Name"):
        self.current_mode = default_mode if default_mode in self.MODES else "Name"

    def cycle_mode(self, current_mode: Optional[str] = None) -> str:
        """Cycles to the next sort mode in sequence: Name -> Running -> Startup-type -> Name"""
        active = current_mode if current_mode in self.MODES else self.current_mode
        idx = self.MODES.index(active)
        next_mode = self.MODES[(idx + 1) % len(self.MODES)]
        self.current_mode = next_mode
        return next_mode

    def sort(self, services: List[Dict[str, Any]], mode: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Sorts the service list based on the requested mode:
        - 'Name': Alphabetical by service name (case-insensitive)
        - 'Running': Active services first (prioritized by memory footprint descending, then name), followed by stopped
        - 'Startup-type': Automatic -> Delayed -> Manual -> Disabled, then by name
        """
        active_mode = mode if mode in self.MODES else self.current_mode
        
        if active_mode == "Running":
            return sorted(
                services,
                key=lambda s: (
                    0 if s.get("state") == "Running" else 1,
                    -(s.get("load_rank") or 0.0) if s.get("state") == "Running" else 0.0,
                    s.get("name", "").lower()
                )
            )
        elif active_mode == "Startup-type":
            return sorted(
                services,
                key=lambda s: (
                    MODE_ORDER.get(s.get("mode"), 99),
                    s.get("name", "").lower()
                )
            )
        else:  # "Name" default
            return sorted(
                services,
                key=lambda s: s.get("name", "").lower()
            )


class ServiceLoadMonitor:
    """
    Retrieves and tracks real-time system resource metrics for Windows services:
    - MEM: memory_percent & RSS in MB
    - CPU: cpu_percent over the last 60 minutes
    - THREADS: active thread count
    - IO: cumulative read_bytes + write_bytes
    - CONNECTIONS: active open sockets
    - NICE: priority class name
    """
    def __init__(self):
        self._cached_metrics: Dict[str, Dict[str, Any]] = {}

    def fetch_metrics(self) -> Dict[str, Dict[str, Any]]:
        """
        Gathers live process resource statistics for running services.
        Handles shared svchost.exe instances by prorating across hosted services.
        """
        if not HAS_PSUTIL:
            return {}

        now = time.time()
        pid_to_services: Dict[int, List[str]] = defaultdict(list)
        svc_to_pid: Dict[str, int] = {}

        for s in psutil.win_service_iter():
            try:
                if s.status() == 'running':
                    pid = s.pid()
                    if pid:
                        sname = s.name()
                        svc_to_pid[sname] = pid
                        pid_to_services[pid].append(sname)
            except Exception:
                pass

        procs: Dict[int, Any] = {}
        for pid in pid_to_services:
            try:
                procs[pid] = psutil.Process(pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        metrics: Dict[str, Dict[str, Any]] = {}

        for sname, pid in svc_to_pid.items():
            p = procs.get(pid)
            if not p:
                continue

            shared_count = max(1, len(pid_to_services[pid]))

            # 1. MEM: memory_percent & MB
            try:
                raw_rss = p.memory_info().rss
                mem_mb = (raw_rss / (1024 * 1024)) / shared_count
                mem_pct = p.memory_percent() / shared_count
            except Exception:
                mem_mb = 0.0
                mem_pct = 0.0
            mem_str = f"{mem_mb:.1f}" if mem_mb < 10 else f"{int(round(mem_mb))}"

            # 2. CPU: cpu_percent from last 60 minutes
            try:
                cpu_sec = (p.cpu_times().user + p.cpu_times().system) / shared_count
                uptime = max(1.0, now - p.create_time())
                window_sec = min(3600.0, uptime)
                cpu_60m = (cpu_sec / window_sec) * 100.0
            except Exception:
                cpu_60m = 0.0

            # 3. THREADS: num_threads (prorated for shared svchost containers)
            try:
                threads = max(1, p.num_threads() // shared_count)
            except Exception:
                threads = 0

            # 4. IO: read_bytes + write_bytes
            try:
                io = p.io_counters()
                io_bytes = (io.read_bytes + io.write_bytes) // shared_count
            except Exception:
                io_bytes = 0

            # 5. CONNECTIONS: len(connections()) (prorated for shared containers)
            try:
                conns = len(p.connections()) // shared_count
            except Exception:
                conns = 0

            # 6. NICE: priority class
            try:
                nice_val = p.nice()
                nice_str = NICE_MAP.get(nice_val, str(nice_val))
            except Exception:
                nice_str = "NORMAL"

            badge = f"MEM: {mem_str} MB, CPU: (60min) {cpu_60m:.2f}, THREADS: {threads}, IO: {io_bytes}, CONNECTIONS: {conns}, NICE: {nice_str}"

            metrics[sname] = {
                "pid": pid,
                "shared_count": shared_count,
                "mem_mb": mem_mb,
                "memory_percent": mem_pct,
                "cpu_60m": cpu_60m,
                "threads": threads,
                "io_bytes": io_bytes,
                "conns": conns,
                "nice": nice_str,
                "badge": badge,
            }

        return metrics

    def get_metrics(self, force_refresh: bool = False) -> Dict[str, Dict[str, Any]]:
        if not self._cached_metrics or force_refresh:
            self._cached_metrics = self.fetch_metrics()
        return self._cached_metrics

    def attach_load_to_services(self, services: List[Dict[str, Any]], force_refresh: bool = False) -> None:
        """Attaches computed resource metrics to each service dictionary in-place."""
        all_metrics = self.get_metrics(force_refresh=force_refresh)
        for srv in services:
            if srv.get("state") == "Running":
                m = all_metrics.get(srv.get("name", ""))
                if m:
                    srv["metrics"] = m
                    srv["load_rank"] = m["mem_mb"]
                    srv["metric_badge"] = m["badge"]
                else:
                    srv["metrics"] = None
                    srv["load_rank"] = 0.0
                    srv["metric_badge"] = "MEM: 0 MB, CPU: (60min) 0.00, THREADS: 0, IO: 0, CONNECTIONS: 0, NICE: NORMAL"
            else:
                srv["metrics"] = None
                srv["load_rank"] = None
                srv["metric_badge"] = ""


class ServicesTUI:
    def __init__(self):
        self.services: List[Dict[str, Any]] = []
        self._view: List[Dict[str, Any]] = []   # tier-filtered view of self.services
        self.selected_idx = 0
        self.scroll_offset = 0
        self.sort_mode = "Name"
        self.sorter = ServiceSorter(default_mode=self.sort_mode)
        self.load_monitor = ServiceLoadMonitor()
        self.search_active = False
        self.search_query = ""
        self.search_status = ""
        self._status_msg = ""        # one-line status bar shown above the column header
        self._pending_op = False     # True while a start/stop thread is running
        self._tier_filter: Optional[int] = None   # None = show all tiers
        self._ensure_profile_dir()
        
    def _ensure_profile_dir(self):
        """Create the profile configuration directory if it doesn't exist."""
        try:
            os.makedirs(PROFILE_DIR, exist_ok=True)
        except Exception:
            pass

    def _rebuild_view(self):
        """Recompute _view from self.services, applying any active tier filter."""
        if self._tier_filter is None:
            self._view = self.services
        else:
            self._view = [s for s in self.services
                          if SERVICE_TIERS.get(s["name"]) == self._tier_filter]
        # Clamp cursor and scroll into the new view bounds
        if not self._view:
            self.selected_idx = 0
            self.scroll_offset = 0
        else:
            self.selected_idx = min(self.selected_idx, len(self._view) - 1)
            self.scroll_offset = min(self.scroll_offset, max(0, len(self._view) - 1))

    def _get_profile_path(self):
        """Get the profile file path."""
        return PROFILE_FILE
    
    def _load_all_profiles(self) -> Dict[int, Dict[str, Any]]:
        """Load all profiles from the JSON file."""
        path = self._get_profile_path()
        if not os.path.exists(path):
            return {}
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                # Convert string keys to int
                return {int(k): v for k, v in data.items()}
        except Exception:
            return {}
    
    def _save_all_profiles(self, profiles: Dict[int, Dict[str, Any]]) -> bool:
        """Save all profiles to the JSON file."""
        path = self._get_profile_path()
        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(profiles, f, indent=2)
            return True
        except Exception:
            return False
    
    def save_profile(self, slot: int) -> bool:
        """Save current services startup modes to a profile slot (1-5)."""
        if not 1 <= slot <= PROFILE_SLOTS:
            return False
        
        # Capture current startup modes for all services
        profile_data = {}
        for srv in self.services:
            profile_data[srv["name"]] = srv["mode"]
        
        profiles = self._load_all_profiles()
        profiles[slot] = {
            "services": profile_data,
            "saved_at": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        return self._save_all_profiles(profiles)
    
    def load_profile(self, slot: int) -> None:
        """Load and apply a profile slot (1-5) to current services."""
        if not 1 <= slot <= PROFILE_SLOTS:
            self._status_msg = f"Profile slot {slot} out of range"
            return

        profiles = self._load_all_profiles()
        if slot not in profiles:
            self._status_msg = f"Profile slot {slot} is empty"
            return

        profile_data = profiles[slot].get("services", {})
        if not profile_data:
            self._status_msg = f"Profile slot {slot} has no data"
            return

        sc_map = {
            "Automatic": "auto",
            "Delayed":   "delayed-auto",
            "Manual":    "demand",
            "Disabled":  "disabled",
        }

        applied = failed = skipped = 0
        for srv in self.services:
            if srv["mode"] == "Boot/System":
                skipped += 1
                continue
            saved_mode = profile_data.get(srv["name"])
            if saved_mode and saved_mode != srv["mode"] and saved_mode in sc_map:
                name = srv["name"]
                try:
                    subprocess.check_call(
                        ["sc", "config", name, f"start=", sc_map[saved_mode]],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        creationflags=CREATE_NO_WINDOW, timeout=10
                    )
                    srv["mode"] = saved_mode
                    applied += 1
                except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                    failed += 1

        if applied and self.sort_mode == "Startup-type":
            self.apply_sort(cycle=False)

        saved_at = profiles[slot].get("saved_at", "?")
        parts = [f"Profile {slot} ({saved_at}): {applied} applied"]
        if failed:
            parts.append(f"{failed} failed")
        if skipped:
            parts.append(f"{skipped} skipped (Boot/System)")
        self._status_msg = "  ".join(parts)
        
    def load_services(self):
        """Fetch all services, descriptions, dependencies, delayed states, and resource metrics."""
        sys.stdout.write("Loading services, dependencies, and resource metrics...\r")
        sys.stdout.flush()
        
        ps_command = (
            "$svc = Get-Service; "
            "$svcHash = @{}; "
            "foreach($s in $svc) { $svcHash[$s.Name] = ($s.RequiredServices.Name -join ', ') }; "
            "$cim = Get-CimInstance Win32_Service; "
            "$res = foreach($c in $cim) { "
            "    $mode = $c.StartMode; "
            "    if ($mode -eq 'Auto' -and $c.DelayedAutoStart -eq $true) { "
            "        $mode = 'Delayed' "
            "    }; "
            "    @{ Name=$c.Name; DisplayName=$c.DisplayName; State=$c.State; StartMode=$mode; Description=$c.Description; Deps=$svcHash[$c.Name] } "
            "}; "
            "$res | ConvertTo-Json -Compress"
        )
        
        try:
            result = subprocess.check_output(["powershell", "-NoProfile", "-Command", ps_command], text=True, creationflags=CREATE_NO_WINDOW)
            raw_services = json.loads(result)
            
            self.services = []
            for srv in raw_services:
                start_mode = srv.get("StartMode", "").lower()
                if start_mode == "auto":
                    mode = "Automatic"
                elif start_mode == "delayed":
                    mode = "Delayed"
                elif start_mode == "manual":
                    mode = "Manual"
                elif start_mode in ("boot", "system"):
                    mode = "Boot/System"
                else:
                    mode = "Disabled"

                self.services.append({
                    "name": srv.get("Name", "Unknown"),
                    "desc": (srv.get("Description") or srv.get("DisplayName") or "").replace("\n", " "),
                    "state": srv.get("State", ""),
                    "mode": mode,
                    "dependencies": srv.get("Deps", "")
                })

            # Attach resource telemetry metrics for all running services
            self.load_monitor.attach_load_to_services(self.services, force_refresh=True)

            # Sort list and rebuild tier-filtered view
            self.apply_sort(cycle=False)

        except Exception as e:
            print(f"Error loading services: {e}")
            sys.exit(1)

    def apply_sort(self, cycle: bool = False):
        """Applies sorting to services while preserving the selected service cursor position."""
        if not self.services:
            return

        # Capture selected name from the current view before re-sorting
        selected_name = self._view[self.selected_idx]["name"] if self._view and 0 <= self.selected_idx < len(self._view) else None

        if cycle:
            self.sort_mode = self.sorter.cycle_mode(self.sort_mode)

        self.services = self.sorter.sort(self.services, self.sort_mode)
        self._rebuild_view()

        if selected_name:
            for idx, s in enumerate(self._view):
                if s["name"] == selected_name:
                    self.selected_idx = idx
                    break
        else:
            self.selected_idx = min(self.selected_idx, max(0, len(self._view) - 1))

    def _matches_query(self, srv: Dict[str, Any]) -> bool:
        """Case-insensitive substring match against service name and description."""
        q = self.search_query.lower()
        return bool(q) and (q in srv.get("name", "").lower() or q in srv.get("desc", "").lower())

    def jump_to_next_match(self):
        """Moves selection to the next service (wrapping) matching the search query."""
        total = len(self._view)
        if not self.search_query or total == 0:
            self.search_status = ""
            return
        for offset in range(1, total + 1):
            idx = (self.selected_idx + offset) % total
            if self._matches_query(self._view[idx]):
                self.selected_idx = idx
                matches = sum(1 for s in self._view if self._matches_query(s))
                self.search_status = f"{matches} match(es)"
                return
        self.search_status = "no matches"

    def handle_search_key(self, key: bytes):
        """Handles a keypress while search mode is active."""
        if key in (b'\x00', b'\xe0'):
            arrow = msvcrt.getch()
            if arrow == b'H' and self.selected_idx > 0:
                self.selected_idx -= 1
            elif arrow == b'P' and self.selected_idx < len(self._view) - 1:
                self.selected_idx += 1
        elif key == b'\x1b':  # ESC exits search mode
            self.search_active = False
            self.search_status = ""
        elif key == b'\r':  # ENTER jumps to next match
            self.jump_to_next_match()
        elif key in (b'\x08', b'\x7f'):  # Backspace
            self.search_query = self.search_query[:-1]
            self.search_status = ""
        elif len(key) == 1 and 32 <= key[0] <= 126:
            try:
                term_cols = os.get_terminal_size().columns
            except OSError:
                term_cols = 120
            if len(self.search_query) < term_cols - 20:
                self.search_query += key.decode('ascii')
                self.search_status = ""

    def toggle_startup_mode(self, service):
        """Cycles through Auto -> Delayed -> Manual -> Disabled using sc config."""
        name = service["name"]
        current = service["mode"]

        if current == "Boot/System":
            self._status_msg = f"{name}: Boot/System services cannot be reconfigured here"
            return

        cycle = {
            "Automatic": ("Delayed",   "delayed-auto"),
            "Delayed":   ("Manual",    "demand"),
            "Manual":    ("Disabled",  "disabled"),
            "Disabled":  ("Automatic", "auto"),
        }
        new_mode, sc_start = cycle.get(current, ("Automatic", "auto"))

        try:
            subprocess.check_call(
                ["sc", "config", name, "start=", sc_start],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=CREATE_NO_WINDOW, timeout=10
            )
            service["mode"] = new_mode
            self._status_msg = f"Set {name}: {current} -> {new_mode}"
            if self.sort_mode == "Startup-type":
                self.apply_sort(cycle=False)
        except subprocess.TimeoutExpired:
            self._status_msg = f"Timeout: sc config {name}"
        except subprocess.CalledProcessError:
            self._status_msg = f"Failed: sc config {name}"

    def toggle_run_state(self, service):
        """Starts or stops the service in a background thread (non-blocking)."""
        if self._pending_op:
            self._status_msg = "Busy — wait for current operation to finish"
            return

        name = service["name"]
        if service["state"] == "Running":
            cmd = ["sc", "stop", name]
            new_state = "Stopped"
            self._status_msg = f"Stopping {name}..."
        else:
            cmd = ["sc", "start", name]
            new_state = "Running"
            self._status_msg = f"Starting {name}..."

        self._pending_op = True

        def _worker():
            try:
                subprocess.check_call(
                    cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=CREATE_NO_WINDOW, timeout=30
                )
                service["state"] = new_state
                if new_state == "Running":
                    self.load_monitor.attach_load_to_services(self.services, force_refresh=True)
                else:
                    service["metrics"] = None
                    service["load_rank"] = None
                    service["metric_badge"] = ""
                if self.sort_mode == "Running":
                    self.apply_sort(cycle=False)
                verb = "Started" if new_state == "Running" else "Stopped"
                self._status_msg = f"{verb}: {name}"
            except subprocess.TimeoutExpired:
                self._status_msg = f"Timeout: {name} did not respond within 30s"
            except subprocess.CalledProcessError:
                verb = "start" if new_state == "Running" else "stop"
                self._status_msg = f"Failed: could not {verb} {name}"
            finally:
                self._pending_op = False

        threading.Thread(target=_worker, daemon=True).start()

    def show_service_detail(self, service: Dict[str, Any]):
        """Full-screen detail overlay for the selected service. Press any key to return."""
        sys.stdout.write("\033[2J\033[H")
        name = service["name"]
        tier = SERVICE_TIERS.get(name)
        tier_label = {
            1: "Core OS", 2: "Security", 3: "Networking", 4: "Shell & I/O",
            5: "Updates & Diagnostics", 6: "Peripherals & VMs",
            7: "Enterprise & Legacy", 8: "Telemetry & Xbox",
        }.get(tier, "Unknown")
        tier_color = TIER_COLORS.get(tier, RESET) if tier else RESET
        mode_color = {
            "Automatic": GREEN, "Delayed": CYAN, "Manual": YELLOW,
            "Disabled": RED, "Boot/System": MAGENTA,
        }.get(service["mode"], RESET)
        state_color = GREEN if service["state"] == "Running" else RESET

        try:
            cols = os.get_terminal_size().columns
        except OSError:
            cols = 120

        def row(label: str, value: str, color: str = RESET):
            padded = f"  {label:<20} {color}{value}{RESET}"
            sys.stdout.write(padded[:cols - 1] + "\n")

        sys.stdout.write(f"{INVERT} Service Detail — press any key to return {RESET}\n\n")
        row("Name:",         name)
        row("Startup Mode:", service["mode"], mode_color)
        row("State:",        service["state"], state_color)
        row("Tier:",         f"[{tier}] {tier_label}" if tier else "Unknown", tier_color)
        row("Description:",  service["desc"] or "(none)")
        row("Requires:",     service["dependencies"] or "None")

        m = service.get("metrics")
        if m:
            sys.stdout.write("\n")
            row("PID:",          str(m["pid"]))
            row("Shared Count:", str(m["shared_count"]))
            row("Memory (RSS):", f"{m['mem_mb']:.1f} MB  ({m['memory_percent']:.2f}%)")
            row("CPU (60min):",  f"{m['cpu_60m']:.3f}%")
            row("Threads:",      str(m["threads"]))
            row("I/O Total:",    f"{m['io_bytes']:,} bytes")
            row("Connections:",  str(m["conns"]))
            row("Priority:",     m["nice"])

        sys.stdout.write(f"\n  {YELLOW}Press any key to return...{RESET}\n")
        sys.stdout.flush()
        msvcrt.getch()

    def render(self):
        # Build the whole frame in memory and emit it in one write (no full-screen clear)
        out = []
        out.append("\033[H")

        # Cache terminal size once per frame to avoid two syscalls and size-change races
        try:
            sz = os.get_terminal_size()
            term_lines, term_cols = sz.lines, sz.columns
        except OSError:
            term_lines, term_cols = 40, 120

        # Calculate exactly how many 2-line items we can fit; guard against tiny terminals
        visible_slots = max(1, max(0, term_lines - 13) // 2)

        total = len(self._view)
        running_count = sum(1 for s in self.services if s["state"] == "Running")

        # Draw Header with inline color-coding for the legend
        out.append(f"{INVERT} Services Manager TUI - Colorful Edition - HELP: {RESET}\n")
        out.append(" Use UP/DOWN arrows to navigate,\n")
        out.append(
            f" SPACEBAR to change startup mode ({GREEN}Auto{RESET}/{CYAN}Delayed{RESET}"
            f"/{YELLOW}Manual{RESET}/{RED}Disabled{RESET}/{MAGENTA}Boot/System{RESET})\n"
        )
        out.append(f" S to cycle sort modes: [Name -> Running -> Startup-type] (Current: {self.sort_mode})\n")
        out.append(" R/ENTER to start/stop service (* = running)  |  D = detail pane  |  F5 = refresh\n")
        out.append(" 1-5 to LOAD profile | SHIFT+1-5 to SAVE profile  |  T to cycle tier filter  |  Q = quit\n")
        out.append(" / to search (name/description; ENTER = next match, ESC = exit)\n")
        t = TIER_COLORS
        out.append(
            f" Tiers: {t[1]}[1]{RESET}=Core  {t[2]}[2]{RESET}=Security  {t[3]}[3]{RESET}=Network"
            f"  {t[4]}[4]{RESET}=Shell  {t[5]}[5]{RESET}=Updates  {t[6]}[6]{RESET}=Peripherals"
            f"  {t[7]}[7]{RESET}=Enterprise  {t[8]}[8]{RESET}=Telemetry/Xbox\n"
        )

        # Status / search bar
        if self.search_active:
            status_suffix = f"  [{self.search_status}]" if self.search_status else ""
            out.append(f" {YELLOW}Search: {self.search_query}_{RESET}{status_suffix}\n")
        elif self._status_msg:
            pending_tag = f"{YELLOW}[…] {RESET}" if self._pending_op else ""
            msg_line = f" {pending_tag}{self._status_msg}"
            out.append(msg_line[:term_cols - 1] + "\n")
        else:
            out.append("\n")

        # Column header bar
        tier_tag = f"Tier [{self._tier_filter}]" if self._tier_filter is not None else ""
        sort_tag = f"Sort: [{self.sort_mode}]"
        filter_part = f" {YELLOW}{tier_tag}{RESET}" if tier_tag else ""
        header_text = (
            f" Name {'-'*18} Description {'-'*2} {sort_tag}"
            f" --- {total} shown / {len(self.services)} total --- {running_count} running --- "
        )
        raw_bar = header_text[:term_cols - 1].ljust(term_cols - 1, "-")
        out.append(f"{INVERT}{raw_bar}{RESET}{filter_part}\n")

        # Scroll math
        if self.selected_idx < self.scroll_offset:
            self.scroll_offset = self.selected_idx
        elif self.selected_idx >= self.scroll_offset + visible_slots:
            self.scroll_offset = self.selected_idx - visible_slots + 1

        visible_services = self._view[self.scroll_offset : self.scroll_offset + visible_slots]

        for i, srv in enumerate(visible_services):
            actual_idx = self.scroll_offset + i
            is_selected = (actual_idx == self.selected_idx)

            prefix = "-> " if is_selected else "   "
            run_symbol = "*" if srv["state"] == "Running" else " "

            # Startup-mode color
            color = {
                "Automatic":   GREEN,
                "Delayed":     CYAN,
                "Manual":      YELLOW,
                "Disabled":    RED,
                "Boot/System": MAGENTA,
            }.get(srv["mode"], RESET)

            # Tier flag [N] or 3 spaces
            tier = SERVICE_TIERS.get(srv["name"])
            tier_badge = f"{TIER_COLORS[tier]}[{tier}]{RESET}" if tier is not None else "   "

            # name_col is 26 chars — absorbs the 4-char "[N] " prefix (net zero width vs old 30-char)
            name_col = f"{run_symbol}{srv['name']}".ljust(26)
            max_desc_len = max(10, term_cols - 35)
            desc_col = srv["desc"][:max_desc_len]

            # Line 1: tier flag + name + description
            out.append(f"{prefix}{tier_badge} {color}{name_col} {desc_col}{RESET}\n")

            # Line 2: Requires + resource metrics
            dep_content = srv["dependencies"] if srv["dependencies"] else "None"
            if srv["state"] == "Running" and srv.get("metric_badge"):
                badge = srv["metric_badge"]
                avail_dep_space = term_cols - 6 - 12 - len(badge) - 2
                if avail_dep_space >= 8:
                    line2_content = f"      (Requires: {dep_content[:avail_dep_space]}) {badge}"
                elif term_cols >= len(badge) + 14:
                    line2_content = f"      (Req) {badge}"
                else:
                    line2_content = f"      {badge}"
            else:
                max_dep_len = max(5, term_cols - 19)
                line2_content = f"      (Requires: {dep_content[:max_dep_len]})"

            out.append(f"{color}{line2_content[:term_cols - 1]}{RESET}\n")

        frame = "".join(out).replace("\n", "\033[K\n") + "\033[J"
        sys.stdout.write(frame)
        sys.stdout.flush()

    def run(self):
        # Warn once if psutil is missing (metrics will be blank)
        if not HAS_PSUTIL:
            sys.stdout.write("\033[2J\033[H")
            sys.stdout.write(f"{YELLOW}Warning:{RESET} psutil is not installed — resource metrics will be unavailable.\n")
            sys.stdout.write("         Run:  pip install psutil\n\n")
            sys.stdout.write("Press any key to continue...\n")
            sys.stdout.flush()
            msvcrt.getch()

        self.load_services()
        self.render()

        while True:
            if msvcrt.kbhit():
                key = msvcrt.getch()

                if self.search_active:
                    self.handle_search_key(key)
                    self.render()
                    continue

                if key == b'/':
                    self.search_active = True
                    self.search_status = ""

                elif key in (b'\x00', b'\xe0'):
                    arrow = msvcrt.getch()
                    if arrow == b'H':  # Up
                        if self.selected_idx > 0:
                            self.selected_idx -= 1
                    elif arrow == b'P':  # Down
                        if self.selected_idx < len(self._view) - 1:
                            self.selected_idx += 1
                    elif arrow == b'?':  # F5 (0x3F) — force refresh
                        self._status_msg = "Refreshing..."
                        self.render()
                        self.load_services()

                elif key == b' ':
                    if self._view:
                        self.toggle_startup_mode(self._view[self.selected_idx])
                elif key.lower() == b's':
                    self.apply_sort(cycle=True)
                elif key.lower() == b'r' or key == b'\r':
                    if self._view:
                        self.toggle_run_state(self._view[self.selected_idx])
                elif key.lower() == b'd':
                    if self._view:
                        self.show_service_detail(self._view[self.selected_idx])
                elif key.lower() == b't':
                    # Cycle tier filter: None -> 1 -> 2 -> ... -> 8 -> None
                    if self._tier_filter is None:
                        self._tier_filter = 1
                    elif self._tier_filter < 8:
                        self._tier_filter += 1
                    else:
                        self._tier_filter = None
                    self._rebuild_view()
                    self.selected_idx = 0
                    self.scroll_offset = 0
                    label = {
                        1: "Core OS", 2: "Security", 3: "Networking", 4: "Shell & I/O",
                        5: "Updates", 6: "Peripherals/VMs", 7: "Enterprise/Legacy",
                        8: "Telemetry/Xbox",
                    }
                    if self._tier_filter is not None:
                        self._status_msg = f"Filter: Tier [{self._tier_filter}] {label[self._tier_filter]}  ({len(self._view)} services)"
                    else:
                        self._status_msg = f"Filter cleared — showing all {len(self._view)} services"

                elif key in SHIFT_SAVE_KEYS:  # SHIFT+1-5 to save
                    slot = SHIFT_SAVE_KEYS[key]
                    if self.save_profile(slot):
                        self._status_msg = f"Profile {slot} saved ({len(self.services)} services)"
                    else:
                        self._status_msg = f"Failed to save profile {slot}"
                elif key in LOAD_KEYS:  # 1-5 to load
                    slot = LOAD_KEYS[key]
                    self.load_profile(slot)

                elif key.lower() == b'q':
                    sys.stdout.write("\033[2J\033[H")
                    break

                self.render()

            elif self._pending_op:
                # Re-render on a timer while a start/stop operation is in progress
                time.sleep(0.15)
                self.render()
            else:
                # Idle — sleep to avoid burning CPU in a tight poll loop (~60 fps budget)
                time.sleep(0.016)


def is_admin():
    """Checks if the script is currently running with Administrator privileges."""
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        return False


if __name__ == "__main__":
    if not is_admin():
        if getattr(sys, 'frozen', False):
            # Frozen exe: re-launch itself through UAC. When run from the shell,
            # re-launching spawns a new console window; when launched by hand the
            # ShellExecute "runas" verb is enough to raise the UAC prompt.
            exe_path = os.path.abspath(sys.argv[0])
            ctypes.windll.shell32.ShellExecuteW(
                None, "runas", exe_path, None, None, 1
            )
        else:
            # Script: hand off to the interpreter running this file.
            exe_path = os.path.abspath(sys.argv[0])
            ctypes.windll.shell32.ShellExecuteW(
                None, "runas", sys.executable, f'"{exe_path}"', None, 1
            )
        sys.exit()

    tui = ServicesTUI()
    tui.run()
