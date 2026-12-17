# 搭测试环境

想先跑起来, 在这个目录试下 Debian, 下载和构建要联网

```sh
cd debian-12-x86_64-docker
bash lab.sh fetch
bash lab.sh build
bash lab.sh run sh -ec 'uname -m; git --version; rg --version'
```

## 选系统

把对应目录拷到项目里, 在宿主机上进这个目录, 看 `README.md` 里的 `lab.sh` 用法

Docker 要连 SSH 的话, 顺手把 [ssh-device.sh](ssh-device.sh) 放在平台目录的上一级

| 目录 | 宿主与资源 | 首次使用 | 后续每轮 |
| --- | --- | --- | --- |
| [debian-12-x86_64-docker](debian-12-x86_64-docker/README.md) | Linux amd64, Docker, glibc | `fetch` → `smoke` → `build` | `run` 或 `shell` |
| [alpine-3.23-x86_64-docker](alpine-3.23-x86_64-docker/README.md) | Linux amd64, Docker, musl | `fetch` → `smoke` → `build` | `run` 或 `shell` |
| [alpine-3.23-arm64-docker](alpine-3.23-arm64-docker/README.md) | Linux ARM64 或已注册 QEMU 用户态模拟的 Docker | `fetch` → `smoke` → `build` | `run` 或 `shell` |
| [debian-12-x86_64-qemu](debian-12-x86_64-qemu/README.md) | Linux, QEMU, 可选 KVM, 12 GiB 稀疏盘 | `fetch` → `new` → `start` | `ssh` → `stop` → `archive` → `new` |
| [windows-11-x86_64-kvm](windows-11-x86_64-kvm/README.md) | Linux KVM, UEFI, TPM, Tiny11 ISO, 6 GiB 来宾内存 | `tools` → `verify` → `install` → 来宾配置 → `seal` | `clone ID` → `start ID` → 正常关机 |
| [macos-14-arm64-tart](macos-14-arm64-tart/README.md) | Apple Silicon Mac, Sonoma 许可, 约 80 GB 可用空间 | `install` → `base` → `boot-base` → `configure` → `halt-base` | `clone` → `start` → `ssh` → `stop` |
| [macos-14-x86_64-qemu](macos-14-x86_64-qemu/README.md) | Apple Silicon, UTM TCG, 4 GiB 来宾内存, 仅 Recovery | `loader.sh` → `fetch` → `mount` | `start` → 来宾关机 → `detach` |

## 文件放哪

- repo 里放 `Dockerfile`, 脚本, 版本和校验值, 项目自己的依赖, 测试脚本和 [测试矩阵](../04-project.md) 在项目副本里改
- Docker 镜像存在当前 daemon 里, 不同项目怕重名就改 `TAG`
- 虚拟机和 SSH 文件放在 `$EGO_HOME/平台目录名/`, `EGO_HOME` 默认 `$HOME/.local/share/ego`

每个项目可以单独指定一个私有目录, 用绝对路径, 别带逗号和空格, 换终端也要用同一路径

下载缓存核对摘要后可以复用, 关机留的原盘别挪位置

工作副本, TPM 状态, SSH 密钥, 来宾配置和 log 都留在私有目录, 别整个传上去

## 下次还要用同一版

换版先对一下发布者, 架构, 文件名和摘要

Docker 标签可能变, 软件源更新后重新构建也可能装到别的版本

记下基础镜像的 `RepoDigests`, 构建后的镜像 ID 和包版本, 或直接把构建好的镜像导出来

## 用 SSH 连 Docker

客户端跑在 Linux 宿主机上, 先装好 OpenSSH 客户端, `flock` 和 Docker

普通的 `run` 不联网, SSH 模式走 Docker 默认桥接网络, 能出站, `22` 端口只转发到宿主机回环地址

只在可信的实验主机上用, 同一个平台的数据目录一次只开一台

在平台目录跑完 `bash lab.sh build` 再往下走, 要传文件先别跑最后一行

```sh
bash ../ssh-device.sh build
bash ../ssh-device.sh start
bash ../ssh-device.sh ssh 'hostname; id; uname -m'
bash ../ssh-device.sh stop
```

`start` 默认自动分配端口, 想固定就提前设 `SSH_PORT`

把下面的 `配置路径` 换成 `start` 打印出来的路径, 普通用户是 `tester`, 只认本轮公钥, 主机公钥启动前已经固定

1. 登录用 `ssh -F 配置路径 ego-device`
2. 传程序和样例用 `sftp -F 配置路径 ego-device`, 放到用户目录

`stop` 核对容器 ID 和归属标签后才会删容器和本轮私钥, 记录留在 `closed-*`

`start` 中断了先看 `active/cid` 和 `docker logs 容器ID`, 对不上别按端口或模糊名称删容器

## 加个新平台

目录名用 `发行版-版本-架构-后端`

先写清去哪下载, 怎么校验, 宿主机缺什么, 磁盘和内存留多少

把第一次配置和以后常用的启动, 登录, 关机, 重建命令分开写, 要改的参数放在用到的地方

[实验记录](../03-record.md) 里留好验收命令, 哪些跑过, 哪些只检查过脚本都写清楚, 只下完镜像还不算跑通过
