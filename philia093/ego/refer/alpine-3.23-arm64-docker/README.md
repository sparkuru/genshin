# alpine-3.23-arm64-docker

在 x86_64 上跑 ARM64, 先看 `/proc/sys/fs/binfmt_misc/qemu-aarch64`

遇到 `exec format error`, 先查 QEMU 有没有注册好

没注册的话优先换 ARM64 主机, 自己独占的 Debian 主机有授权再装 `qemu-user-static` 和 `binfmt-support`, 装完再查一次

## 第一次跑

宿主机装好 Bash 和 [Docker Engine](https://docs.docker.com/engine/install/debian/), 跑 `docker info` 看下连的是哪个 daemon

要能访问 [Docker Hub](https://hub.docker.com/_/alpine) 和软件源, 镜像和构建缓存至少留 2 GiB

在当前目录跑, `fetch` 会把 `arm64v8/alpine:3.23` 拉到本机, 平台选的是 `linux/arm64`

```sh
bash lab.sh fetch
bash lab.sh smoke
bash lab.sh build
bash lab.sh run sh -ec 'git --version; rg --version; uname -m; id'
bash lab.sh shell
```

`smoke` 用原始镜像, 看下架构, 系统版本和用户, 最后一行应该是 `OK`

`build` 按 `Dockerfile` 装 Git, ripgrep, tmux 和 SSH 客户端, 要加减依赖就改这里

进了 shell 用 `exit` 退出, 下次跑会新建容器, 默认不联网, 退出自动回收

要连 SSH 看 [SSH 扩展](../README.md), 要测完整开机过程用 Debian QEMU

## 跑自己的程序

把程序和样例放到当前目录的 `input/`, 跟 Docker daemon 放在同一台主机上

只放这次要用的文件, 确认 `UID 65534` 能读, 程序有执行权限

把 `/input/app` 换成自己的程序

```sh
INPUT="$PWD/input" SIZE=128m bash lab.sh run /input/app --version
```

`/input` 只读, 临时文件写到 `/work`, `SIZE` 默认 `64m`

## 换镜像

- `BASE` 可以指定同架构的镜像摘要
- `TAG` 默认 `ego/alpine-3.23-arm64-docker:local`, 改过的话构建, 运行和导出都用同一个值
- 用 `kit/lab.py` 时, `image` 填构建后的标签, `platform` 填 `linux/arm64`

## 离线用

找台能联网的同架构机器, 跑完 `bash lab.sh build` 再导出

```sh
docker save -o image.tar ego/alpine-3.23-arm64-docker:local
sha256sum image.tar > image.tar.sha256
```

把 `image.tar` 拷到目标机, 从可信渠道拿到 `image.tar.sha256`, 核对通过再导入

```sh
sha256sum -c image.tar.sha256
docker load -i image.tar
```

导入后直接用 `bash lab.sh run` 跑程序
