# Tiny11 用 QEMU/KVM

Linux x86_64 上跑, CPU 要支持 Windows 11, 当前用户能读写 `/dev/kvm`

默认 4 核, 6144 MiB 内存, 80 GiB 稀疏盘, 另留安装镜像, 更新和差分盘的空间

已经装好并跑过 `bash ./lab.sh seal` 的话, 直接看 [从基线克隆](#从基线克隆)

## 准备离线工具盘

在这个目录跑, 第一行是给 Debian 系宿主装依赖的

```sh
sudo apt-get install qemu-system-x86 qemu-utils ovmf swtpm xorriso openssh-client curl util-linux
R="${EGO_HOME:-$HOME/.local/share/ego}/windows-11-x86_64-kvm"
mkdir -p -m 700 "$R/media"
bash ./lab.sh tools
```

`bash ./lab.sh tools` 会下这三个 ZIP

- [Win32 OpenSSH 10.4 预览版](https://github.com/PowerShell/Win32-OpenSSH/releases/tag/10.4.0.0p1-Preview)
- [MinGit](https://github.com/git-for-windows/git/releases/tag/v2.56.1.windows.2)
- [ripgrep](https://github.com/BurntSushi/ripgrep/releases/tag/16.0.0)

离线就先看 `lab.sh` 里的三条 `fetch`, 把 ZIP 按原名放到 `$R/media/` 再跑最后一行

脚本核对摘要后把工具, `tester` 的公钥和 `guest.ps1` 打进 `$R/tools.iso`, 私钥留在 `$R/key`

要换版本, 文件名, 发布摘要和 `guest.ps1` 里的路径一起改

## 找 Tiny11 镜像

先找 `archive/tiny11_202611/tiny11.iso`, 当时的归档是 [tiny11_202611](https://archive.org/details/tiny11_202611), 链接来自随附的元数据, 没确认现在还能不能下

- `tiny11.iso` 大小是 6,387,245,056 字节
- `install.wim` 里是 Windows 11 Pro x64 en-US 10.0.26300.9457
- SHA-256 是 `dc4931454eb0aa19bea1bf39550af7d9c6e3f7f04ddbc643bcf16d99fa122a1c`

用有授权的镜像, 摘要相同只能说明跟之前用的是同一份

Tiny11 是第三方镜像, OpenSSH 也是预览版, 放隔离网络里测, 别用个人凭据

把镜像放到 `$R/media/tiny11.iso`, 或直接跑 `export TINY11_ISO=/绝对路径/tiny11.iso`

换版本先独立核实来源, 用 `ISO_SHA256` 指定新摘要, 换个 `EGO_HOME` 重新准备工具盘

## 安装

安装前改盘大小用 `DISK`, 固件用 `OVMF_CODE` 和 `OVMF_VARS`, 之前配的是 `OVMF_CODE_4M.fd` 和 `OVMF_VARS_4M.fd`

每次启动保持 `CPU` 和 `RAM` 一致

```sh
bash ./lab.sh verify
bash ./lab.sh install
```

安装界面要手动操作, 第一次用这套镜像和固件先确认能引导

1. 本机另开终端, 把 `LAB_HOST` 换成宿主的 SSH 别名, 跑 `ssh -N -L 127.0.0.1:5907:127.0.0.1:5907 LAB_HOST`
2. VNC 连 `127.0.0.1:5907`, 看到提示就按键从 DVD 启动
3. 按许可装好系统, 做完首次设置, 建普通本地账户 `tester`, 登录一次再切回管理员

VNC 没有密码, 只在可信的独占宿主上用

默认不让虚拟机连外网, 安装时确实要联网, 经授权后在 `bash ./lab.sh install` 或 `bash ./lab.sh setup` 前加 `RESTRICT=off`

关机后想接着配, 跑 `bash ./lab.sh setup`, 工具盘还在

要重新从安装盘引导就换个 `EGO_HOME`, 脚本不会覆盖已有基线

## 配 SSH

之前的镜像有 PowerShell, 没装 `sshd`

如果已经有 SSH 服务, 跳过自动配置, 按 [Microsoft OpenSSH 指南](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse) 手动配账户和公钥

找卷标 `EGOTOOLS`, 先看一下 `guest.ps1`, 把 `D:` 换成工具盘盘符, 用管理员身份打开 Windows PowerShell

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\guest.ps1
Get-Service sshd
hostname
```

遇到错误 `1067`, 先查主机私钥的权限

`guest.ps1` 生成的主机私钥只给 `SYSTEM` 和 `Administrators` 访问, 之前单独给管理员账户的权限也得去掉, 再跑 `sshd.exe -t` 检查配置

记下控制台显示的 Ed25519 指纹和主机名, 在 Linux 宿主另开终端, 指纹对得上再接受

```sh
R="${EGO_HOME:-$HOME/.local/share/ego}/windows-11-x86_64-kvm"
ssh -o IdentitiesOnly=yes -o HostKeyAlgorithms=ssh-ed25519 -o UserKnownHostsFile="$R/known_hosts" -i "$R/key" -p 49272 tester@127.0.0.1 hostname
```

MinGit 在 `C:\Ego\git\cmd`, `rg.exe` 在 `C:\Ego\rg` 的版本子目录里, 在 `tester` 下改项目路径和 `PATH`

端口冲突时, SSH 改 `PORT`, VNC 改 `DISPLAY_ID`, TCP 端口是 5900 加显示号, 转发和客户端也要一起改

## 从基线克隆

确认密钥和工具都能用, 正常关机, 等启动命令退出

第一次跑 `bash ./lab.sh seal` 检查磁盘, 之后脚本就不再启动 `base` 了

已有基线就跳过第一行, 把 `test01` 换成本轮的名字

```sh
bash ./lab.sh seal
bash ./lab.sh clone test01
bash ./lab.sh start test01
```

每次克隆都在 `run-ID` 下建 qcow2 差分盘, 单独复制 UEFI 变量和 TPM 状态, 沿用原来的 UUID 和只读固件

同一份基线克隆出来的虚拟机别同时跑

1. 重启原副本, 直接跑 `bash ./lab.sh start test01`
2. 看能不能恢复, 在副本里写个标记, 关机, 换个 ID 再克隆启动, 标记应该没了, SSH 指纹不变

关机后只清理对应的 `run-ID`, 差分盘还要用 `base` 的完整路径, 别挪位置

密钥, TPM 状态, 固件状态和系统盘都别公开
