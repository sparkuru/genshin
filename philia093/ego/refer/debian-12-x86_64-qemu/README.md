# Debian 12 Bookworm · x86_64 · QEMU

要测 SSH, systemd, 重启或者内核, 在 Linux x86_64 主机上开两个终端, 都进这个目录

默认 2 vCPU, 1536 MiB 内存, 12 GiB 稀疏盘, 镜像下载另留约 430 MiB, 每轮写进去的数据也要算上

## 第一次用

Debian 系宿主机缺什么装什么, 来宾直接用云镜像

```sh
sudo apt-get update
sudo apt-get install qemu-system-x86 qemu-utils xorriso curl openssh-client coreutils
```

`EGO_HOME` 默认 `~/.local/share/ego`, 要改的话两个终端都用同一个绝对路径

```text
$EGO_HOME/debian-12-x86_64-qemu/
  base.qcow2                 原始镜像, 所有副本依赖它
  work/disk.qcow2            当前可写差分盘
  work/user-data, meta-data  cloud-init 用户与实例配置
  work/seed.iso              NoCloud 种子, 含本轮来宾主机私钥
  work/key, known_hosts      客户端私钥和固定主机身份
  saved-*/                   关机后归档的旧 work
```

`fetch` 会从 [Debian](https://cloud.debian.org/images/cloud/bookworm/20261209-2687/) 下载 `debian-12-generic-amd64-20261209-2687.qcow2`, 按脚本里固定的 [SHA512SUMS](https://cloud.debian.org/images/cloud/bookworm/20261209-2687/SHA512SUMS) 校验

离线就把文件放到上面的 `base.qcow2`, 还是跑一次 `bash lab.sh fetch` 核对

镜像下线了去 [Bookworm](https://cloud.debian.org/images/cloud/bookworm/) 换一版, 换个新的 `EGO_HOME`, 一起改 `IMAGE_URL` 和 `IMAGE_SHA512`, `fetch` 和 `new` 用同一个摘要

要预装软件或跑初始化命令, 第一次 `new` 前改 `lab.sh` 里的 [NoCloud](https://cloudinit.readthedocs.io/en/latest/reference/datasources/nocloud.html) 配置, 加 `packages` 或 `runcmd`

## 终端 A 开机

```sh
bash lab.sh fetch
SSH_PORT=49271 DISK=12G bash lab.sh new
CPUS=2 RAM=1536 bash lab.sh start
```

`new` 把 SSH 端口写到 `work/port`, 来宾能访问外网, SSH 只转发到宿主机回环地址

`start` 在前台跑, 有 `/dev/kvm` 写权限就用 KVM, 否则用 TCG, 会慢些

想强制用模拟就跑 `ACCEL=tcg bash lab.sh start`

## 终端 B 登录

等 A 里串口出现登录提示再连, 遇到连接被拒绝先看 cloud-init 输出, 别关主机身份校验

1. 进 shell 用 `bash lab.sh ssh`
2. 传程序用 `bash lab.sh ssh 'cat >app && chmod 700 app && sha256sum app' < ./app`

`tester` 只能免密执行关机命令, 下面先看初始化结果, 留个 `discard` 文件再关机

```sh
bash lab.sh ssh 'cloud-init status --wait && hostname && id'
bash lab.sh ssh 'touch discard'
bash lab.sh stop
```

想接着用同一台就回 A 跑 `bash lab.sh start`

脚本带了 `-no-reboot`, 在来宾里跑 `reboot` 后也要手动再启动一次

## 换干净的系统

等 A 里的 QEMU 退出再归档, `archive` 会先检查磁盘, 保留旧目录

在 A 跑

```sh
bash lab.sh archive
bash lab.sh new
bash lab.sh start
```

在 B 跑 `bash lab.sh ssh 'test ! -e discard && hostname'`, 能看到主机名就说明之前的文件没了

用完跑 `bash lab.sh stop`

每次 `new` 都会重新生成身份和密钥, 旧副本里也有私钥, 确认不用了再单独清理

别挪动 `base.qcow2`, 差分盘记的是绝对路径
