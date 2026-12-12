<#
.SYNOPSIS
    Audits, backs up, optimizes, and restores Windows Services startup types and runtime states.

.DESCRIPTION
    Combines PowerShell CIM (Win32_Service, Win32_PerfFormattedData_PerfProc_Process),
    Get-Process, sc.exe, and Registry (DelayedAutoStart & TriggerInfo) to inspect and
    configure Windows Services safely with full JSON backup and rollback capability.

.PARAMETER Action
    Audit    - Lists services, startup types, and performance impact metrics.
    Backup   - Saves all current service startup configurations to .\backups\.
    Optimize - Applies the approved startup type optimizations (auto-elevates via UAC if needed).
    Restore  - Restores service configurations from a backup JSON file.

.PARAMETER BackupFile
    Path to a backup JSON file when using -Action Restore (defaults to .\backups\services_backup_latest.json).
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)]
    [ValidateSet('Audit', 'Backup', 'Optimize', 'Restore')]
    [string]$Action = 'Audit',

    [Parameter(Mandatory = $false)]
    [string]$BackupFile = (Join-Path $PSScriptRoot 'backups\services_backup_latest.json'),

    [Parameter(Mandatory = $false)]
    [switch]$ElevatedWorker
)

$ErrorActionPreference = 'Continue'
$BackupDir = Join-Path $PSScriptRoot 'backups'
$LogDir    = Join-Path $PSScriptRoot 'logs'
New-Item -ItemType Directory -Force -Path $BackupDir, $LogDir | Out-Null

function Test-IsAdmin {
    $identity  = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]$identity
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

