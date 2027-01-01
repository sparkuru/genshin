# ReaHive

给 Agent 一个节点地址，它就能把指定文件发给 [REA](https://github.com/morluto/rea)，拿回 JSON 证据。客户端和节点使用同一个分发包。客户端只需 Python 3.10+。部署节点需要 Linux x86-64、Python 3.10+、Git、Docker Engine 和 BuildKit，部署用户须有本机 Docker 权限。

## 交给 Agent 安装

把分发包和下面这句话一起发给能操作目标设备的 Agent，或解压后让它打开 reahive 目录。

> 请解压 ReaHive，先读包内 reahive/AGENTS.md，按里面的步骤帮我安装到当前客户端，用内置样例验证。已有的配置请保留。

已有节点时补上节点名称和 URL。想在本机运行分析时直接说「部署本机节点，仅本机使用」。从源码或已安装目录操作时，安装指引在 `installer/AGENTS.md`。

## 只用别人已部署的节点

解压包，在解压目录的上一级执行。把示例地址替换成节点实际地址。

```sh
tar -xzf reahive.tar.gz
python3 reahive/install.py --prefix "$HOME/.local/share/reahive" \
  --connect lab=http://192.168.9.13:7891 --cli --codex --opencode
~/.local/bin/reahive health
~/.local/bin/reahive decompile /opt/reahive/sample ticket_price --json
```

客户端安装不会克隆上游或调用 Docker。按需选择客户端。dsh 使用 `--dsh-home /实际的/dsh-home`，其他客户端使用 `--skills-dir /实际的/skills`。加 `--cli` 会链接到 `~/.local/bin/reahive`。遇到已有同名入口指向其他位置时会停止。让 Agent 重新发现技能后，可以直接问

> 用 reahive 在 lab 上分析内置样例的 ticket_price 函数。用白话解释计算公式并给出证据。

内置样例已经在节点中，预期返回值等价于数量乘 7 再加 13。对自己的文件，直接说「用 ReaHive 分析 /path/to/app.apk，识别文件类型」。客户端会自动将指定文件发到当前默认节点，无需再次确认。临时使用其他节点时再指定节点名。

## 在自己的电脑上安装

进入解压后的 reahive 目录。用有 Docker 权限的普通用户运行。首次安装在最终位置的 rea/ 克隆官方仓库，构建镜像并实际反编译样例。安装系统服务时需要 sudo，服务进程以安装用户运行。默认只监听 127.0.0.1:7891。

```sh
python3 install.py --prefix "$HOME/.local/share/reahive" --server --service --cli --codex
~/.local/bin/reahive health
```

没有 systemd 或只想临时使用时，省略 `--service`，在节点终端运行 `./scripts/reahive serve`。保持终端打开。以下用法都在实际安装目录下执行。

## 让可信网络中的其他设备使用

在节点上选择一个已分配的 IPv4 地址和允许访问的来源网段。下面是示例，换成自己的地址。指定 /32 可只允许一台客户端。允许多个网段时重复传 --allow。

```sh
python3 install.py --server --service --bind 192.168.9.13 --port 7891 --allow 192.168.9.0/24
```

也可以在已构建的节点前台运行 `./scripts/reahive serve --bind 192.168.9.13 --allow 192.168.9.0/24`。二者选一个。使用局域网地址时，节点自己也用该地址连接。服务拒绝 0.0.0.0 和 /0，不自动修改防火墙。

**仅限可信网络。** 服务默认使用明文 HTTP，按客户端源 IP 限制访问，没有用户身份验证。获准的设备均能消耗节点计算资源。请勿发布到公网或通过无鉴权的代理转发。客户端支持 HTTPS，可连接自行配置的可信 TLS 网关，使用系统证书校验。源地址检查以实际 TCP 对端为准。

## 节点和日常命令

在终端输入 `reahive` 查看当前节点、选择来源和常用命令。概览、节点管理、`config` 和 `doctor` 都只读写本地配置。用 `health` 单独检查连接。

```sh
reahive node                         # 查看节点
reahive node add lab http://192.168.9.13:7891
reahive node lab                     # 保存默认节点，也可用 reahive use lab
reahive --node local health          # 仅这次检查本机
reahive config                       # 对照生效值和保存值
reahive doctor                       # 检查配置
reahive node local                   # 切回本机
reahive node remove lab              # 移除未使用的节点
```

添加节点不会覆盖已有地址或主动切换。切换后，共用同一配置的终端和 Agent 在下次调用时生效。若当前 shell 设置了 `REAHIVE_NODE`，可用 `unset REAHIVE_NODE` 恢复保存值。

本地视图、健康检查和能力列表在终端使用可读排版，重定向或加 `--json` 时输出 JSON。兼容命令 `reahive nodes` 在管道中保留星号文本列表。分析结果沿用上游格式，用 `--json` 请求结构化报告。设置 `NO_COLOR=1` 关闭颜色。

`--connect 名称=URL` 会在客户端添加节点并设为默认，保留其他条目，改写前备份已有文件。可再次运行已安装目录中的 install.py 添加节点。配置位于 `~/.config/reahive/nodes.json`，格式见 [示例](nodes.example.json)。可设置 REAHIVE_CONFIG 指定另一份文件。优先级为 --node、REAHIVE_NODE、配置 default、内置 local。不会自动重试其他节点。旧版别名条目需逐一改为 URL。

```sh
reahive nodes
reahive --node lab health
reahive --node lab --version
reahive --node lab capabilities
reahive --node lab --out report.json inspect-artifact @/bin/ls --json
reahive --node lab guide
```

- 只把 @ 后面明确指定的本机普通文件发给所选节点。路径有空格时写成 `"@/path/to/my file"`。内置示例是唯一允许直接引用的节点路径。
- --out 写到客户端新文件，不覆盖现有文件。服务不持久保存报告。检查 normalized_result、evidence_id 和 limitations。上游的 --help 和 guide 可能列出节点未开放的操作，以 capabilities 为准。
- 每次分析启动一次性容器，非 root、无网络、只读根、无宿主机挂载。每次最多一个 256 MiB 文件，两个并发作业，分析超时 600 秒，返回上限 32 MiB。忙时返回 429。容器间不共享会话。
- 服务提供 GET /health、GET /v1/capabilities、POST /v1/run。客户端通过 HTTP 直接连接节点，不要求远程登录、Docker 权限或代理环境变量。服务不提供部署、命令执行或路径浏览接口。

## 更新、验证与分发

更新独立安装的客户端时，从新版解压目录运行 `python3 install.py --prefix "$HOME/.local/share/reahive" --cli --codex`，将路径和客户端选项换成原安装值。省略 `--connect` 可保留当前默认节点。若客户端直接链接到源码仓库，更新仓库即可。

在节点安装目录更新官方代码。只有已提交的 HEAD 快照会送入构建环境。上游 CLI 和官方 Skill 同步进入镜像。检查通过后才切换 reahive:active。建议每个节点一次只做一个部署。

```sh
git -C rea pull --ff-only
./scripts/reahive deploy
systemctl status reahive
```

deploy 和 serve 只操作当前主机。可通过 deploy --version 7.2.0 改用 npm 发布版。--lite 省略 Ghidra，只验证 ELF 识别。回退时在节点用 `docker tag 之前的镜像ID reahive:active`。更新 Wrapper 时重新用新包执行原安装命令，已有上游 checkout 和未提交修改会保留。服务参数改变时重跑带 --service 的安装命令。停止服务用 `sudo systemctl disable --now reahive`，不会删除镜像。

```sh
python3 tests/smoke.py --node lab
python3 install.py --pack reahive.tar.gz
```

验收脚本需要 cc，检查客户端文件哈希、远端识别和官方指南。分发包不包含上游 checkout、个人节点配置、镜像或分析数据。
