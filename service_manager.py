"""
Windows Service Control Manager (SCM) Backend Module
Encapsulates PowerShell service inventory queries and `sc` configuration/state commands.
"""

import json
import subprocess
from typing import Any, Dict, List

CREATE_NO_WINDOW = 0x08000000

SC_MODE_MAP = {
    "Automatic": "auto",
    "Delayed": "delayed-auto",
    "Manual": "demand",
    "Disabled": "disabled",
}

STARTUP_CYCLE = {
    "Automatic": ("Delayed", "delayed-auto"),
    "Delayed": ("Manual", "demand"),
    "Manual": ("Disabled", "disabled"),
    "Disabled": ("Automatic", "auto"),
}

_PS_INVENTORY_CMD = (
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


class WindowsServiceManager:
    """Handles Windows service inventory retrieval and SCM state/startup-mode changes."""

    @staticmethod
    def normalize_start_mode(raw_mode: str) -> str:
        """Map raw Win32_Service StartMode values to TUI display modes."""
        mode = (raw_mode or "").lower()
        if mode == "auto":
            return "Automatic"
        if mode == "delayed":
            return "Delayed"
        if mode == "manual":
            return "Manual"
        if mode in ("boot", "system"):
            return "Boot/System"
        return "Disabled"

    @classmethod
    def parse_service_inventory(cls, raw_services: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Normalize raw PowerShell/CIM service records into TUI service dicts."""
        parsed: List[Dict[str, Any]] = []
        for srv in raw_services:
            parsed.append({
                "name": srv.get("Name", "Unknown"),
                "desc": (srv.get("Description") or srv.get("DisplayName") or "").replace("\n", " "),
                "state": srv.get("State", ""),
                "mode": cls.normalize_start_mode(srv.get("StartMode", "")),
                "dependencies": srv.get("Deps", ""),
            })
        return parsed

    def fetch_services(self) -> List[Dict[str, Any]]:
        """Query Windows services via PowerShell CIM and return normalized dicts."""
        result = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", _PS_INVENTORY_CMD],
            text=True,
            creationflags=CREATE_NO_WINDOW,
        )
        raw_services = json.loads(result)
        if isinstance(raw_services, dict):
            raw_services = [raw_services]
        return self.parse_service_inventory(raw_services)

    def set_startup_mode(self, name: str, mode: str, timeout: int = 10) -> None:
        """Configure a service's startup mode via `sc config`."""
        sc_mode = SC_MODE_MAP[mode]
        subprocess.check_call(
            ["sc", "config", name, "start=", sc_mode],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            timeout=timeout,
        )

    def set_run_state(self, name: str, action: str, timeout: int = 30) -> None:
        """Start or stop a Windows service via `sc start` / `sc stop`."""
        if action not in ("start", "stop"):
            raise ValueError(f"Unsupported service action: {action}")
        subprocess.check_call(
            ["sc", action, name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            timeout=timeout,
        )
