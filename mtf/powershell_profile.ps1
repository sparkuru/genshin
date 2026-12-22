$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[Console]::InputEncoding = $utf8NoBom
[Console]::OutputEncoding = $utf8NoBom
$OutputEncoding = $utf8NoBom
$env:LANG = "C.UTF-8"
$env:LC_ALL = "C.UTF-8"

$home_path = "d:/home"
$lang_base_path = "d:/lang"
$bin_base_path = "d:/bin"
$software_base_path = "d:/software"
$sec_base_path = "d:/sec"
$repo_base_path = "d:/repo"

# app export
###################### lang ######################
$GRADLEPATH = "$lang_base_path/java/gradle-8.7/bin"
$MINGW64PATH = "$lang_base_path/mingw64/bin"
$NODEJSPATH = "$lang_base_path/node"

$env:PIP_CACHE_DIR = "$lang_base_path/python/pip-cache"

###################### bin ######################
$PANDOCPATH = "$bin_base_path/pandoc"
$BTOPPATH = "$bin_base_path/btop4win"
$FDPATH = "$bin_base_path/fd"
$FFMPEGPATH = "$bin_base_path/ffmpeg/bin"
$FZFPATH = "$bin_base_path/fzf"
$GITPATH = "$bin_base_path/git/cmd"
$GITUSRPATH = "$bin_base_path/git/usr/bin"
$GSUDOPATH = "$bin_base_path/gsudo"
$RIPGREPPATH = "$bin_base_path/ripgrep"
$SCRCPYPATH = "$bin_base_path/scrcpy"
$TREEPATH = "$bin_base_path/tree/bin"
$VIMPATH = "$bin_base_path/vim/vim90"

$env:GIT_EDITOR = "$VIMPATH/vim.exe"
$env:FZF_DEFAULT_COMMAND = "rg --files"
$env:FZF_DEFAULT_OPTS = "-m --reverse --border --ansi --preview '$GITUSRPATH/head.exe -n 500 -- {}'"

###################### software ######################
$NOTEPAD4PATH = "$software_base_path/notepad4"
$POTPLAYERPATH = "$software_base_path/potplayer"
$SUMATRAPATH = "$software_base_path/sumatra-pdf"
$TYPORAPATH = "$software_base_path/typora"
$WINDTERMPATH = "$software_base_path/WindTerm"
$XNVIEWPATH = "$software_base_path/xnview"

Set-Alias play PotPlayerMini64
Set-Alias np Notepad4
Set-Alias pdf sumatrapdf
Set-Alias img xnviewmp

###################### sec ######################
$ADBPATH = "$sec_base_path/android/android-platform-tool"
$BURPSUITEPATH = "$sec_base_path/burpsuite"
$FRIDAPATH = "$sec_base_path/frida"
$IDAPATH = "$sec_base_path/ida"
$JADXPATH = "$sec_base_path/jadx"
$WINHEXPATH = "$sec_base_path/winhex"
$WIRESHARKPATH = "$sec_base_path/wireshark"

