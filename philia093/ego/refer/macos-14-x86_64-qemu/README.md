# 在 M1 上跑 Intel macOS 14 Recovery

用 OSX-KVM 的 OpenCore 引导盘和 UTM 自带的 QEMU, 走 TCG 模拟 x86_64, 可以进 Recovery 测 Darwin 命令行程序

之前用的是 M1, 8 GiB, Sonoma 14, 虚拟机只给了 1 核, 4 GiB, 没加网卡

进过 Sonoma 14.6.1 (23G93) Recovery, 在 `Terminal` 里跑过 x86_64 程序, 服务也能启动

装完整系统时第一次重启就遇到 AHCI 超时, 桌面, 普通账户, SSH 和开机服务都还没验证

测 ARM64 看 [Tart 包](../macos-14-arm64-tart/README.md)

## 做 OpenCore 引导盘

在这个目录跑, 预留 500 MiB 左右

Debian 系缺工具就先跑第一行, Mac 上用 Homebrew 装 `qemu`, `mtools` 和 `python`, 只跑第二行

```sh
sudo apt-get install curl qemu-utils mtools python3 libdigest-sha-perl
bash loader.sh "$PWD/loader-output"
```

[OSX-KVM 固定提交](https://github.com/kholia/OSX-KVM/tree/4c378a4b5e0b219783683012bec680325eb40719/OpenCore)

`loader.sh` 下载 `OpenCore.qcow2` 并核对 SHA-256, 只在副本的 EFI 配置里加 `-v`, 写完再读回来对一下

转换工具和文件时间不同, 做出来的盘摘要也可能不同, `build.*` 留着排查

在 Linux 上做的盘, 通过可信通道把 `verbose.qcow2` 和 `verbose.sha256` 一起传到 Mac 上这个目录的 `loader-output/`

## 在 Mac 上下恢复镜像

后面都在符合 [Apple 软件许可](https://www.apple.com/legal/sla/) 的 Apple Silicon Mac 上跑

用 macOS 14, Python 3, Xcode Command Line Tools, curl 和 hdiutil

`xcode-select -p` 报错就先跑 `xcode-select --install`

下载和反复转换至少留 15 GiB, 目录只给自己用, 路径尽量短, 不然 `monitor.sock` 的路径容易超长

```sh
R="${EGO_HOME:-$HOME/.local/share/ego}/macos-14-x86_64-qemu"
mkdir -p -m 700 "$R"
cp -n loader-output/verbose.qcow2 loader-output/verbose.sha256 "$R/"
bash lab.sh fetch
bash lab.sh mount
```

1. [UTM v4.7.5](https://github.com/utmapp/UTM/releases/tag/v4.7.5), 下载到 `$R/UTM.dmg`, 核对摘要, 只读挂到 `$R/utmvol/` 再验签
    1. 之前只记了内置 QEMU 10.0.12, 没记 UTM 的具体版本, 这里先选了 v4.7.5
    2. 找不到 `qemu-x86_64-softmmu`, 缺 EDK2 文件或框架导出符号对不上, 留下报错再查版本
2. [OpenCorePkg macrecovery](https://github.com/acidanthera/OpenCorePkg/tree/81e12068234515f2baf2fb2bc338358dc2de1fcc/Utilities/macrecovery), 下载到 `$R/macrecovery.py`, 按 Sonoma 板号从 Apple 下 `com.apple.recovery.boot/BaseSystem.dmg` 和分块校验文件
    1. 脚本里固定了 14.6.1 恢复盘的摘要, Apple 换了构建就会停, 先找以前验过的缓存
    2. 换版本要重新核对来源, 架构和启动结果

离线用就按原名放到 `$R` 下, 保留 `com.apple.recovery.boot/` 这层目录, `bash lab.sh fetch` 也会校验已有文件

## 进 Recovery

```sh
bash lab.sh start
```

看终端打印的 `Session` 路径, 每次都新建一个 `boot.*`, 启动器, 固件变量副本, 转换后的恢复盘, `serial.log` 和 `monitor.sock` 都在里面

另开终端进这个目录

1. 连 QEMU monitor, 跑 `nc -U monitor.sock`
2. 看状态用 `info status`, 截图用 `screendump screen.ppm`
3. 在 Mac 的 shell 里跑 `sips -s format png screen.ppm --out screen.png`, 打开 `screen.png` 看选中的是不是 Recovery
4. 回到 monitor, 用 `sendkey ret` 确认

之前这一步等了约 13 分钟

遇到 `Triple fault` 或 `xcpm_idle` 异常, 先看 CPU 参数, 当时用单核, 保留 `hypervisor`, 关掉 `monitor` CPU 特性才过去, 别直接照搬 KVM 的参数

## 把程序带进去

只把要测的文件放进 `input/`, 保留可执行位, 脚本会打包成只读 HFS+ USB 盘

QEMU 支持 VNC 的话, 用下面这条替换上面的 `bash lab.sh start`, 不支持就去掉 `DISPLAY_ID=8`, 继续用 monitor

VNC 只监听 `127.0.0.1:5908`, 没有密码, 只在可信的独占宿主上用

```sh
INPUT="$PWD/input" DISPLAY_ID=8 bash lab.sh start
```

在 Recovery 打开 `Utilities` → `Terminal`, 看 `uname -m` 是不是 `x86_64`

碰到只读文件系统, 把配置和缓存放到来宾的 `/tmp` 下

```sh
uname -m
sw_vers
export XDG_CONFIG_HOME=/tmp/ego/config XDG_STATE_HOME=/tmp/ego/state
export XDG_DATA_HOME=/tmp/ego/data XDG_CACHE_HOME=/tmp/ego/cache
mkdir -p "$XDG_CONFIG_HOME" "$XDG_STATE_HOME" "$XDG_DATA_HOME" "$XDG_CACHE_HOME"
/Volumes/EGO/app --version
```

## 关机

从来宾菜单关机, 等前台进程退出, 确认 `intel.pid` 消失, 再跑 `bash lab.sh detach`

这时可以清理对应的 `boot.*`, 保留原始恢复盘和引导盘

下次从 `bash lab.sh mount` 和 `bash lab.sh start` 开始
