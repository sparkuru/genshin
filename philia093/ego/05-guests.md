# 用 SSH 跑 Windows 和 macOS 上的检查

已经能登录了就跳到 [配 SSH](#配-ssh)

第一次搭环境先看 [平台选择](01-platforms.md), 确认镜像和设备可以用, 按项目改路径, 虚拟硬件和系统版本

装好系统关机留一份, 以后每次从这份克隆, 别拿日常系统做回滚

## Windows 跑在 Linux KVM 上

用 Tiny11 直接看 [安装和启动脚本](refer/windows-11-x86_64-kvm/README.md)

### 第一次装

检查 `/dev/kvm`, QEMU, OVMF 和 TPM 后端, 用虚拟机管理器装系统

记下机器类型, CPU, 磁盘控制器, 网卡, 固件和 TPM 配置

把校验过的工具和测试公钥放进只读介质带进去, 建普通账户, 开 OpenSSH, 核对服务和主机公钥

正常关机后保存虚拟机配置, 系统盘, 可写的固件变量和 TPM 状态

### 每次开新副本

`BASE` 指向关机时留的目录, `RUN` 指向本轮新建的目录, 两处都用私有目录的绝对路径, 别填成同一个

先看第一行输出, 确认 `system.qcow2` 是独立磁盘, 再建差分盘

```sh
qemu-img info --backing-chain "$BASE/system.qcow2"
qemu-img create -f qcow2 -F qcow2 -b "$BASE/system.qcow2" "$RUN/work.qcow2"
```

复制一份虚拟机配置, 虚拟硬件保持原样

系统盘改成 `$RUN/work.qcow2`, 固件变量和 TPM 状态也各复制一份, 在管理器里逐个核对可写路径

用 QEMU 用户网络时, 先确认端口空闲, 在网卡参数里加 `hostfwd=tcp:127.0.0.1:49272-:22`, 只监听本机回环地址

从控制台核对 `hostname` 的输出, 主机公钥和测试账户, 再通过 SSH 跑放好的 PowerShell 脚本

PowerShell 调完外部程序记得检查 `$LASTEXITCODE`, 失败时把退出码传回去

关机后等磁盘释放, 再从原来的系统盘, 固件变量和 TPM 状态重建一份, 按 [恢复检查](02-run.md) 对一遍

## macOS 跑在 Apple Silicon 上

用现成脚本看 [Tart](refer/macos-14-arm64-tart/README.md), 下面是用 Tart 2.43 手动跑的步骤

在 Mac 上找个私有目录, 两个终端都进这个目录, 用同一个 `TART_HOME`

### 第一次装

`MAC_IMAGE` 填已核验的镜像地址, 用摘要固定版本

已有 `ego-base` 的话只要设好第一行的环境变量, 跳过初始化

```sh
export TART_HOME="$PWD/state" TART_NO_AUTO_PRUNE=1
tart clone "${MAC_IMAGE:?}" ego-base
tart set ego-base --cpu 2 --memory 4096
tart run ego-base
```

在控制台建普通账户, 只给这个账户开远程登录, 配好测试公钥, 记下主机公钥

正常关机, 跑 `tart list` 看 `ego-base` 有没有显示 `stopped`

### 每次开新副本

先看 `ego-work` 有没有人用, 重名就确认归属, 另取个名字, 后面的命令也一起改

```sh
tart clone ego-base ego-work
tart run ego-work --no-graphics --no-audio --no-clipboard --no-usb-accessories
```

在 Mac 上另开终端, 设好相同的 `TART_HOME`, 跑 `tart ip ego-work`

控制端在另一台机器的话, 回到控制端, 把 `GUEST_IP` 设成刚查到的地址, `MAC_HOST` 设成 Mac 宿主的 SSH 别名

转发期间保持这个终端开着

```sh
ssh -N -o ExitOnForwardFailure=yes -L "127.0.0.1:49273:${GUEST_IP:?}:22" "${MAC_HOST:?}"
```

测完正常关机, 确认 `tart list` 显示 `stopped` 再关转发

从 `ego-base` 换个名字再克隆一次, 确认上轮写的标记消失, 只清理这轮自己建的副本

## 配 SSH

在跑 `lab.py` 的机器上改 `~/.ssh/config`, 下面假设转发也开在这台机器

把控制台核过的主机公钥写到 `~/.ssh/ego_known_hosts`, 格式用 `ego-mac-work ssh-ed25519 PUBLIC_KEY`, 把 `PUBLIC_KEY` 换成公钥内容

```sshconfig
Host ego-mac
    HostName 127.0.0.1
    Port 49273
    HostKeyAlias ego-mac-work
    User tester
    IdentityFile ~/.ssh/ego_mac
    IdentitiesOnly yes
    UserKnownHostsFile ~/.ssh/ego_known_hosts
    StrictHostKeyChecking yes
```

Windows 另配一个 `ego-win`, 记得换 `HostKeyAlias`, 端口和私钥路径

连真机可以直接填地址, 不用转发

## 跑 guests.json

先跑 `ssh ego-mac hostname` 和 `ssh ego-win hostname`, 跟各自的控制台对一下

在 `ego/` 下新建 `guests.json`, 把 `hostname` 换成刚才的完整输出, 没准备好的设备先删掉对应配置

```json
[
  {"name":"mac","backend":"ssh","host":"ego-mac","hostname":"mac-test.local","check":"sw_vers && uname -m"},
  {"name":"windows","backend":"ssh","host":"ego-win","hostname":"WIN-TEST","check":"powershell.exe -NoProfile -NonInteractive -Command \"[Environment]::OSVersion.VersionString\""}
]
```

跑 `python3 kit/lab.py guests.json`, 上面两项只看能不能连上并读出系统信息

按项目原来的部署方式把程序传进去, 核对摘要后再改 `check`

1. Windows 用 `powershell.exe -NoProfile -NonInteractive -File C:\Lab\check.ps1`, 写进 JSON 时把 `\` 写成 `\\`
2. macOS 用 `sh ~/lab/check.sh`
