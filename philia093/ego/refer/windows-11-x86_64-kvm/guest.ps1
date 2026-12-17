# In a fresh disposable guest only. Run in elevated Windows PowerShell.
$ErrorActionPreference = 'Stop'
$user = Get-LocalUser tester
if (-not $user.Enabled) { throw 'Enable the local tester account first' }
$profile = (Get-CimInstance Win32_UserProfile | Where-Object SID -eq $user.SID.Value).LocalPath
if (!$profile) { throw 'Sign in as tester once first' }
if (Get-Service sshd -ErrorAction SilentlyContinue) { throw 'Existing sshd: inspect manually' }
$lab = 'C:\Ego'
New-Item -Type Directory $lab
Expand-Archive "$PSScriptRoot\OpenSSH-Win64.zip" "$env:ProgramFiles"
Expand-Archive "$PSScriptRoot\MinGit-2.56.1.2-64-bit.zip" "$lab\git"
Expand-Archive "$PSScriptRoot\ripgrep-16.0.0-x86_64-pc-windows-msvc.zip" "$lab\rg"
$bin = "$env:ProgramFiles\OpenSSH-Win64"
& "$bin\install-sshd.ps1"
$dir = "$env:ProgramData\ssh"
New-Item -ItemType Directory -Force $dir | Out-Null
$cfg = "$dir\sshd_config"
if (Test-Path $cfg) { throw 'Review existing sshd_config' }
& "$bin\ssh-keygen.exe" -A
if ($LASTEXITCODE) { throw 'Host key creation failed' }
foreach ($k in Get-ChildItem "$dir\ssh_host_*_key") {
    $acl = New-Object System.Security.AccessControl.FileSecurity
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($sid in 'S-1-5-18','S-1-5-32-544') {
        $principal = [System.Security.Principal.SecurityIdentifier]::new($sid)
        $acl.AddAccessRule([System.Security.AccessControl.FileSystemAccessRule]::new($principal,'FullControl','Allow'))
    }
    $acl.SetOwner($principal)
    Set-Acl -LiteralPath $k.FullName -AclObject $acl
}
Copy-Item "$PSScriptRoot\tester.pub" "$dir\labkeys"
icacls.exe "$dir\labkeys" /inheritance:r /grant:r "*$($user.SID.Value):R" '*S-1-5-18:F' '*S-1-5-32-544:F'
if ($LASTEXITCODE) { throw 'ACL failed' }
@('HostKey __PROGRAMDATA__/ssh/ssh_host_ed25519_key','AuthorizedKeysFile __PROGRAMDATA__/ssh/labkeys','AllowUsers tester','AuthenticationMethods publickey','PasswordAuthentication no','Subsystem sftp sftp-server.exe') | Set-Content $cfg -Encoding ASCII
& "$bin\sshd.exe" -t
if ($LASTEXITCODE) { throw 'sshd config check failed' }
Set-Service sshd -StartupType Automatic
Start-Service sshd
New-NetFirewallRule -Name EgoSSH -DisplayName EgoSSH -Direction Inbound -Protocol TCP -LocalPort 22 -Action Allow
& "$bin\ssh-keygen.exe" -lf "$env:ProgramData\ssh\ssh_host_ed25519_key.pub"
