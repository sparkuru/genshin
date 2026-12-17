# 把 kit 放进项目

## 先跑 demo

在 Linux 上装好 Python 3.9+ 和 Docker, 进 `ego/` 跑下面几行

本地有镜像就跳过前两行

```sh
docker pull debian:bookworm-slim
docker pull alpine:3.23
python3 kit/lab.py kit/demo.json
```

第一行是报告路径, 往下看 `debian`, `alpine`, `quota` 有没有都显示 `pass`

前两项用普通用户跑脚本, 建目录, 对比文件内容\
这里的 `repo` 只是个目录, 还没跑 `git init`

`quota` 往 1 MiB 的工作区写 2 MiB, 要看到空间不足才算过

## Docker 在远端

把 `LAB_HOST` 设成允许用的 SSH 别名, 先看一遍 `kit/` 里的文件, 确认可以传到这台机器

在本机的 `ego/` 下跑, 远端也要有上面两份镜像

```sh
remote_dir=$(ssh "${LAB_HOST:?}" 'mktemp -d /tmp/ego.XXXXXXXX') &&
scp -r kit "$LAB_HOST:$remote_dir/" &&
ssh "$LAB_HOST" "cd '$remote_dir' && EGO_RESULTS=\$PWD python3 kit/lab.py kit/demo.json"
```

这里把报告放在远端临时目录下的 `ego-*/report.json`

想留着以后看, 把 `EGO_RESULTS` 改成远端已有的私有目录

## 给 agent

贴到项目说明里, repo 里能查到的让 agent 自己看, 缺什么再补

```text
参考 Ego 给这个项目搭个测试环境
构建入口, 源码版本与未提交变更范围 =
可用宿主, 权限, 可保留资源, 禁止改动的服务 =
客户端与目标系统, 架构, 运行库, 最低支持版本 =
各目标产物路径, 校验值, 安装或启动命令 =
正常操作, 成功判据, 服务就绪和停止方法 =
优先故障, 预期错误, 必须保持不变的数据 =
已有镜像, 授权条件, 快照与恢复办法 =
交付目录, 报告保留期限 =
```

## 换成自己的程序

把 `kit/` 复制到项目的 `tests/lab/`, 留着 `demo.json` 排查环境问题

在 `tests/lab/` 下新建 `project.json`, 把 `app` 和 `check.sh` 放在旁边

```json
[
  {
    "name": "cli-debian",
    "backend": "docker",
    "image": "debian:bookworm-slim",
    "files": ["app", "check.sh"],
    "check": "sh check.sh",
    "timeout": 60
  }
]
```

下面的 `app` 能在 Debian 上跑, 支持 `./app --version` 和 `./app --help`

在 `check.sh` 里把 `1.2.3` 和 `--output` 换成要检查的版本和选项, 只打印出来很容易漏掉跑错版本的情况

```sh
set -eu
./app --version > version.txt
grep -F '1.2.3' version.txt
./app --help > help.txt
grep -F -- '--output' help.txt
```

回到项目根目录跑 `python3 tests/lab/lab.py tests/lab/project.json`

经常跑的话, 构建完顺手把对应架构的程序放到 `tests/lab/`, 别把产物提交进 repo

## project.json 里改什么

配置里的命令会按顺序执行, 只跑自己确认过的配置

1. `name` 是报告里显示的名字
2. `check` 在目标机器上跑, 退出码为 `0` 才算过
3. `timeout` 默认 90 秒, 只管 `check` 这一步

输出会完整读到内存里再写进报告, log 别太长, 也别把密钥打出来

### Docker

`image` 用宿主已有的镜像, 里面要有 `sh`, `sleep`, `cat`, `chmod`, `uname`, `id` 和 `/etc/os-release`

容器里用 UID `65534` 在 `/work` 下跑, 不联网, 也不挂宿主目录

- `files` 里填相对配置文件的路径, 只放小的普通文件, 复制到 `/work` 时只留文件名并加执行权限, 不同目录下的文件也别重名
- `size` 默认 `64m`, 复制进去的程序也占空间, 拿大程序测磁盘写满时先把程序装进镜像
- `platform` 填 `linux/arm64` 时, 给 ARM64 镜像单独打 tag, 在 x86_64 宿主上先配好模拟环境, 对一下镜像架构, 程序格式和实际输出, 别把 x86_64 的程序传过去

### SSH

`host` 填已经核过主机公钥的 SSH 别名, `hostname` 照目标机器上 `hostname` 的输出填

核对主机名和跑 `check` 用的是两次连接, 保持转发目标不变, 脚本写文件前再确认一次连的是哪台

这里只跑命令, 不传 `files`, 不分配 PTY, 也不创建或销毁虚拟机

SSH 超时后, 远端进程可能还在跑

## 没跑过看哪里

1. `blocked` 先看环境准备卡在哪一步
2. `fail` 看 log, 检查命令返回非零和执行中断线都会记在这里
3. 有一项没过或清理出错, `lab.py` 就会返回非零

正常结束会核对容器完整 ID 和本轮标签再删

中途断了用 `docker ps -a --filter label=ego.run` 看还有哪些容器, 确认归属后逐个处理

## 测首次连接和重连

客户端和服务端分开放, 默认 Docker 示例没开网络

要测真实 SSH 和终端交互, 可以用 SSH 后端在专用 Linux 客户端上跑脚本, 再让它连已登记的测试副本

1. 单独准备用户, 会话, 样例和端口, 先记下没连过时的状态, 再用程序自己的入口连一次, 测冷启动时别提前把服务开起来, 前台模式单独测
2. 跑 `tmux new-session -d -x 130 -y 40 -s ego-test`, 把 `ego-test` 换成本轮独有的名字
3. 用 `tmux capture-pane -p -t ego-test` 轮询到程序就绪, 记得设超时, 发完命令看新出现的标记, 别把输入回显当成结果
4. 记下服务启动标识, shell PID 和随机会话标记, 断开后换个进程连上去再对一遍, 传了文件的话对一下两端摘要
5. 脚本退出时关掉自己开的会话和转发, 想复测冷启动就恢复干净副本再跑一次
