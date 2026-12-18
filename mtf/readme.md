## init

1.   zsh：`curl -fLo ~/.zshrc https://raw.githubusercontent.com/sparkuru/genshin/main/mtf/.zshrc`

2.   powershell：`curl -fLo $PROFILE https://raw.githubusercontent.com/sparkuru/genshin/main/mtf/powershell_profile.ps1`

3.   ssh：

     ```bash
     GITHUB_ENDPOINT="https://raw.githubusercontent.com/sparkuru/genshin/main"
     mkdir -p ~/.ssh && curl -fLo ~/.ssh/authorized_keys $GITHUB_ENDPOINT/mtf/authorized_keys && chmod 700 -R $HOME/.ssh
     sudo curl -fLo /etc/ssh/sshd_config $GITHUB_ENDPOINT/mtf/etc/sshd_config
     systemctl start ssh && systemctl enable ssh
     ```

4.   vim

     ```bash
     GITHUB_ENDPOINT="https://raw.githubusercontent.com/sparkuru/genshin/main"
     sudo apt-get install -y vim fzf ripgrep
     curl -fLo /tmp/unix-install-vim.sh $GITHUB_ENDPOINT/mtf/unix-install-vim.sh && chmod +x /tmp/unix-install-vim.sh && sudo /tmp/unix-install-vim.sh install
     ```

5.   unix environment

     ```bash
     GITHUB_ENDPOINT="https://raw.githubusercontent.com/sparkuru/genshin/main"
     sudo curl -fLo /etc/environment $GITHUB_ENDPOINT/mtf/etc/environment
     sudo curl -fLo /etc/dhcpcd.conf $GITHUB_ENDPOINT/mtf/etc/dhcpcd.conf
     ```

7.   KDE Plasma 6

     ```bash
     ./sync-kde.sh -u USERNAME --host HOST    # preview the change
     ./sync-kde.sh --apply -u USERNAME --host HOST # confirm sync
     ```

## vps init

just paste this prompt into your agent cli:

```
USERNAME="wkyuu"

`ssh tencent-cloud` 这是我新购的 vps 服务器；

连接上去后配置：

- 将 lighthouse 更名为 $USERNAME, 并迁移 /home 下目录
- 读取当前终端语言配置, 若无特别要求, 则配置远端的 `LC_ALL=zh_CN.UTF-8`
- 为 $USERNAME 配置公钥免密登录（使用 root 现在的 pub）
- 为 $USERNAME 开启 sudo 免密
- sshd 配置仅公钥登录，关闭密码登录
- 开启 fail2ban, 10 次 ban 1h
- 参考 `ssh majoim`, 在 /home/$USERNAME 下创建 AGENTS.md
- 尝试关闭、禁用所有腾讯云自带的遥测、监控行为

同时为 $USERNAME/root 配置以下内容：

- 安装 zsh，拉取 `https://github.com/sparkuru/genshin/blob/main/mtf/.zshrc`
- 参考 `https://github.com/sparkuru/genshin/blob/main/mtf/unix-install-vim.sh`，配置好 vim
- 安装 docker（以及 docker compose）
```

## enable openssh server

refer to [OpenSSH for Windows](https://learn.microsoft.com/zh-cn/windows-server/administration/openssh/openssh_install_firstuse?tabs=powershell&pivots=windows-11)

Run PowerShell as administrator.

```powershell
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Set-Service sshd -StartupType Automatic
Start-Service sshd
```

## allow pubkey login only

Check the target user's group membership with `net localgroup Administrators`.

**Administrators** — Windows OpenSSH ignores the user's `.ssh\authorized_keys` by default.

Run PowerShell as administrator and paste the client's `~/.ssh/id_rsa.pub` into the shared key file.

```powershell
$file = "$env:ProgramData\ssh\administrators_authorized_keys"
Add-Content -Path $file -Value (Read-Host "Paste public key") -Encoding ascii
icacls.exe $file /inheritance:r /grant "*S-1-5-32-544:F" "SYSTEM:F"
```

**Standard users** — append the public key to `%USERPROFILE%\.ssh\authorized_keys` instead.

In `C:\ProgramData\ssh\sshd_config`, set these options **before** the first `Match` block.

```sshconfig
PubkeyAuthentication yes
PasswordAuthentication no
KbdInteractiveAuthentication no
AuthenticationMethods publickey
```

```powershell
sshd.exe -t
if ($LASTEXITCODE -eq 0) { Restart-Service sshd }
```
