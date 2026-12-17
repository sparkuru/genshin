# macOS 14 ARM64 用 Tart

已经有 `ego-base` 的话, 直接从 [克隆一台出来](#克隆一台出来) 开始

之前用的 Apple Silicon Mac 是 Sonoma 14.8.9, 虚拟机里是 14.8.7

先看 [Apple 许可](https://www.apple.com/legal/sla/) 和镜像的使用条件, 确认镜像来源和默认管理员可信

## 装 Tart

在这个目录开两个终端, 都用同一个 `EGO_HOME`, 默认是 `~/.local/share/ego`, 要改就填绝对路径

用本地 APFS 卷, 下载约 22.6 GB, 虚拟盘 50 GB, 建议至少留 80 GB, 克隆后写得多就再多留点

用系统自带的 Bash, curl, tar, shasum, codesign 和 OpenSSH, 要能访问 `github.com` 和 `ghcr.io`

1. [Tart 2.43.0](https://github.com/openai/tart/releases/tag/2.43.0), `bash ./lab.sh install` 下载 `tart.tar.gz`, 核对 SHA-256 和签名
    1. 离线就把验证过的同版 `tart.app` 放到 `$EGO_HOME/macos-14-arm64-tart/`, 跳过第一条命令
2. [Sonoma base 镜像](https://github.com/cirruslabs/macos-image-templates), 按 `lab.sh` 里的 OCI 摘要拉取, 不用另下 IPSW
    1. 换镜像先查系统版本, Guest Agent, 免密 `sudo`, 远程登录和 SSH 访问组

终端 A, 默认 2 核, 4096 MiB, 给宿主也留点内存, 最后一条放前台跑

```sh
bash ./lab.sh install
CPU=2 MEMORY=4096 bash ./lab.sh base
bash ./lab.sh boot-base
```

[Tart 使用指南](https://tart.run/quick-start/), 这里用 NAT, 关掉了音频, USB, 剪贴板和图形显示, 没挂宿主目录

只在隔离的实验网络里跑, 不桥接, 不映射到公网

## 配 SSH

终端 B, 等 Guest Agent 起来再跑

`bash ./lab.sh configure` 只在新虚拟机上跑一次, 把公钥传进去, 建普通用户 `tester`, 限制 SSH 登录并记下主机公钥

别在宿主上直接跑 `guest.sh`, 让脚本通过 Guest Agent 送进去

```sh
bash ./lab.sh configure
bash ./lab.sh halt-base
bash ./lab.sh list
```

关机时 Guest Agent 断开也没关系, 看 `bash ./lab.sh list` 里 `ego-base` 是不是 `stopped`, 再看终端 A 里的进程有没有退出

配置跑到一半报错, 先看卡在哪一步, 别覆盖已有密钥

下载中断要重来, 先看剩余空间, 换个 `EGO_HOME`

`$EGO_HOME/macos-14-arm64-tart/` 下的 `state/` 是单独的 `TART_HOME`, 同级还有 `key`, `key.pub` 和 `known_hosts`, 整个目录别上传

换另一台机器控制时, 参考 [SSH 接入](../../05-guests.md), 配置时把控制机的专用公钥写进虚拟机, 私钥留在控制机

## 克隆一台出来

终端 A, 从关机的 `ego-base` 克隆

```sh
export RUN_ID=01
bash ./lab.sh clone
bash ./lab.sh start
```

终端 B 也用同一个 `RUN_ID`, 先对一下 IP 和主机名, 克隆出来的机器共用主机密钥

```sh
export RUN_ID=01
bash ./lab.sh ip
bash ./lab.sh ssh 'hostname && sw_vers && uname -m && id && cat repo/README.md'
bash ./lab.sh ssh 'touch repo/discard && test -e repo/discard'
bash ./lab.sh stop
bash ./lab.sh list
```

要传程序, 在关机前从 B 跑 `bash ./lab.sh ssh 'cat >app && chmod 700 app && shasum -a 256 app' < ./app`, 核对摘要再启动

程序和依赖都放工作副本里, 以后还要用就关机, 另存一份项目自己的基线

## 看看能不能恢复

确认关机后, 两个终端都跑 `export RUN_ID=02`

1. A 重新跑 `bash ./lab.sh clone` 和 `bash ./lab.sh start`
2. B 跑 `bash ./lab.sh ssh 'test ! -e repo/discard && cat repo/README.md'`, 上一轮的 `repo/discard` 应该没了
3. B 跑 `bash ./lab.sh stop`, 再跑 `bash ./lab.sh list`

脚本不会自动删虚拟机, 确认是自己这轮的副本, 状态是 `stopped` 再删

下面只删 `ego-work-01`

```sh
root=${EGO_HOME:-$HOME/.local/share/ego}/macos-14-arm64-tart
TART_HOME="$root/state" "$root/tart.app/Contents/MacOS/tart" delete ego-work-01
```