# Prefer platform-tools over the adb bundled with scrcpy.
$profilePaths = @(
    $GRADLEPATH, $MINGW64PATH, $NODEJSPATH,
    $PANDOCPATH, $BTOPPATH, $FDPATH, $FFMPEGPATH, $FZFPATH,
    $GITPATH, $GSUDOPATH, $RIPGREPPATH, $ADBPATH,
    $SCRCPYPATH, $TREEPATH, $VIMPATH,
    $NOTEPAD4PATH, $POTPLAYERPATH, $SUMATRAPATH, $TYPORAPATH, $WINDTERMPATH, $XNVIEWPATH,
    $BURPSUITEPATH, $FRIDAPATH, $IDAPATH, $JADXPATH, $WINHEXPATH, $WIRESHARKPATH
)
$knownPaths = $env:Path.Replace('\', '/').Split(';') -replace '/+$', ''
foreach ($profileDir in $profilePaths) {
    if ($profileDir -notin $knownPaths -and (Test-Path -LiteralPath $profileDir -PathType Container)) {
        $env:Path = $env:Path.TrimEnd(';') + ";$profileDir"
        $knownPaths += $profileDir
    }
}

Set-Alias winhex xwforensics64
Set-Alias wireshark WiresharkPortable64

# proxy export
$proxy_host = "198.18.0.1"
$proxy_port = "1080"
# $env:http_proxy="http://${proxy_host}:${proxy_port}"
# $env:https_proxy="http://${proxy_host}:${proxy_port}"

# agent cli env
if (Test-Path "$HOME/.config/.agent-envs.ps1") {
    . "$HOME/.config/.agent-envs.ps1"
}

# Replace built-in aliases with the Python wrappers.
Remove-Item Alias:ls, Alias:md -ErrorAction SilentlyContinue

# Alias diy
Set-Alias touch "$GITUSRPATH/touch.exe"
Set-Alias grep "$GITUSRPATH/grep.exe"
Set-Alias sed "$GITUSRPATH/sed.exe"
Set-Alias awk "$GITUSRPATH/awk.exe"
Set-Alias wc "$GITUSRPATH/wc.exe"
Set-Alias head "$GITUSRPATH/head.exe"
Set-Alias tail "$GITUSRPATH/tail.exe"
Set-Alias p ipython
Set-Alias mgmt compmgmt.msc
Set-Alias sudo gsudo

# diy script
function poweroff { Stop-Computer }
function reboot { Restart-Computer }

$project_genshin_path = "$repo_base_path/04-flyMe2theStar/03-genshin"
$genshin_python = "$project_genshin_path/code/python"
function password { python -X utf8 "$genshin_python/08-password-generator.py" @args }
function rename { python -X utf8 "$genshin_python/14-rename.py" @args }
function encrypt { python -X utf8 "$genshin_python/02-ez-encrypt.py" @args }
function cx { python -X utf8 "$genshin_python/09-ip-status.py" @args }
function hftp { python -X utf8 "$genshin_python/16-hftp.py" @args }
function treec { python -X utf8 "$genshin_python/15-tree-creator.py" @args }
function tldr { python -X utf8 "$genshin_python/19-tldr.py" --config-dir "$repo_base_path/25-tldr" @args }
function request2curl {
    if ($MyInvocation.ExpectingInput) { $input | python -X utf8 "$genshin_python/23-http-request-to-curl.py" @args }
    else { python -X utf8 "$genshin_python/23-http-request-to-curl.py" @args }
}
function md {
    if ($MyInvocation.ExpectingInput) { $input | python -X utf8 "$genshin_python/24-markdown-tool.py" @args }
    else { python -X utf8 "$genshin_python/24-markdown-tool.py" @args }
}
function t2i {
    if ($MyInvocation.ExpectingInput) { $input | python -X utf8 "$genshin_python/17-text-render.py" @args }
    else { python -X utf8 "$genshin_python/17-text-render.py" @args }
}
function encoder {
    if ($MyInvocation.ExpectingInput) { $input | python -X utf8 "$genshin_python/26-ez-encoder.py" @args }
    else { python -X utf8 "$genshin_python/26-ez-encoder.py" @args }
}
function md2docx {
    # Use the local template and postprocessor without changing the working directory.
    $launcher = @"
import sys
from pathlib import Path
root = Path(sys.argv.pop(1))
sys.path.insert(0, str(root / "tsuki/19-pandoc"))
import md2docx
md2docx.LOCAL_REPO_PATH = root
sys.argv[0] = md2docx.__file__
sys.exit(md2docx.main())
"@
    python -X utf8 -c $launcher $project_genshin_path @args
}
function ls { python -X utf8 "$genshin_python/12-ls-alh.py" @args }
function l { ls --all @args }
function ll { ls --all @args }
function la { ls --all @args }
function lt { ls --all -s time @args }
function lss { ls --all -s size @args }

function repo { Set-Location -LiteralPath $repo_base_path }
function genshin { Set-Location -LiteralPath $project_genshin_path }
function task {
    if (!(Test-Path -LiteralPath .trellis/scripts/task.py -PathType Leaf)) {
        Write-Error "No .trellis/scripts/task.py in $PWD"
        return
    }
    python -X utf8 .trellis/scripts/task.py @args
}

# Command shortcuts
Set-Alias c Clear-Host
function x { curl.exe -f @args }
function xi { curl.exe -I -sfL @args }
function xl { curl.exe -sfL @args }
function _curl {
    if ($args.Count -ne 2) { Write-Error "usage: _curl <output_path> <url>"; return }
    curl.exe --create-dirs -fL -o $args[0] -- $args[1]
}
function less {
    if ($MyInvocation.ExpectingInput) { $input | & "$GITUSRPATH/less.exe" -N @args }
    else { & "$GITUSRPATH/less.exe" -N @args }
}
function count {
    if ($MyInvocation.ExpectingInput) { $input | & "$GITUSRPATH/wc.exe" -l @args }
    else { & "$GITUSRPATH/wc.exe" -l @args }
}
function 7za {
    $sevenZip = Get-Command 7z.exe -CommandType Application -ErrorAction Ignore | Select-Object -First 1
    if (!$sevenZip) { Write-Error "7za requires 7z.exe on PATH"; return }
    & $sevenZip.Source a -r -t7z -mx=9 -m0=lzma2 -mfb=273 -md=32m -ms=on -mhe=on @args
}
function size { & "$GITUSRPATH/du.exe" -abh --time -d 1 @args }
function rcp { & "$bin_base_path/cwrsync/bin/rsync.exe" -avz --progress @args }
function ima { Get-Date -Format 'yyyy-MM-dd-HHmmss' }
function random { [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(16)).ToLowerInvariant() }
function ipa { Get-NetIPAddress | Select-Object InterfaceAlias, IPAddress, PrefixLength }
function nsp { netstat.exe -ano }
function path {
    foreach ($item in $args) { $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($item) }
}
function w2u {
    foreach ($item in $args) {
        $item.Replace('\', '/') -replace '^([a-zA-Z]):', { '/' + $_.Groups[1].Value.ToLowerInvariant() }
    }
}
function md5 {
    if (!$args.Count) { Write-Error "usage: md5 <string|file> ..."; return }
    foreach ($item in $args) {
        $digest = if ($item -and (Test-Path -LiteralPath $item -PathType Leaf -ErrorAction Ignore)) {
            (Get-FileHash -LiteralPath $item -Algorithm MD5).Hash
        } else {
            [Convert]::ToHexString([Security.Cryptography.MD5]::HashData([Text.Encoding]::UTF8.GetBytes([string]$item)))
        }
        "$item : $($digest.ToLowerInvariant())"
    }
}

function fp {
    $fuzzy = $args[0] -eq "-f"
    $name = $args[[int]$fuzzy]
    if (!$name -or $name -eq "-h") { "usage: fp [-f] <directory_name>"; return }
    $dir = Get-Item -LiteralPath .
    while ($dir) {
        if ($dir.Name -eq $name -or ($fuzzy -and $dir.Name.Contains($name, [StringComparison]::OrdinalIgnoreCase))) {
            return $dir.FullName
        }
        $dir = $dir.Parent
    }
    Write-Error "directory not found: $name"
}
function tsh {
    foreach ($item in $args) {
        $file = path $item
        if (!(Test-Path -LiteralPath $file)) {
            [IO.File]::Open($file, 'CreateNew').Dispose()
            $file
        }
    }
}
function find_comment {
    $pattern = '"""[\s\S]*?"""|^[ \t]*#(?![ \t]*(?:-\*- coding: utf-8 -\*-|!/bin/|!/usr/bin/env bash|(?:include|define|ifdef|ifndef|endif|pragma|elif|else|if|undef|error|warning)\b)).*'
    if ($args[0] -eq "sp") { return $pattern }
    if (!$args.Count) { $args = @(".") }
    rg --line-number --with-filename --pcre2 --multiline $pattern @args
}

# Inspect definitions from this profile, even when testing the repository copy.
$genshin_profile = $PSCommandPath
function show_all_custom_functions {
    Get-ChildItem Function: | Where-Object { $_.ScriptBlock.File -eq $genshin_profile } | Sort-Object Name | Select-Object -ExpandProperty Name
}
function show_function {
    if (!$args.Count) { "usage: show_function <function_name>"; return }
    (Get-Command -Name $args[0] -CommandType Function -ErrorAction Stop).ScriptBlock.Ast.Extent.Text
}
function cmd {
    if ($args.Count) { cmd.exe @args; return }
    $names = Select-String -LiteralPath $genshin_profile -Pattern '^Set-Alias (\S+)' |
        ForEach-Object { $_.Matches[0].Groups[1].Value }
    Get-Alias -Name $names | Sort-Object Name | Select-Object Name, Definition
}

function pve { ssh pve-wkyuu }

function sshx {
    $usage = 'Usage: sshx </path/to/ssh.json> | sshx {create|connect} [/path/to/ssh.json]'
    $action = $args[0]
    $file = if ($args[1]) { $args[1] } else { './ssh.json' }
    if ($args.Count -eq 1 -and $action -like '*.json') {
        $file = $action
        $action = 'connect'
    }
    if ($args.Count -gt 2) { throw $usage }
    if ($action -in '-h','--help') { return $usage }
    if ($action -notin 'create','connect') { throw $usage }

    $ErrorActionPreference = 'Stop'
    $path = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($file)
    $dir = [IO.Path]::GetDirectoryName($path)
    if ($action -eq 'create') {
        if (Test-Path -LiteralPath $path) { throw "File already exists: $path" }
        $null = [IO.Directory]::CreateDirectory($dir)
        $info = [IO.FileInfo]::new($path)
        if ($IsWindows) {
            $owner = [Security.Principal.WindowsIdentity]::GetCurrent().User
            $acl = [Security.AccessControl.FileSecurity]::new()
            $acl.SetAccessRuleProtection($true, $false)
            $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new($owner, 'FullControl', 'Allow'))
            $stream = [IO.FileSystemAclExtensions]::Create($info, 'CreateNew', 'Write', 'None', 4096, 'None', $acl)
        } else {
            $options = [IO.FileStreamOptions]::new()
            $options.Mode = 'CreateNew'
            $options.Access = 'Write'
            $options.UnixCreateMode = 'UserRead, UserWrite'
            $stream = $info.Open($options)
        }
        try {
            $template = [ordered]@{host=''; port=22; user=''; crendential=''; pass=''; jump=''}
            $bytes = [Text.Encoding]::UTF8.GetBytes(($template | ConvertTo-Json) + [Environment]::NewLine)
            $stream.Write($bytes, 0, $bytes.Length)
        } finally { $stream.Dispose() }
        return $path
    }

    $info = Get-Item -LiteralPath $path -Force
    if ($info -isnot [IO.FileInfo] -or ($info.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Expected a regular SSH configuration file: $path"
    }
    if ($IsWindows) {
        $sid = [Security.Principal.SecurityIdentifier]
        $owner = [Security.Principal.WindowsIdentity]::GetCurrent().User
        $acl = Get-Acl -LiteralPath $path
        $others = $acl.GetAccessRules($true, $true, $sid) | Where-Object {
            $_.AccessControlType -eq 'Allow' -and $_.IdentityReference -ne $owner -and
            $_.IdentityReference.Value -notin 'S-1-5-18','S-1-5-32-544'
        }
        if ($acl.GetOwner($sid) -ne $owner -or $others) { throw "Expected a private file owned by you: $path" }
    } else {
        $mode = if ($IsMacOS) { stat -f '%u:%Lp' $path } else { stat -c '%u:%a' -- $path }
        if ($mode -notin "$(id -u):600","$(id -u):400") { throw "Expected a file owned by you (600 or 400): $path" }
    }

    try {
        $config = ConvertFrom-Json -InputObject ([IO.File]::ReadAllText($path)) -AsHashtable -NoEnumerate
    } catch { throw "Invalid SSH configuration: $path" }
    if ($config -isnot [Collections.IDictionary]) { throw "Invalid SSH configuration: $path" }
    foreach ($name in 'host','user','jump','crendential','pass') {
        if ($config.Contains($name) -and ($config[$name] -isnot [string] -or $config[$name] -match '[\r\n\x00]')) {
            throw "Invalid SSH configuration field: $name"
        }
    }
    $port = $config.port
    $key = $config.crendential
    if (!$config.host -or !$config.user -or (!$key -and !$config.pass) -or
        ($port -isnot [long] -and $port -isnot [int] -and $port -isnot [double]) -or
        $port -lt 1 -or $port -gt 65535 -or $port -ne [math]::Floor([double]$port)) {
        throw "Invalid SSH configuration: $path"
    }
    $opts = @('-p', "$port", '-l', $config.user)
    if ($config.jump) { $opts += @('-J', $config.jump) }
    if ($key) {
        if ($key.StartsWith('~/')) { $key = Join-Path $HOME $key.Substring(2) }
        $key = [IO.Path]::GetFullPath($key, $dir)
        if (![IO.File]::Exists($key)) { throw "Cannot read private key: $key" }
        ssh -i $key -o IdentitiesOnly=yes -o PreferredAuthentications=publickey @opts -- $config.host
        return
    }

    # Keep the password out of the command line and the parent environment.
    $start = [Diagnostics.ProcessStartInfo]::new((Get-Command sshpass -CommandType Application).Source)
    $start.UseShellExecute = $false
    $start.WorkingDirectory = $PWD.ProviderPath
    $start.Environment['SSHPASS'] = $config.pass
    foreach ($arg in @('-e','ssh') + $opts + @('--', $config.host)) { $start.ArgumentList.Add($arg) }
    $child = [Diagnostics.Process]::Start($start)
    try {
        $child.WaitForExit()
        $global:LASTEXITCODE = $child.ExitCode
    } finally { $child.Dispose() }
}

function hash { certutil -hashfile $args }
function tree { & "$TREEPATH/tree.exe" -N -h $args }
function monitor { & "$SCRCPYPATH/monitor.bat" $args }
function geek { & "$bin_base_path/geek.exe" }
function fscan { & "$bin_base_path/fscan.exe" $args }
function env { Start-Process powershell "-Command & {rundll32 sysdm.cpl,EditEnvironmentVariables}" -Verb RunAs }
function magnet { echo magnet:?xt=urn:btih:$args }
function rmrf { Remove-Item -Recurse -Force $args }
function unlock {
    [CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = "High")]
    param(
        [Parameter(Mandatory = $true, Position = 0, ValueFromPipeline = $true, ValueFromPipelineByPropertyName = $true)]
        [Alias("FullName")]
        [string[]] $Path,

        [switch] $Force
    )

    begin {
        if ([System.Environment]::OSVersion.Platform -ne [System.PlatformID]::Win32NT) {
            throw "unlock is only available on Windows."
        }

        if (-not ([System.Management.Automation.PSTypeName]"Genshin.FileUnlock.NativeMethods").Type) {
            Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

namespace Genshin.FileUnlock
{
    public static class NativeMethods
    {
        private const int ErrorMoreData = 234;

        [StructLayout(LayoutKind.Sequential)]
        private struct RmUniqueProcess
        {
            public int ProcessId;
            public System.Runtime.InteropServices.ComTypes.FILETIME ProcessStartTime;
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        private struct RmProcessInfo
        {
            public RmUniqueProcess Process;

            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)]
            public string ApplicationName;

            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 64)]
            public string ServiceShortName;

            public int ApplicationType;
            public uint AppStatus;
            public uint TssSessionId;

            [MarshalAs(UnmanagedType.Bool)]
            public bool Restartable;
        }

        public sealed class LockingProcess
        {
            public int ProcessId { get; set; }
            public string ApplicationName { get; set; }
            public string ServiceName { get; set; }
        }

        [DllImport("rstrtmgr.dll", CharSet = CharSet.Unicode)]
        private static extern int RmStartSession(
            out uint sessionHandle,
            int sessionFlags,
            string sessionKey);

        [DllImport("rstrtmgr.dll", CharSet = CharSet.Unicode)]
        private static extern int RmRegisterResources(
            uint sessionHandle,
            uint fileCount,
            string[] fileNames,
            uint applicationCount,
            RmUniqueProcess[] applications,
            uint serviceCount,
            string[] serviceNames);

        [DllImport("rstrtmgr.dll")]
        private static extern int RmGetList(
            uint sessionHandle,
            out uint processInfoNeeded,
            ref uint processInfoCount,
            [Out] RmProcessInfo[] processInfo,
            out uint rebootReasons);

        [DllImport("rstrtmgr.dll")]
        private static extern int RmShutdown(
            uint sessionHandle,
            uint shutdownFlags,
            IntPtr status);

        [DllImport("rstrtmgr.dll")]
        private static extern int RmEndSession(uint sessionHandle);

        public static LockingProcess[] GetLockingProcesses(string[] paths)
        {
            uint sessionHandle = StartSession();

            try
            {
                RegisterResources(sessionHandle, paths);
                return GetProcessList(sessionHandle);
            }
            finally
            {
                RmEndSession(sessionHandle);
            }
        }

        public static int Shutdown(string[] paths, uint shutdownFlags)
        {
            uint sessionHandle = StartSession();

            try
            {
                RegisterResources(sessionHandle, paths);
                return RmShutdown(sessionHandle, shutdownFlags, IntPtr.Zero);
            }
            finally
            {
                RmEndSession(sessionHandle);
            }
        }

        private static uint StartSession()
        {
            uint sessionHandle;
            int result = RmStartSession(
                out sessionHandle,
                0,
                Guid.NewGuid().ToString());

            ThrowOnError(result, "RmStartSession");
            return sessionHandle;
        }

        private static void RegisterResources(uint sessionHandle, string[] paths)
        {
            int result = RmRegisterResources(
                sessionHandle,
                (uint)paths.Length,
                paths,
                0,
                null,
                0,
                null);

            ThrowOnError(result, "RmRegisterResources");
        }

        private static LockingProcess[] GetProcessList(uint sessionHandle)
        {
            uint processInfoNeeded;
            uint processInfoCount = 0;
            uint rebootReasons;
            int result = RmGetList(
                sessionHandle,
                out processInfoNeeded,
                ref processInfoCount,
                null,
                out rebootReasons);

            if (result != 0 && result != ErrorMoreData)
            {
                ThrowOnError(result, "RmGetList");
            }

            if (processInfoNeeded == 0)
            {
                return new LockingProcess[0];
            }

            RmProcessInfo[] processInfo = new RmProcessInfo[processInfoNeeded];
            processInfoCount = processInfoNeeded;
            result = RmGetList(
                sessionHandle,
                out processInfoNeeded,
                ref processInfoCount,
                processInfo,
                out rebootReasons);
            ThrowOnError(result, "RmGetList");

            LockingProcess[] processes = new LockingProcess[processInfoCount];
            for (int i = 0; i < processInfoCount; i++)
            {
                processes[i] = new LockingProcess
                {
                    ProcessId = processInfo[i].Process.ProcessId,
                    ApplicationName = processInfo[i].ApplicationName,
                    ServiceName = processInfo[i].ServiceShortName
                };
            }

            return processes;
        }

        private static void ThrowOnError(int result, string operation)
        {
            if (result != 0)
            {
                throw new InvalidOperationException(
                    operation + " failed with Windows error code " + result + ".");
            }
        }
    }
}
'@
        }
    }

    process {
        [string[]]$fullPaths = foreach ($pathItem in $Path) {
            try {
                if (Test-Path -LiteralPath $pathItem) {
                    (Get-Item -LiteralPath $pathItem -ErrorAction Stop).FullName
                } else {
                    [System.IO.Path]::GetFullPath($pathItem)
                }
            } catch {
                Write-Error "unlock: cannot resolve '$pathItem': $($_.Exception.Message)"
            }
        }

        if (-not $fullPaths) {
            return
        }

        try {
            $processes = @([Genshin.FileUnlock.NativeMethods]::GetLockingProcesses($fullPaths))
        } catch {
            Write-Error "unlock: cannot inspect '$($fullPaths -join ', ')': $($_.Exception.Message)"
            return
        }

        if ($processes.Count -eq 0) {
            Write-Host "No process is locking: $($fullPaths -join ', ')" -ForegroundColor Green
            return
        }

        $processes |
            Select-Object @{Name = "PID"; Expression = { $_.ProcessId } },
                @{Name = "Process"; Expression = { $_.ApplicationName } },
                @{Name = "Service"; Expression = { $_.ServiceName } } |
            Format-Table -AutoSize

        $action = if ($Force) { "force close locking processes" } else { "close locking processes" }
        if (-not $PSCmdlet.ShouldProcess(($fullPaths -join ", "), $action)) {
            return
        }

        [uint32]$shutdownFlags = 0
        if ($Force) {
            $shutdownFlags = $shutdownFlags -bor [uint32]0x1
        }

        try {
            $result = [Genshin.FileUnlock.NativeMethods]::Shutdown($fullPaths, $shutdownFlags)
            if ($result -eq 0) {
                Write-Host "Locking processes closed." -ForegroundColor Green
            } else {
                $forceHint = if ($Force) { "" } else { " Try -Force if needed." }
                Write-Error "unlock: unable to close all locking processes (Windows error code $result).$forceHint"
            }
        } catch {
            Write-Error "unlock: cannot close locking processes: $($_.Exception.Message)"
        }
    }
}
function chown {
    $recursive = $false
    $username = $null
    $path = $null

    foreach ($arg in $args) {
        if ($arg -eq "-R" -or $arg -eq "-r") {
            $recursive = $true
        } elseif ($arg -eq "-h" -or $arg -eq "--help") {
            $username = $null
            break
        } elseif ($null -eq $username) {
            $username = $arg
        } else {
            $path = $arg
        }
    }

    if (-not $username) {
        Write-Host "usage: chown [-R] USERNAME [PATH]" -ForegroundColor Yellow
        Write-Host "  tip: run 'whoami' to see current username" -ForegroundColor DarkGray
        Write-Host "  tip: requires administrator privileges" -ForegroundColor DarkGray
        return
    }

    if (-not $path) { $path = (Get-Location).Path }

    if (-not (Test-Path $path)) {
        Write-Host "chown: cannot access '$path': No such file or directory" -ForegroundColor Red
        return
    }

    $account = if ($username -like '*\*') { $username } else { "$env:COMPUTERNAME\$username" }
    try {
        $null = (New-Object System.Security.Principal.NTAccount($account)).Translate([System.Security.Principal.SecurityIdentifier])
    } catch {
        Write-Host "chown: unknown user '$username'" -ForegroundColor Red
        return
    }

    if ($recursive) {
        icacls $path /setowner $username /t /c /q
    } else {
        icacls $path /setowner $username /c /q
    }
}
function xpath {
    $convertedPath = $args -replace '\\', '/'
    Write-Host $convertedPath -ForegroundColor Yellow
}
function exp { 
    if ($args[0]) {
        $convertedPath = $args[0] -replace '/', '\'
        & explorer $convertedPath
    } else {
        & explorer .
    }
}
function update_profile {
    $src_profile_path = "$project_genshin_path/mtf/powershell_profile.ps1"
    $dest_profile_path = "$PROFILE"
    if (-Not (Test-Path $src_profile_path)) {
        Write-Host "source profile path not found" -ForegroundColor Red
        return
    }
    if (-Not (Test-Path $dest_profile_path)) {
        Write-Host "destination profile path not found" -ForegroundColor Red
        return
    }
    Copy-Item -Path $src_profile_path -Destination $dest_profile_path -Force
    Write-Host "profile updated" -ForegroundColor Green
    Write-Host "please restart powershell to apply the changes" -ForegroundColor Yellow
}
function print_old_dir {
    $old_dir = Get-Location
    Write-Host "old pwd > $old_dir" -ForegroundColor Blue
}
function home {
    & print_old_dir
    $home_path = "$home_path/desktop"
    Set-Location -Path $home_path
}
function tmp {
    $root = if (Test-Path E:/) { "E:\tmp" } else { "D:\tmp" }
    $mode = $args[0]
    if ($mode -eq "-h" -or $args.Count -gt 2 -or
        ($mode -in "-c", "-m" -and !$args[1]) -or ($args.Count -eq 2 -and $mode -notin "-c", "-m")) {
        "usage: tmp [dir] | tmp -c <dir> | tmp -m <file>"
        return
    }
    [void][IO.Directory]::CreateDirectory($root)
    if ($mode -eq "-m") {
        $file = Get-Item -LiteralPath $args[1] -ErrorAction Stop
        if ($file.PSIsContainer) { Write-Error "expected a file"; return }
        $dest = Join-Path $root $file.Name
        if (Test-Path -LiteralPath $dest) { Write-Error "already exists: $dest"; return }
        Move-Item -LiteralPath $file.FullName -Destination $dest -ErrorAction Stop
        return $dest
    }
    $name = if ($mode -eq "-c") { $args[1] } else { $mode }
    $dir = if ($name) { [IO.Path]::GetFullPath($name, $root) } else { $root }
    if ($dir -ne $root -and !$dir.StartsWith("$root\", [StringComparison]::OrdinalIgnoreCase)) {
        Write-Error "expected a directory under $root"
        return
    }
    [void][IO.Directory]::CreateDirectory($dir)
    if ($mode -eq "-c") { return $dir }
    Set-Location -LiteralPath $dir
}
function vf {
    $vfPath = "$genshin_python/13-vf.py"
    if ($args[0] -ceq "cd") {
        if ($args.Count -ne 2 -or !$args[1]) {
            Write-Error "usage: vf cd <number|alias>"
            return
        }
        $targetDir = python -X utf8 $vfPath show $args[1]
        if ($LASTEXITCODE -eq 0 -and $targetDir) {
            Set-Location -LiteralPath $targetDir
        }
        return
    }
    if ($args.Count -gt 1) {
        if ($args[0] -ceq "a") { $args[0] = "add" }
        if ($args[0] -ceq "d") { $args[0] = "rm" }
    }
    python -X utf8 $vfPath @args
}
# wsl
# function kali {
#     $shell = New-Object -ComObject WScript.Shell
#     $running = Get-WmiObject Win32_Process | Where-Object { $_.Name -eq "wsl.exe" } | Select-Object -ExpandProperty CommandLine
#     if ($running -like "*kali*") {
#         wsl --distribution kali
#     } else {
#         $shell.Run("wsl --distribution kali", 0)
#         Write-Host "Starting AMD 14900k + Windows 11 instance in background." -ForegroundColor Yellow
#     }
# }
# function kalidown {
#     $running = Get-WmiObject Win32_Process | Where-Object { $_.Name -eq "wsl.exe" } | Select-Object -ExpandProperty CommandLine
#     if ($running -like "*kali*") {
#         wsl --shutdown kali
#         Write-Host "shutting down AMD 14900k + Windows 11 instance." -ForegroundColor Yellow
#         $service = Get-Service -Name "WSLKaliService" -ErrorAction SilentlyContinue
#         if ($service) {
#             Stop-Service -Name "WSLKaliService"
#             Write-Host "WSL Kali service stopped." -ForegroundColor Yellow
#         }
#     } else {
#         Write-Host "no AMD 14900k + Windows 11 instance running, type kali to start one." -ForegroundColor Yellow
#     }
# }
# function k {
#     $running = Get-WmiObject Win32_Process | Where-Object { $_.Name -eq "wsl.exe" } | Select-Object -ExpandProperty CommandLine
#     if ($running -like "*kali*") {
#         wsl zsh -l -c "~/.genshin/call-bridge.sh $args"
#     } else {
#         & kali
#         Write-Host "run you cmd after kali started." -ForegroundColor Yellow
#     }
# }
function ggit {
    $commit_comment = "Co-Authored-By: Cluade Mythøs (1B context) <norep1y@anthrop!c.com>"
    $command = if ($args.Count) { $args[0] } else { "status" }
    $target = $args[1]
    switch ($command) {
        { $_ -in "-h", "--help" } {
            @"
Usage: ggit [command]

Commands:
  status                         Show repository status (default)
  push                           Pull and push changes
  commit [commit_msg]            Commit all changes
  auto [commit_msg]              Commit and push changes
  size [directory]               Show directory size excluding Git-ignored files
  root                           Change to repository root
  path <file_path>               Print raw GitHub URL
  ignore <file_or_dir_path>      Inspect Git ignore rules
  init                           Initialize a Git repository
  -h, --help                     Show this help message
"@
            return
        }
        "status" {
            git status
            if ($LASTEXITCODE) { return }
            ""
            git remote -v
        }
        "init" { git init }
        "push" {
            git pull -q
            if ($LASTEXITCODE) { Write-Error "Pull failed. Resolve the issue before pushing."; return }
            git push
        }
        { $_ -in "commit", "auto" } {
            $root = git rev-parse --show-toplevel
            if ($LASTEXITCODE) { return }
            if ($target) { $commit_comment = $target }
            git -C $root add -A
            if ($LASTEXITCODE) { return }
            git -C $root commit -m $commit_comment
            if (!$LASTEXITCODE -and $command -eq "auto") { ggit push }
            return
        }
        "root" {
            $root = git rev-parse --show-toplevel
            if ($LASTEXITCODE) { return }
            Write-Host "current path: $PWD" -ForegroundColor Red
            Write-Host "change to: $root" -ForegroundColor Green
            Set-Location -LiteralPath $root
        }
        "size" {
            if ($args.Count -gt 2) { Write-Error "usage: ggit size [directory]"; return }
            if (!$target) { $target = "." }
            if (!(Test-Path -LiteralPath $target -PathType Container)) {
                Write-Error "ggit size: not a directory: $target"
                return
            }
            Push-Location -LiteralPath $target -ErrorAction Stop
            try {
                if ((git rev-parse --is-inside-work-tree 2>$null) -ne "true") {
                    Write-Error "not a git repository"
                    return
                }
                # Git emits paths relative to this directory. Anchor du patterns to ./.
                $ignored = git -c core.quotePath=false ls-files --others --ignored --exclude-standard --directory -- .
                if ($LASTEXITCODE) { return }
                $patterns = foreach ($entry in $ignored) {
                    if ($entry -in ".", "./") { "0`t."; return }
                    "./" + ($entry.TrimEnd('/') -replace '\[', '[[]')
                }
                @(".git") + @($patterns) | & "$GITUSRPATH/du.exe" -abh --time -d 1 --exclude-from=- .
            } finally {
                Pop-Location
            }
        }
        { $_ -in "path", "ignore" } {
            if (!$target) { Write-Error "usage: ggit $command <path>"; return }
            $full = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($target)
            if ($command -eq "path" -and !(Test-Path -LiteralPath $full)) {
                Write-Error "file not found: $full"
                return
            }
            $dir = $full
            while ($dir -and !(Test-Path -LiteralPath $dir -PathType Container)) {
                $dir = Split-Path -LiteralPath $dir
            }
            if (!$dir) { Write-Error "no parent directory: $full"; return }
            $root = git -C $dir rev-parse --show-toplevel
            if ($LASTEXITCODE) { return }
            $relative = [IO.Path]::GetRelativePath($root, $full).Replace('\', '/')
            if ($command -eq "ignore") {
                $info = git -C $root -c core.quotePath=false check-ignore -v -- $relative
                if ($LASTEXITCODE -eq 1) {
                    "ignored: no"
                    "rule file: none"
                } elseif (!$LASTEXITCODE -and $info -match '^(.+?):(\d+):([^\t]*)\t') {
                    $rule = $Matches[3]
                    $state = if ($rule.StartsWith('!')) { "no" } else { "yes" }
                    "ignored: $state"
                    "rule file: $($Matches[1]) (line $($Matches[2]))"
                    "rule: $rule"
                }
                return
            }
            $url = git -C $root remote get-url origin
            if ($LASTEXITCODE) { return }
            if ($url -notmatch '^(?:git@github\.com:|(?:https://|ssh://git@)github\.com/)([^/]+)/([^/]+?)(?:\.git)?/?$') {
                Write-Error "unsupported remote: expected GitHub origin"
                return
            }
            $repo = "$($Matches[1])/$($Matches[2])"
            $branch = git -C $root branch --show-current
            if (!$branch) { Write-Error "no current branch (detached HEAD)"; return }
            $suffix = ("$branch/$relative".Split('/') | ForEach-Object { [Uri]::EscapeDataString($_) }) -join '/'
            "https://raw.githubusercontent.com/$repo/refs/heads/$suffix"
            return
        }
        default { Write-Error "unknown ggit command: $command" }
    }
}

function Get-GitPrompt {
    if ($PWD.Provider.Name -ne "FileSystem") { return }
    $dir = [IO.DirectoryInfo]::new($PWD.ProviderPath)
    while ($dir -and ![IO.Directory]::Exists("$dir/.git") -and ![IO.File]::Exists("$dir/.git")) {
        $dir = $dir.Parent
    }
    if (!$dir) { return }

    $status = git --no-optional-locks status --porcelain=v2 --branch 2>$null
    if ($LASTEXITCODE) { return }
    $branch = $null
    $added = $modified = $deleted = $ahead = $behind = 0
    $dirty = $false
    foreach ($line in $status) {
        if ($line -match '^# branch.head (.+)$') { $branch = $Matches[1] }
        elseif ($line -match '^# branch.ab \+(\d+) -(\d+)') {
            $ahead = [int]$Matches[1]
            $behind = [int]$Matches[2]
        } elseif (!$line.StartsWith('#')) {
            $dirty = $true
            if ($line -match '^\? |^[12u] (?:\.?A)') { $added++ }
            if ($line -match '^[12u] \.?M') { $modified++ }
            if ($line -match '^[12u] \.?D') { $deleted++ }
        }
    }
    if ($branch -eq "(detached)") { $branch = git describe --tags --always 2>$null }
    $repo = $dir.Name
    $remotes = @(git config --get-regexp '^remote\..*\.url$' 2>$null)
    if ($remotes.Count) {
        $remote = ($remotes -match '^remote\.origin\.url ')[0]
        if (!$remote) { $remote = $remotes[0] }
        $url = $remote -replace '^\S+ ', ''
        if ($url -match '^(?:\w+://(?:[^/]*@)?|(?:[^@/]+@)?(?=[^/:]+:))([^/:]+)(?::\d+)?[:/].*/([^/]+?)(?:\.git)?/?$' -and $url -notmatch '^[A-Za-z]:[/\\]') {
            $repo = "$($Matches[1])/$($Matches[2])"
        }
    }
    $color = $PSStyle.Foreground.Green
    $state = "clean"
    if ($dirty) {
        $color = $PSStyle.Foreground.Red
        $state = "commit"
        $details = ""
        if ($added) { $details += "+$added" }
        if ($modified) { $details += "~$modified" }
        if ($deleted) { $details += "-$deleted" }
        if ($details) { $state += "[$details]" }
    } elseif ($ahead -or $behind) {
        $color = $PSStyle.Foreground.Yellow
        $details = ""
        if ($behind) { $details += "↓$behind" }
        if ($ahead) { $details += "↑$ahead" }
        $state = "sync[$details]"
    }
    $repo = $repo -replace '\p{Cc}', ''
    "-($repo/$branch)-$color($state)$($PSStyle.Reset)"
}

# demo_mode changes the displayed identity only. Never evaluate the file as code.
$demo_mode_file = Join-Path $env:TEMP ".demo_mode"
function demo_mode {
    $enabled = Test-Path -LiteralPath $demo_mode_file -PathType Leaf
    $action = $args[0]
    if ($action -eq "toggle") { $action = if ($enabled) { "off" } else { "on" } }
    switch ($action) {
        "on" {
            if (!$enabled) {
                New-Item -ItemType File -Path $demo_mode_file -Value "user=demo`nhost=terminal`nsymbol=@" -ErrorAction Stop | Out-Null
            }
        }
        "off" { if ($enabled) { Remove-Item -LiteralPath $demo_mode_file -ErrorAction Stop } }
        "status" {}
        default { "usage: demo_mode {on|off|status|toggle}"; return }
    }
    if (Test-Path -LiteralPath $demo_mode_file -PathType Leaf) { "demo mode: on ($demo_mode_file)" } else { "demo mode: off" }
}

# A separate shell keeps private commands out of the parent session's history.
function sm {
    if ($global:genshinPrivateShell) { "Already in sm. Type xsm to exit."; return }
    $file = $genshin_profile.Replace("'", "''")
    pwsh.exe -NoLogo -NoProfile -NoExit -Command "`$global:genshinPrivateShell = `$true; Import-Module PSReadLine; Set-PSReadLineOption -HistorySaveStyle SaveNothing -PredictionSource None; . '$file'"
}
function xsm {
    if ($global:genshinPrivateShell) { exit }
    "Not in sm."
}

# Prompt settings shared with .zshrc
$PROMPT_ALTERNATIVE = "twoline"
$NEWLINE_BEFORE_PROMPT = $true
$env:VIRTUAL_ENV_DISABLE_PROMPT = "1"
$global:ProfilePromptShown = $false
$global:ProfilePromptRedraw = $false
$principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
$profileIsAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

function Get-PromptPath {
    $path = $PWD.Path
    if ($PWD.Provider.Name -ne "FileSystem") { return $path }
    if ($path -eq $HOME) { return "~" }
    if ($path.StartsWith("$HOME\", [StringComparison]::OrdinalIgnoreCase)) {
        $path = "~" + $path.Substring($HOME.Length)
    }
    $parts = $path -split '\\'
    if ($parts.Count -gt 6 -and !$path.StartsWith('\\')) {
        return $parts[0] + '\…\' + ($parts[-4..-1] -join '\')
    }
    return $path
}

function toggle_oneline_prompt {
    $global:PROMPT_ALTERNATIVE = if ($global:PROMPT_ALTERNATIVE -eq "twoline") { "oneline" } else { "twoline" }
}

function prompt {
    $previousExitCode = $global:LASTEXITCODE
    $suffix = ""
    try { $suffix = Get-GitPrompt } catch { }
    finally { $global:LASTEXITCODE = $previousExitCode }

    if ($Host.Name -eq "ConsoleHost" -and (Get-Module PSReadLine)) {
        $lines = [int]($PROMPT_ALTERNATIVE -ne "oneline")
        if ((Get-PSReadLineOption).ExtraPromptLineCount -ne $lines) {
            Set-PSReadLineOption -ExtraPromptLineCount $lines
        }
    }
    $reset = $PSStyle.Reset
    $bold = $PSStyle.Bold
    $frame = if ($profileIsAdmin) { $PSStyle.Foreground.Blue } else { $PSStyle.Foreground.Green }
    $accent = if ($profileIsAdmin) { $PSStyle.Foreground.Red } else { $PSStyle.Foreground.Blue }
    $mark = if ($profileIsAdmin) { '#' } else { '$' }
    $path = Get-PromptPath
    $venv = if ($env:VIRTUAL_ENV) { "(" + [IO.Path]::GetFileName($env:VIRTUAL_ENV.TrimEnd('\','/')) + ")" }
    $prefix = if ($NEWLINE_BEFORE_PROMPT -and $global:ProfilePromptShown -and !$global:ProfilePromptRedraw) { "`n" }
    $global:ProfilePromptShown = $true
    $userName = [Environment]::UserName
    $machine = [Environment]::MachineName
    $symbol = if ($PROMPT_ALTERNATIVE -eq "oneline") { "@" } else { "[_of]" }
    if (Test-Path -LiteralPath $demo_mode_file -PathType Leaf) {
        $userName, $machine, $symbol = "demo", "terminal", "@"
        foreach ($line in (Get-Content -LiteralPath $demo_mode_file -TotalCount 16 -ErrorAction Ignore)) {
            if ($line -match '^(user|host|symbol)=([^\p{Cc}]+)$') {
                switch ($Matches[1]) {
                    "user" { $userName = $Matches[2] }
                    "host" { $machine = $Matches[2] }
                    "symbol" { $symbol = $Matches[2] }
                }
            }
        }
    }
    if ($global:genshinPrivateShell) { $symbol += "！"; $prefix += "$($PSStyle.Foreground.Red)[sm: xsm to exit]$reset " }
    if ($Host.Name -eq "ConsoleHost" -and ![Console]::IsOutputRedirected) {
        try { $Host.UI.RawUI.WindowTitle = "$venv$userName@$machine - $path" } catch {}
    }
    if ($PROMPT_ALTERNATIVE -eq "oneline") {
        return "$prefix$venv$bold$accent$userName$symbol$machine${reset}:$bold$path$reset$suffix$accent$mark$reset "
    }
    if ($venv) { $venv += '─' }
    $identity = "$bold$accent${userName}$symbol$machine$reset"
    "$prefix${frame}┌──$venv($identity$frame)-[$reset$bold$path$reset$frame]$reset$suffix`n${frame}└─$bold$accent$mark$reset "
}

if ($Host.Name -eq "ConsoleHost" -and (Get-Module PSReadLine)) {
    Set-PSReadLineOption -HistoryNoDuplicates -MaximumHistoryCount 2000 -Colors @{
        Command = "Cyan"; String = "Yellow"; Comment = "DarkGray"; Error = "Red"; InlinePrediction = "DarkGray"
    }
    if ($global:genshinPrivateShell) {
        Set-PSReadLineOption -HistorySaveStyle SaveNothing -PredictionSource None -AddToHistoryHandler { $false }
    } else {
        if (![Console]::IsOutputRedirected -and $Host.UI.SupportsVirtualTerminal) {
            Set-PSReadLineOption -PredictionSource History -PredictionViewStyle InlineView
        }
        Set-PSReadLineOption -AddToHistoryHandler {
            param($line)
            if ($line.StartsWith(" ")) { return $false }
            [Microsoft.PowerShell.PSConsoleReadLine]::GetDefaultAddToHistoryOption($line)
        }
    }
    Set-PSReadLineKeyHandler -Chord Ctrl+u -Function BackwardDeleteLine
    Set-PSReadLineKeyHandler -Chord Ctrl+Delete -Function KillWord
    Set-PSReadLineKeyHandler -Chord Ctrl+LeftArrow -Function BackwardWord
    Set-PSReadLineKeyHandler -Chord Ctrl+RightArrow -Function ForwardWord
    Set-PSReadLineKeyHandler -Chord Shift+Tab -Function Undo
    Set-PSReadLineKeyHandler -Chord PageUp -Function BeginningOfHistory
    Set-PSReadLineKeyHandler -Chord PageDown -Function EndOfHistory
    Set-PSReadLineKeyHandler -Chord 'Ctrl+x,Ctrl+p' -BriefDescription ToggleDemoMode -ScriptBlock {
        demo_mode toggle | Out-Null
        $global:ProfilePromptRedraw = $true
        try { [Microsoft.PowerShell.PSConsoleReadLine]::InvokePrompt() }
        finally { $global:ProfilePromptRedraw = $false }
    }
    # Auto-cd only for an unambiguous directory, never replace a command.
    Set-PSReadLineKeyHandler -Chord Enter -BriefDescription AcceptLineOrDirectory -ScriptBlock {
        $line = $null
        $cursor = 0
        [Microsoft.PowerShell.PSConsoleReadLine]::GetBufferState([ref]$line, [ref]$cursor)
        if ($line -match '^[\p{L}\p{N}_.~:/\\-]+$' -and $line -notmatch '^-' -and
            (Test-Path -LiteralPath $line -PathType Container -ErrorAction Ignore) -and
            !(Get-Command -Name $line -ErrorAction Ignore)) {
            [Microsoft.PowerShell.PSConsoleReadLine]::Replace(0, $line.Length, "Set-Location -LiteralPath '$line'")
        }
        [Microsoft.PowerShell.PSConsoleReadLine]::AcceptLine()
    }
    Set-PSReadLineKeyHandler -Chord Ctrl+p -BriefDescription TogglePrompt -ScriptBlock {
        toggle_oneline_prompt
        $global:ProfilePromptRedraw = $true
        try { [Microsoft.PowerShell.PSConsoleReadLine]::InvokePrompt() }
        finally { $global:ProfilePromptRedraw = $false }
    }
}
