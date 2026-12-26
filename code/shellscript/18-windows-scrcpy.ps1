# Resolve tools from PATH so the launcher follows the active PowerShell environment.
$defaultPort = 5555
$identifierProperties = 'ro.board.platform', 'ro.product.board', 'ro.product.device'
$defaultProfile = @{
    Width = 640
    Height = 1400
    Keyboard = 'disabled'
    Video = @('--max-size=1280', '--max-fps=60', '--video-bit-rate=3M', '--print-fps', '--render-driver=opengl')
}
$profiles = @{
    rk356x = @{ Width = 1080; Height = 608; Keyboard = 'uhid'; Video = @() }
}

$show = $false
$device = $null
foreach ($arg in $args) {
    switch ($arg) {
        { $_ -in '-h', '--help' } {
            'Usage: monitor [--show] [IP_ADDRESS[:PORT]]'
            'Select an online ADB device or connect to the supplied address.'
            '--show  Print the configuration without connecting or starting scrcpy.'
            return
        }
        '--show' { $show = $true }
        default {
            if ($device -or $arg -like '-*') { throw 'Usage: monitor [--show] [IP_ADDRESS[:PORT]]' }
            $device = [string]$arg
        }
    }
}
$adbPath = (Get-Command adb.exe -CommandType Application -TotalCount 1 -ErrorAction Stop).Source
$scrcpyPath = (Get-Command scrcpy.exe -CommandType Application -TotalCount 1 -ErrorAction SilentlyContinue).Source
if (!$show -and !$scrcpyPath) { throw 'scrcpy.exe not found in PATH.' }

function Get-MonitorDevices {
    $client = [Diagnostics.Process]::new()
    $client.StartInfo.FileName = $adbPath
    $client.StartInfo.Arguments = 'devices -l'
    $client.StartInfo.UseShellExecute = $false
    $client.StartInfo.RedirectStandardOutput = $true
    try {
        $null = $client.Start()
        $output = $client.StandardOutput.ReadToEndAsync()
        if (!$client.WaitForExit(1000)) {
            Write-Host 'Waiting for adb devices...'
            if (!$client.WaitForExit(7000)) {
                $client.Kill()
                throw 'adb devices timed out after 8 seconds. The shared ADB server may be stalled.'
            }
        }
        if ($client.ExitCode) { throw "adb devices failed (exit $($client.ExitCode))." }
        $output.GetAwaiter().GetResult() -split '\r?\n'
    } finally {
        $client.Dispose()
    }
}

function Select-MonitorDevice {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    # USB registration may finish just after the ADB server starts.
    for ($attempt = 0; $attempt -le 10; $attempt++) {
        $online = @(Get-MonitorDevices | Where-Object { $_ -match '^\S+\s+device(?:\s|$)' })
        if ($online.Count -or $show -or $attempt -eq 10 -or $timer.ElapsedMilliseconds -ge 5000) { break }
        if (!$attempt) { Write-Host 'Waiting for device registration...' }
        Start-Sleep -Milliseconds 200
    }
    Write-Host "ADB device scan: $($timer.ElapsedMilliseconds) ms"
    if (!$online.Count) { return }
    if ($online.Count -eq 1) { return ($online[0] -split '\s+')[0] }

    Write-Host 'Available ADB devices:'
    for ($i = 0; $i -lt $online.Count; $i++) {
        Write-Host "  $($i + 1)) $($online[$i])"
    }
    while ($true) {
        $choice = Read-Host "Select a device [1-$($online.Count)]"
        if (!$choice) { throw 'Device selection cancelled.' }
        if ($choice -match '^[1-9]\d*$' -and [long]$choice -le $online.Count) {
            return ($online[[int]$choice - 1] -split '\s+')[0]
        }
        Write-Host 'Invalid device number.'
    }
}

function Get-MonitorIdentifier {
    foreach ($property in $identifierProperties) {
        $value = & $adbPath -s $device shell getprop $property 2>$null
        if ($LASTEXITCODE) { return }
        if ($value -and $value -ne 'unknown') { return $value.Trim() }
    }
}

$previous = @{}
foreach ($name in 'ADB', 'ADB_MDNS', 'ADB_MDNS_OPENSCREEN', 'ADB_MDNS_AUTO_CONNECT') {
    $previous[$name] = [Environment]::GetEnvironmentVariable($name)
}
try {
    $env:ADB = $adbPath
    $env:ADB_MDNS = '0'
    $env:ADB_MDNS_OPENSCREEN = '0'
    $env:ADB_MDNS_AUTO_CONNECT = '0'
    Write-Host "Using ADB: $adbPath"
    if ($device) {
        if ($device -notmatch ':') { $device += ":$defaultPort" }
        if (!$show) {
            & $adbPath connect $device
            if ($LASTEXITCODE) { throw "ADB connection failed: $device" }
        }
        Write-Host "Using supplied IP address: $device"
    } else {
        $device = Select-MonitorDevice
        if ($device) { Write-Host "Using connected device: $device" }
        elseif (!$show) { throw 'No online ADB device. Connect or authorize a device, or supply an IP address.' }
    }

    $identifier = if ($device) { Get-MonitorIdentifier }
    if (!$identifier) { $identifier = '<unknown>' }
    Write-Host "Detected device identifier: $identifier"
    $config = $defaultProfile
    if ($profiles.ContainsKey($identifier)) {
        $config = $profiles[$identifier]
        Write-Host "Using device profile: $identifier"
    } else {
        Write-Host 'Using default configuration.'
    }

    if (!$device) { $device = '<none>' }
    $options = @(
        '--serial', $device, "--keyboard=$($config.Keyboard)"
        '--turn-screen-off', '--stay-awake', '--no-audio', '--no-audio-playback'
        "--window-width=$($config.Width)", "--window-height=$($config.Height)"
    ) + $config.Video

    if ($show) {
        "Default port: $defaultPort"
        "Identifier properties: $($identifierProperties -join ', ')"
        "Default profile: $($defaultProfile | ConvertTo-Json -Compress)"
        "Device profiles: $($profiles | ConvertTo-Json -Depth 4 -Compress)"
        "Resolved profile: $($config | ConvertTo-Json -Compress)"
        "scrcpy: $scrcpyPath"
        "scrcpy --serial ""$device"" $($options[2..($options.Count - 1)] -join ' ')"
        return
    }
    if ($options -notcontains '--print-fps') {
        & $scrcpyPath @options
        return
    }

    $fpsWidth = 0
    try {
        & $scrcpyPath @options 2>&1 | ForEach-Object {
            $line = [string]$_
            if ($line -match '^INFO:\s+(\d+ fps(?:\s+\(\+\d+ frames? skipped\))?)\s*$') {
                if (![Console]::IsOutputRedirected) {
                    $status = $Matches[1]
                    [Console]::Write("`r" + $status.PadRight($fpsWidth))
                    $fpsWidth = $status.Length
                }
            } else {
                if ($fpsWidth) {
                    [Console]::Write("`r" + (' ' * $fpsWidth) + "`r")
                    $fpsWidth = 0
                }
                Write-Output $line
            }
        }
    } finally {
        if ($fpsWidth) { [Console]::WriteLine() }
    }
} finally {
    foreach ($name in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previous[$name])
    }
}