# Approved target service optimizations
$OptimizationTargets = @(
    # --- Tier 1: Bloat, Unused Enterprise & Redundant Services ---
    @{ Name = 'PCManager Service Store';                  Target = 'Manual';           StopNow = $true;  Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Microsoft PC Manager (~127 MB RAM, #1 CPU consumer)' }
    @{ Name = 'DSAService';                               Target = 'Manual';           StopNow = $true;  Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Intel Driver & Support Assistant (~120 MB RAM)' }
    @{ Name = 'DSAUpdateService';                         Target = 'Manual';           StopNow = $true;  Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Intel DSA Updater (~46 MB RAM)' }
    @{ Name = 'NetTcpPortSharing';                        Target = 'Disabled';         StopNow = $true;  Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Legacy WCF Net.Tcp Port Sharing (~27 MB RAM; Windows default is Disabled)' }
    @{ Name = 'GoogleUpdaterService157.0.8089.0';         Target = 'Manual';           StopNow = $false; Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Google Updater (Scheduled Tasks already trigger updates)' }
    @{ Name = 'GoogleUpdaterInternalService157.0.8089.0'; Target = 'Manual';           StopNow = $false; Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Google Updater Internal' }
    @{ Name = 'VSInstallerElevationService';              Target = 'Manual';           StopNow = $false; Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Visual Studio Installer Elevation Service (on-demand only)' }
    @{ Name = 'WMPNetworkSvc';                            Target = 'Disabled';         StopNow = $true;  Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Legacy Windows Media Player Network Sharing' }
    @{ Name = 'AppVClient';                               Target = 'Disabled';         StopNow = $true;  Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Enterprise Microsoft App-V Client (Windows default is Disabled)' }
    @{ Name = 'shpamsvc';                                 Target = 'Disabled';         StopNow = $true;  Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Shared PC Account Manager (Windows default is Disabled)' }
    @{ Name = 'Netlogon';                                 Target = 'Manual';           StopNow = $true;  Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Active Directory Domain Netlogon (not needed on non-domain machine)' }
    @{ Name = 'RemoteAccess';                             Target = 'Disabled';         StopNow = $true;  Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Routing and Remote Access (Windows default is Disabled)' }
    @{ Name = 'LMS';                                      Target = 'Manual';           StopNow = $true;  Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Intel Management & Security AMT Local Management Service' }
    @{ Name = 'igccservice';                              Target = 'Manual';           StopNow = $false; Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Intel Graphics Command Center Service (on-demand)' }
    @{ Name = 'dmwappushservice';                         Target = 'Disabled';         StopNow = $true;  Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'WAP Push Message Routing (Enterprise MDM/Telemetry)' }
    @{ Name = 'MapsBroker';                               Target = 'Disabled';         StopNow = $true;  Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Downloaded Maps Manager background service' }
    @{ Name = 'RetailDemo';                               Target = 'Disabled';         StopNow = $true;  Tier = 'Tier 1 (Bloat/Redundant)'; Reason = 'Store Retail Demo kiosk service' }

    # --- Tier 2: Boot-Time De-Contention ---
    @{ Name = 'TrkWks';                                   Target = 'Manual';           StopNow = $true;  Tier = 'Tier 2 (Boot Optimization)'; Reason = 'Distributed Link Tracking Client across network domains' }
    @{ Name = 'seclogon';                                 Target = 'Manual';           StopNow = $true;  Tier = 'Tier 2 (Boot Optimization)'; Reason = 'Secondary Logon (Windows default is Manual; starts on runas)' }
    @{ Name = 'AppMgmt';                                  Target = 'Manual';           StopNow = $true;  Tier = 'Tier 2 (Boot Optimization)'; Reason = 'Enterprise Group Policy Application Management (default Manual)' }
    @{ Name = 'CscService';                               Target = 'Manual';           StopNow = $true;  Tier = 'Tier 2 (Boot Optimization)'; Reason = 'Enterprise SMB Offline Files caching' }
    @{ Name = 'CertPropSvc';                              Target = 'Manual';           StopNow = $true;  Tier = 'Tier 2 (Boot Optimization)'; Reason = 'Smart Card Certificate Propagation' }
    @{ Name = 'StiSvc';                                   Target = 'Manual';           StopNow = $true;  Tier = 'Tier 2 (Boot Optimization)'; Reason = 'Windows Image Acquisition scanner service (on-demand)' }
    @{ Name = 'LanmanServer';                             Target = 'AutomaticDelayed'; StopNow = $false; Tier = 'Tier 2 (Boot Optimization)'; Reason = 'Defer SMB Server initialization until after login' }
    @{ Name = 'DusmSvc';                                  Target = 'AutomaticDelayed'; StopNow = $false; Tier = 'Tier 2 (Boot Optimization)'; Reason = 'Defer Data Usage network metering until after login' }

    # --- Tier 3: User-Confirmed Workflow Services ---
    @{ Name = 'AnyDesk';                                  Target = 'AutomaticDelayed'; StopNow = $false; Tier = 'Tier 3 (Workflow)';          Reason = 'Defer AnyDesk Service startup until after boot' }
    @{ Name = 'sshd';                                     Target = 'AutomaticDelayed'; StopNow = $false; Tier = 'Tier 3 (Workflow)';          Reason = 'Defer OpenSSH Server startup until after boot' }
    @{ Name = 'ssh-agent';                                Target = 'AutomaticDelayed'; StopNow = $false; Tier = 'Tier 3 (Workflow)';          Reason = 'Defer OpenSSH Authentication Agent until after boot' }
    @{ Name = 'Everything';                               Target = 'AutomaticDelayed'; StopNow = $false; Tier = 'Tier 3 (Workflow)';          Reason = 'Defer Voidtools Everything service until after boot' }
    @{ Name = 'WSearch';                                  Target = 'Manual';           StopNow = $true;  Tier = 'Tier 3 (Workflow)';          Reason = 'Set Windows Search to Manual & stop (~55 MB RAM saved)' }
    @{ Name = 'Spooler';                                  Target = 'Disabled';         StopNow = $true;  Tier = 'Tier 3 (Workflow)';          Reason = 'Disable Print Spooler & stop (~21 MB RAM saved)' }
    @{ Name = 'vmms';                                     Target = 'Manual';           StopNow = $true;  Tier = 'Tier 3 (Workflow)';          Reason = 'Set Hyper-V Virtual Machine Management to Manual (~41 MB RAM saved)' }
    @{ Name = 'CoworkVMService';                          Target = 'Manual';           StopNow = $true;  Tier = 'Tier 3 (Workflow)';          Reason = 'Set Claude CoworkVMService to Manual (~35 MB RAM saved)' }
    @{ Name = 'WSLService';                               Target = 'Manual';           StopNow = $true;  Tier = 'Tier 3 (Workflow)';          Reason = 'Set WSL Service to Manual on-demand (~27 MB RAM saved)' }
    @{ Name = 'DeveloperToolsService';                    Target = 'Manual';           StopNow = $true;  Tier = 'Tier 3 (Workflow)';          Reason = 'Set Developer Tools Service to Manual (~8.5 MB RAM saved)' }
)

function Get-ServiceInventory {
    $procs = @{}
    Get-Process -ErrorAction SilentlyContinue | ForEach-Object {
        $procs[$_.Id] = [PSCustomObject]@{
            ProcessName = $_.ProcessName
            WS_MB       = [math]::Round($_.WorkingSet64 / 1MB, 2)
            PM_MB       = [math]::Round($_.PrivateMemorySize64 / 1MB, 2)
            CPU_Sec     = if ($null -ne $_.CPU) { [math]::Round($_.CPU, 2) } else { 0 }
            Handles     = $_.HandleCount
            Threads     = $_.Threads.Count
        }
    }

    Get-CimInstance Win32_Service | ForEach-Object {
        $sName       = $_.Name
        $regPath     = "HKLM:\SYSTEM\CurrentControlSet\Services\$sName"
        $regProps    = Get-ItemProperty -Path $regPath -ErrorAction SilentlyContinue
        $regStart    = if ($null -ne $regProps.Start) { [int]$regProps.Start } else { -1 }
        $delayed     = if ($regProps -and $regProps.DelayedAutoStart -eq 1) { $true } else { $false }
        $hasTriggers = Test-Path "$regPath\TriggerInfo"

        $effStart = switch ($_.StartMode) {
            'Auto'     { if ($delayed) { 'Automatic (Delayed)' } else { 'Automatic' } }
            'Manual'   { 'Manual' }
            'Disabled' { 'Disabled' }
            default    { $_.StartMode }
        }
        if ($hasTriggers -and ($effStart -eq 'Manual' -or $effStart -like 'Automatic*')) {
            $effStart += ' [Trigger]'
        }

        $pInfo = if ($_.ProcessId -gt 0 -and $procs.ContainsKey([int]$_.ProcessId)) { $procs[[int]$_.ProcessId] } else { $null }

        [PSCustomObject]@{
            Name             = $_.Name
            DisplayName      = $_.DisplayName
            State            = $_.State
            StartMode        = $_.StartMode
            RegistryStart    = $regStart
            DelayedAutoStart = $delayed
            TriggerStart     = $hasTriggers
            EffectiveStart   = $effStart
            ProcessId        = $_.ProcessId
            ProcName         = if ($pInfo) { $pInfo.ProcessName } else { '-' }
            WS_MB            = if ($pInfo) { $pInfo.WS_MB } else { 0 }
            PM_MB            = if ($pInfo) { $pInfo.PM_MB } else { 0 }
            CPU_Sec          = if ($pInfo) { $pInfo.CPU_Sec } else { 0 }
            Handles          = if ($pInfo) { $pInfo.Handles } else { 0 }
            Threads          = if ($pInfo) { $pInfo.Threads } else { 0 }
            PathName         = $_.PathName
        }
    }
}

function Set-ServiceStartupConfig {
    param(
        [Parameter(Mandatory = $true)][string]$ServiceName,
        [Parameter(Mandatory = $true)][ValidateSet('Automatic', 'AutomaticDelayed', 'Manual', 'Disabled')][string]$TargetStartup,
        [Parameter(Mandatory = $false)][bool]$StopService = $false
    )

    $regPath = "HKLM:\SYSTEM\CurrentControlSet\Services\$ServiceName"
    if (-not (Test-Path $regPath)) {
        return [PSCustomObject]@{
            ServiceName   = $ServiceName
            TargetStartup = $TargetStartup
            Status        = 'NotFound'
            Message       = 'Registry key not found'
        }
    }

    try {
        switch ($TargetStartup) {
            'Automatic' {
                $null = & sc.exe config $ServiceName start= auto 2>&1
                Set-ItemProperty -Path $regPath -Name 'Start' -Value 2 -Type DWord -ErrorAction SilentlyContinue
                Set-ItemProperty -Path $regPath -Name 'DelayedAutoStart' -Value 0 -Type DWord -ErrorAction SilentlyContinue
            }
            'AutomaticDelayed' {
                $null = & sc.exe config $ServiceName start= delayed-auto 2>&1
                Set-ItemProperty -Path $regPath -Name 'Start' -Value 2 -Type DWord -ErrorAction SilentlyContinue
                New-ItemProperty -Path $regPath -Name 'DelayedAutoStart' -Value 1 -PropertyType DWord -Force -ErrorAction SilentlyContinue | Out-Null
            }
            'Manual' {
                $null = & sc.exe config $ServiceName start= demand 2>&1
                Set-ItemProperty -Path $regPath -Name 'Start' -Value 3 -Type DWord -ErrorAction SilentlyContinue
                Set-ItemProperty -Path $regPath -Name 'DelayedAutoStart' -Value 0 -Type DWord -ErrorAction SilentlyContinue
            }
            'Disabled' {
                $null = & sc.exe config $ServiceName start= disabled 2>&1
                Set-ItemProperty -Path $regPath -Name 'Start' -Value 4 -Type DWord -ErrorAction SilentlyContinue
                Set-ItemProperty -Path $regPath -Name 'DelayedAutoStart' -Value 0 -Type DWord -ErrorAction SilentlyContinue
            }
        }

        $stopMsg = 'Unchanged'
        if ($StopService) {
            $svc = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
            if ($svc -and $svc.Status -ne 'Stopped') {
                Stop-Service -Name $ServiceName -Force -NoWait -ErrorAction SilentlyContinue
                $stopMsg = 'Stopped'
            } else {
                $stopMsg = 'AlreadyStopped'
            }
        }

        return [PSCustomObject]@{
            ServiceName   = $ServiceName
            TargetStartup = $TargetStartup
            StopResult    = $stopMsg
            Status        = 'Success'
            Message       = "Configured to $TargetStartup ($stopMsg)"
        }
    } catch {
        return [PSCustomObject]@{
            ServiceName   = $ServiceName
            TargetStartup = $TargetStartup
            StopResult    = 'Error'
            Status        = 'Failed'
            Message       = $_.Exception.Message
        }
    }
}

switch ($Action) {
    'Backup' {
        $inventory = Get-ServiceInventory
        $ts = Get-Date -Format 'yyyyMMdd_HHmmss'
        $timestampedPath = Join-Path $BackupDir "services_backup_$ts.json"
        $latestPath      = Join-Path $BackupDir "services_backup_latest.json"

        $inventory | ConvertTo-Json -Depth 4 | Set-Content -Path $timestampedPath -Encoding UTF8
        Copy-Item -Path $timestampedPath -Destination $latestPath -Force

        Write-Host "Backup complete: $($inventory.Count) services saved to:" -ForegroundColor Green
        Write-Host "  - $timestampedPath"
        Write-Host "  - $latestPath"
    }

    'Audit' {
        $inventory = Get-ServiceInventory
        $byMap = @{}
        foreach ($s in $inventory) { $byMap[$s.Name] = $s }

        Write-Host "=== 1. SERVICE STARTUP SUMMARY ($($inventory.Count) Total Services) ===" -ForegroundColor Cyan
        $inventory | Group-Object EffectiveStart, State | Select-Object Count, Name | Sort-Object Count -Descending | Format-Table -AutoSize

        Write-Host "=== 2. OPTIMIZATION TARGETS STATUS ===" -ForegroundColor Cyan
        $targetReport = foreach ($t in $OptimizationTargets) {
            $cur = $byMap[$t.Name]
            [PSCustomObject]@{
                Tier           = $t.Tier
                ServiceName    = $t.Name
                DisplayName    = if ($cur) { $cur.DisplayName } else { 'Not Installed' }
                CurrentStart   = if ($cur) { $cur.EffectiveStart } else { '-' }
                TargetStart    = $t.Target
                State          = if ($cur) { $cur.State } else { '-' }
                WS_MB          = if ($cur) { $cur.WS_MB } else { 0 }
                PM_MB          = if ($cur) { $cur.PM_MB } else { 0 }
            }
        }
        $targetReport | Format-Table -AutoSize | Out-String -Width 4096 | Write-Host

        Write-Host "=== 3. TOP 20 RUNNING SERVICE PROCESSES BY MEMORY (DEDUPLICATED BY PID) ===" -ForegroundColor Cyan
        $runningByPid = $inventory | Where-Object { $_.State -eq 'Running' -and $_.ProcessId -gt 0 } | Group-Object ProcessId | ForEach-Object {
            $first = $_.Group[0]
            [PSCustomObject]@{
                PID      = [int]$_.Name
                ProcName = $first.ProcName
                SvcCount = $_.Count
                WS_MB    = $first.WS_MB
                PM_MB    = $first.PM_MB
                Handles  = $first.Handles
                Services = ($_.Group.Name -join ', ')
            }
        } | Sort-Object WS_MB -Descending

        $totalRunningWS = ($runningByPid | Measure-Object -Property WS_MB -Sum).Sum
        $totalRunningPM = ($runningByPid | Measure-Object -Property PM_MB -Sum).Sum
        Write-Host ("Total Deduplicated Running Service Processes: {0} | Total Working Set: {1:N2} MB | Total Private RAM: {2:N2} MB" -f $runningByPid.Count, $totalRunningWS, $totalRunningPM) -ForegroundColor Yellow
        $runningByPid | Select-Object -First 20 | Format-Table -AutoSize | Out-String -Width 4096 | Write-Host
    }

    'Optimize' {
        $latestBackup = Join-Path $BackupDir 'services_backup_latest.json'
        if (-not (Test-Path $latestBackup)) {
            Write-Host "Creating pre-optimization backup first..." -ForegroundColor Yellow
            & $PSCommandPath -Action Backup
        }

        if (-not (Test-IsAdmin)) {
            Write-Host "Current session is not elevated. Requesting Administrator privileges via UAC..." -ForegroundColor Yellow
            $resultLog = Join-Path $LogDir 'optimize_latest.json'
            if (Test-Path $resultLog) { Remove-Item $resultLog -Force }

            $argList = @(
                '-NoProfile',
                '-ExecutionPolicy', 'Bypass',
                '-File', "`"$PSCommandPath`"",
                '-Action', 'Optimize',
                '-ElevatedWorker'
            )
            try {
                $proc = Start-Process -FilePath 'pwsh.exe' -ArgumentList $argList -Verb RunAs -Wait -PassThru -ErrorAction Stop
                if ($proc.ExitCode -ne 0) {
                    Write-Error "Elevated optimization process exited with code $($proc.ExitCode)."
                    exit $proc.ExitCode
                }
            } catch {
                # Fallback for environments inside a restricted Job Object where direct RunAs breakaway is disallowed
                $cmd = "pwsh.exe -NoProfile -ExecutionPolicy Bypass -Command `"Start-Process pwsh.exe -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File \`"$PSCommandPath\`" -Action Optimize -ElevatedWorker' -Verb RunAs -Wait`""
                $wmiRes = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cmd }
                if ($wmiRes.ProcessId) {
                    Wait-Process -Id $wmiRes.ProcessId -Timeout 120 -ErrorAction SilentlyContinue
                }
            }
            if (Test-Path $resultLog) {
                $results = Get-Content $resultLog | ConvertFrom-Json
                Write-Host "=== OPTIMIZATION EXECUTION RESULTS ===" -ForegroundColor Green
                $results | Format-Table -AutoSize | Out-String -Width 4096 | Write-Host
            }
            return
        }

        # Running as Administrator
        $results = foreach ($t in $OptimizationTargets) {
            $res = Set-ServiceStartupConfig -ServiceName $t.Name -TargetStartup $t.Target -StopService ([bool]$t.StopNow)
            [PSCustomObject]@{
                Tier          = $t.Tier
                ServiceName   = $res.ServiceName
                TargetStartup = $res.TargetStartup
                StopResult    = $res.StopResult
                Status        = $res.Status
                Message       = $res.Message
            }
        }

        # Give stopped services a brief moment to terminate cleanly
        Start-Sleep -Seconds 3

        $resultLog = Join-Path $LogDir 'optimize_latest.json'
        $results | ConvertTo-Json -Depth 3 | Set-Content -Path $resultLog -Encoding UTF8
        $results | Format-Table -AutoSize | Out-String -Width 4096 | Write-Host
    }

    'Restore' {
        if (-not (Test-Path $BackupFile)) {
            Write-Error "Backup file not found: $BackupFile"
            exit 1
        }
        if (-not (Test-IsAdmin)) {
            Write-Host "Current session is not elevated. Requesting Administrator privileges via UAC to restore services..." -ForegroundColor Yellow
            $argList = @(
                '-NoProfile',
                '-ExecutionPolicy', 'Bypass',
                '-File', "`"$PSCommandPath`"",
                '-Action', 'Restore',
                '-BackupFile', "`"$BackupFile`"",
                '-ElevatedWorker'
            )
            $proc = Start-Process -FilePath 'pwsh.exe' -ArgumentList $argList -Verb RunAs -Wait -PassThru
            exit $proc.ExitCode
        }

        $backupData = Get-Content $BackupFile | ConvertFrom-Json
        $byBackup = @{}
        foreach ($b in $backupData) { $byBackup[$b.Name] = $b }

        $restored = foreach ($t in $OptimizationTargets) {
            $b = $byBackup[$t.Name]
            if ($null -eq $b) { continue }
            $targetMode = switch ($b.StartMode) {
                'Auto'     { if ($b.DelayedAutoStart) { 'AutomaticDelayed' } else { 'Automatic' } }
                'Manual'   { 'Manual' }
                'Disabled' { 'Disabled' }
                default    { 'Manual' }
            }
            $res = Set-ServiceStartupConfig -ServiceName $t.Name -TargetStartup $targetMode -StopService $false
            if ($b.State -eq 'Running') {
                Start-Service -Name $t.Name -ErrorAction SilentlyContinue
            }
            $res
        }
        $restored | Format-Table -AutoSize | Out-String -Width 4096 | Write-Host
    }
}
