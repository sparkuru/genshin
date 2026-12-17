# Ego

在项目里打开 agent CLI, 把这段贴进去

```text
先读 philia093/ego 下的 README.md 和 00-agent.md, 再看当前项目怎么编译, 要在哪些系统上跑

从 refer 里选合适的环境, 能用现成镜像或关机快照就直接用
把项目自己的安装步骤和测试脚本放到项目里

跑一轮, 记下怎么启动, 怎么复测, 怎么恢复
最后清掉这次建的临时资源, 留下能复用的环境
```

## 自己先跑一遍

Linux 上有 Docker 和示例镜像的话, 在 `ego/` 下跑

```sh
python3 kit/lab.py kit/demo.json
```

第一行是报告路径, 往下看 `debian`, `alpine`, `quota` 有没有都过

[lab.py](kit/lab.py) 按 [demo.json](kit/demo.json) 建容器, 跑 [smoke.sh](kit/smoke.sh) 和限额测试, 跑完回收容器

还没拉镜像, 或者想放到远端跑, 看 [04-project.md](04-project.md)

## 选系统

只想把编好的程序挂进去跑一下, 先看看 [Chrysos](../chrysos/README.md) 有没有对应的架构和内核

要自己搭环境, 从 [refer](refer/README.md) 里挑一个

- Docker, [Debian 12](refer/debian-12-x86_64-docker/README.md), [Alpine 3.23 x86_64](refer/alpine-3.23-x86_64-docker/README.md), [Alpine 3.23 ARM64](refer/alpine-3.23-arm64-docker/README.md)
- QEMU/KVM, [Debian 12](refer/debian-12-x86_64-qemu/README.md), [Tiny11](refer/windows-11-x86_64-kvm/README.md)
- Apple Silicon, [用 Tart 跑 ARM64 macOS](refer/macos-14-arm64-tart/README.md), [用 QEMU 跑 Intel macOS Recovery](refer/macos-14-x86_64-qemu/README.md)

## 换个项目

1. [选容器, 虚拟机还是真机](01-platforms.md)
2. [把示例换成项目自己的程序](04-project.md)
3. [通过 SSH 接入虚拟机或真机](05-guests.md)
4. [复现问题, 恢复环境](02-run.md)
5. [留一份测试记录](03-record.md)

[让 agent 搭环境](00-agent.md)
