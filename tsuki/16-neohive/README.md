# NeoHive

给 Linux 上的 Codex, OpenCode 和 Claude Code 用的持久化浏览器, 默认只有本机能访问

Agent 通过 MCP 操作 BrowserOS neo, 要登录, 扫码的时候自己打开 Web 桌面

## 让 Agent 安装

把 repo 链接和这段话发给能操作目标主机的 Agent

> 请按 https://github.com/sparkuru/genshin/tree/main/tsuki/16-neohive 的说明安装或更新 NeoHive，仅本机使用。接入已有 AI 客户端，安装 NeoHive 技能，实际验证浏览器。保护已有浏览器资料和客户端配置。

## 在主机上安装

Linux + Bash + Python 3.9+ + Docker Engine + Docker Compose 插件

平时用哪个用户跑客户端就用哪个, 需要有 Docker 权限
没装 uv 的话安装脚本会用 Python venv 和 pip 装到用户目录, 第一次构建需要联网

在 `tsuki/16-neohive` 下跑

```bash
./install.sh
```

默认装到 `~/cargo/bin/neohive`, 命令在 `~/.local/bin/neohive`, 记得把 `~/.local/bin` 加到 `PATH`

重启客户端或者重新加载 MCP 和技能, 试试让 Agent “用 NeoHive 打开一个网站并读出标题”

- `neohive assist` 打开浏览器桌面, 要看密码的话自己在私人终端跑 `neohive assist --password`, 别把密码或验证码发给 Agent
- `neohive open --code` 打开管理台并在终端签发一次性登录码
- `neohive doctor` 检查服务和技能, `neohive doctor --browser` 还会打开一个空白测试页, 读完再关掉
- 后装的客户端用 `neohive install --all` 接入, 也可以单独指定 `codex`, `opencode` 或 `claude`
- `neohive update` 从 GitHub main 更新, 用本地版本就在本目录跑 `neohive update --source .`

浏览器操作与人工接管规则见 [Agent 技能](skills/neohive/SKILL.md)

## For installation agents

1. Inspect the target user's installation, Docker Compose project, ports, client paths and existing browser profiles. Prefer NeoHive on both desktop and headless Linux. Preserve existing deployments, network policy and login state. Never silently migrate or delete a standalone profile.
2. From a trusted checkout run `./install.sh`. For an existing deployment in a different directory pass `--install-path /absolute/path`. If already using a managed installation, run `neohive update --source /path/to/16-neohive`. Avoid running the installer as another user. Resolve missing host prerequisites within authorization.
3. Confirm the installer reports a healthy HTTPS gateway, working browser tab and registered clients with skills. If tools are loaded, verify `tabs` with action `list` without disclosing private tabs. Report which clients need reload. Never print secrets in chat or open LAN ports by default.
4. For sign-in or approval, follow the [handoff instructions](skills/neohive/references/human-assistance.md). Let the user enter credentials directly in the browser, wait for confirmation, then verify the outcome.

## 安装选项和升级

`./install.sh` 默认只监听本机的 `7889`, 关闭发现, 路由用 `local_only`

- 换目录加 `--install-path DIR`, 已经部署过就填原目录
- 第一次安装可以用 `--port 37889` 指定端口
- 只部署服务加 `--no-clients`, 没检测到客户端也可以之后再跑 `neohive install --all`

脚本保留已有的节点设置, 不会自动迁移旧 AppImage 或其他容器的数据

安装时非交互启动, 自动生成首次管理员凭据
先验证 HTTPS, MCP 和真实浏览器标签页, 再注册客户端和技能

### 更新

只从可信的版本更新

1. `neohive update` 用 Git 从 GitHub main 拉项目子目录
2. `neohive update --source DIR` 指定本地仓库, 项目或 neohive 源目录
3. 离线分发可以加 `--image-id sha256:…`, 填已经导入本机的完整镜像 ID
    镜像得用同一份源码构建, 安装器只校验镜像标识和兼容性标签, 来源要自己核实

更新会保留 `data/`, `.env` 和 `config/node.toml`, 部署文件备份在输出的 `.rollback-*` 目录里
这里没备份浏览器资料, 重要升级前先停机, 单独备份 `data/` 和自定义网络配置

原来在跑的实例更新后起不来, 脚本会尝试恢复原配置和镜像
如果只是客户端接入失败, 新服务会保留

手动恢复先核实备份目录和原镜像标签, 把备份文件拷回原路径, 恢复原镜像标签, 再跑 `docker compose up -d --no-build --wait`

## 在源码目录手动启动

在 Docker 宿主机上跑, SSH 交互部署记得分配终端 (`ssh -t`)

```sh
./deploy.sh
```

第一次在终端部署, 启动网关前要输两次管理员令牌, 输入不回显

- 建议用密码管理器给每个节点单独生成并保存一个 32 位随机串
- 长度 24 到 256 位, 可以用英文字母, 数字和 `._~+/-`
- 避开系统保留的前缀 `nhweb_`, `nhsetup_`, `nha_`, `nhp_`, `nhc_`, `nhpair_`

无人值守部署或直接跑 Docker Compose 会自动生成管理员令牌, 重复部署保留已有令牌
旧版升级先跑 `./deploy.sh build` 重建镜像, 再跑 `./deploy.sh start` 应用更新

```sh
./deploy.sh setup-code   # 获取临时登录码
./deploy.sh admin-token  # 在可信终端查看本节点令牌
./deploy.sh admin-set    # 交互输入新令牌，原令牌和管理会话随即失效
./deploy.sh admin-reset  # 随机生成替换令牌并显示
```

管理员令牌在容器内有一份副本 `/data/node/admin.token`, 权限 `0600`
保管好宿主机的 `data/` 和备份

## 登录

[管理台](https://127.0.0.1:7889/) 里找到 `登录码或管理员令牌`, 填上面的令牌
noVNC 密码, Agent 令牌和管理员令牌各自独立

也可以直接在交互终端跑 `neohive`, 每次都会给一个一次性管理台链接, 点开就能登录, 别分享出去
登录码 5 分钟内只能用一次, 重新生成旧码就失效了, 登录后管理会话有效 1 小时

点 `打开浏览器`, 新标签页自动连上本机桌面, 原来的标签页还是管理台
桌面凭证最长有效 90 秒, 退出管理台会撤销凭证, 已经连上的桌面不会断
断了再从管理台打开, 或者用独立账号密码直接连 noVNC

| 地址 | 用途 | 认证 |
| --- | --- | --- |
| `/` | 管理台 | 登录码或管理员令牌 |
| `/api/v1/` | 节点管理, 连接列表, 配对, 令牌 | 管理员 Bearer, 登录接口使用一次性登录码 |
| `/mcp` | Streamable HTTP MCP | Agent Bearer |
| `/vnc/` | 浏览器桌面和 WebSocket | 独立 Basic Auth, 用户名 neohive |
| `/peer/v1/` | 对端身份和配对, 状态, 转发 | 公开身份, 配对码, 已配对凭据 |
| `/healthz` | 就绪状态 | 公开, 仅返回 ready |

## 宿主机日常管理

在部署目录跑一次 `./deploy.sh link`, 把 `neohive` 链接到 `~/.local/bin`, 记得把这个目录加到 `PATH`
已有同名命令会保留, 也可以一直用 `./deploy.sh`

```sh
neohive doctor
neohive doctor --browser
neohive assist        # 直接打开 noVNC 桌面，保留当前页面
neohive install --all
neohive open          # 打开管理台，无桌面环境时显示地址
neohive open --code   # 同时签发新登录码，旧码随即失效
```

平时用 `neohive status`, `neohive start`, `neohive stop`, `neohive restart` 和 `neohive logs`
改完部署配置跑 `neohive start`

### 检查服务和接入客户端

`doctor` 和 `install` 都要用宿主机的 uv, 第一次跑会下载 Python 依赖

`neohive doctor` 先检查 Docker, 容器和浏览器是否就绪, 用本节点证书验证 HTTPS 网关
再通过 `deploy.sh mcp` 申请一次性令牌, 握手后统计工具, 服务或配置检查失败返回非零退出码

`neohive install --all` 会找 `PATH` 里的 Codex, OpenCode 和 Claude Code, 也可以单独跑

1. `neohive install codex`
2. `neohive install opencode`
3. `neohive install claude`

MCP 连上后才往用户配置里写 `neohive`, 用部署脚本的绝对路径, 不写令牌
改之前会在原文件旁边留一份 `.bak-*`, 权限 `0600`, 备份也要保管好
写完会重新读取配置校验, 重启客户端加载变更

技能装在宿主机上, 容器不挂载这几个目录

- `~/.agents/skills/neohive`
- `~/.config/opencode/skills/neohive`
- `~/.claude/skills/neohive`

托管版 BrowserOS neo 怎么用, 怎么接管和恢复都写在技能里
安装器会保留自己改过的内容和旧技能, 有冲突会提示
要替换其他同名接入配置, 得指定客户端再加 `--replace`

### 自己接管浏览器

在目标节点跑 `neohive assist`, 自动打开一次性链接连上桌面, 不用输账号密码
没图形桌面就从私人终端复制链接, 90 秒内只能用一次, 别转发

noVNC 默认用户名 `neohive`, 密码只限本人在私人终端跑 `neohive assist --password` 查看

自己登录, 扫码或确认完, 在对话里告诉 Agent 继续, Agent 会重新找标签页验证结果
浏览器的 `NEOHIVE_HUMAN_HELP` 默认开启, 要关就在 `.env` 里设成 `false`
对话里的提醒靠客户端技能, 不依赖专门的 MCP 求助工具

### 自动修复

普通 `neohive doctor` 在服务和新 MCP 连接检查通过后，会检查当前用户的 OpenCode 2 本地后台服务。
从任意目录运行即可。它会逐个检查已加载的项目，仅对指向本部署且状态为 `failed` 的 `neohive` 重连一次，随后确认状态变为 `connected`。
已连接、已禁用或另行配置的条目保持原样。重连失败会返回非零退出码，可在相应项目内运行 `opencode mcp list` 查看状态。

该检查使用 OpenCode 2.6.3 的本机 API，不会启动 OpenCode、重启容器或重放浏览器操作。Codex 和 Claude Code 的现有会话仍需在客户端内重新连接。

`neohive doctor --fix` 会启动本部署停掉的容器, 补齐受管理的技能

只修名为 `neohive` 且还指向本机 HTTP 端口 `9010` 或失效的 `deploy.sh mcp` 路径的条目
其他名字的 `9010` 连接只提示, 免得影响独立部署
OpenCode 有多份全局配置或自定义配置路径时, 脚本会停止处理这个客户端

### 组网后的默认浏览器

想让本机客户端固定用某个节点, 把管理台里的节点 ID 单独写到部署目录的 `config/default-node`
跨节点连接要用 `remote_then_local` 路由

自动签发令牌的 `neohive mcp` 默认读这个文件, 节点不可用会报错
指定了 `NEOHIVE_TARGET_NODE` 或 `NEOHIVE_LABELS` 就以指定的为准
自带令牌和 HTTPS 连接还是按令牌和服务端的路由设置走

## 远程 Codex 的 HTTPS 接入

先在管理台创建 Agent 令牌, 每个客户端单独用一个, 建议设有效期
要固定节点就在创建时指定, 一次性令牌只能兑换一次连接, 需要重连建议用可重复兑换的令牌

在可信终端导出公开证书, 看节点指纹和客户端配置
只通过可信渠道把公开证书给客户端, 私钥留在节点上

```sh
./deploy.sh certificate > neohive.pem
./deploy.sh identity
./deploy.sh client-config https
```

把输出合到客户端的 Codex 配置里, 同机默认是

```toml
[mcp_servers.neohive]
url = "https://127.0.0.1:7889/mcp"
bearer_token_env_var = "NEOHIVE_TOKEN"
```

在启动 Codex 的 Bash 里交互输入令牌, 别写进配置, 命令参数或历史记录

```bash
export CODEX_CA_CERTIFICATE="$PWD/neohive.pem"
read -rs -p 'Agent token: ' NEOHIVE_TOKEN
export NEOHIVE_TOKEN
codex
```

HTTPS 客户端必须验证证书和主机名

- 新节点用自签名服务器证书
- 旧 CA 身份升级会保留节点 ID, 原证书和配对指纹, 另签一张服务器证书, 所以浏览器里的叶证书指纹可能和节点指纹不同

严格校验旧 CA 时如果提示缺 Subject Key Identifier, 客户端又支持直接信任叶证书, 可以用 `./deploy.sh gateway-certificate` 导出服务器证书

### 本机 stdio

传统 MCP 客户端需要本机 Docker 权限

1. JSON: `./deploy.sh client-config`
2. TOML: `./deploy.sh client-config codex`

默认每次启动签发一次性令牌, 也可以设 `NEOHIVE_AGENT_TOKEN_FILE` 或 `NEOHIVE_AGENT_TOKEN`

---

HTTP 会话存在进程里, 重启后客户端要重新握手
传统协议按会话 ID 隔离, `server/discover` 模式按 Agent 令牌固定节点

## 允许其他设备访问

网关默认只在宿主机的 `127.0.0.1` 发布, 别的电脑上填 `127.0.0.1` 连的是它自己

只在网络政策允许的可信网络里用, 限制访问来源, 别对公网开放

新节点第一次启动前把 `.env.example` 复制成 `.env`, 按实际地址改

```dotenv
NEOHIVE_BIND=192.168.1.50
NEOHIVE_PORT=7889
NEOHIVE_TLS_NAMES=192.168.1.50,neo.example.lan
```

保留默认的 `COMPOSE_FILE` 组合, 改完监听跑 `./deploy.sh`
证书名称只在签发时读, 改地址不会自动换证书

指定客户端访问的名称用 `./deploy.sh client-config https neo.example.lan`
跑多个副本的话, 各自的 `.env` 里要用不同的 `COMPOSE_PROJECT_NAME` 和端口

### 配对

用安装器装的单机版要改 `config/node.toml`
在可信网络里按需打开 `[discovery]` 下的 `enabled`, 路由改成 `remote_then_local`, 改完重启
本机默认用哪个节点可以写到 `config/default-node`

1. `neohive peers` 看已配对的节点, 未认证的候选和身份冲突
2. `neohive pair --candidate KEY` 选候选地址
3. 发现了也不会自动授权, 还得在对端单独核对 `neohive identity`, 用 `neohive pairing-code` 拿配对码

两个节点得能直接访问对方的 HTTPS 网关
一边生成配对码, 另一边填地址, 端口, 带外核对过的节点指纹和配对码

NAT 导致反向地址不对的话, 在管理台点 `改地址`, 网关会先验证对端证书和节点 ID
跨网段和 Docker 网桥不保证能用 mDNS 发现对方
原来的 host 网络模式会占用 Neo 内部端口, 只想发布一个端口的话不适合用

## 维护

```sh
./deploy.sh status
./deploy.sh logs
./deploy.sh novnc-password
./deploy.sh build
./deploy.sh start
./deploy.sh stop
./deploy.sh down
```

镜像不存在或不支持交互设置管理员令牌时会自动构建
更新源码后先跑 `./deploy.sh build` 再跑 `./deploy.sh start`, 只跑 `build` 不会启动或替换容器

没装 Buildx 会用 Docker 传统构建器, 前提是 Docker 还支持
第一次构建要下载 APT 和 Python 依赖, 默认保留上游软件源和 By-Hash 设置
只改应用代码可以复用锁定的依赖层

旧版升级记得在 `.env` 里设 `NEOHIVE_IMAGE=neohive:gateway`, 保留原来的 `data/` 和 `config/`
旧的 `NEOHIVE_NOVNC_PORT` 仍然是 `NEOHIVE_PORT` 的后备值

`./deploy.sh down` 会保留数据, 移目录前先停机, 保留权限和所有者
别同时跑两个节点身份相同的副本


## 目录导航

| 路径 | 用途 |
|---|---|
| `deploy.sh`, `compose*.yaml`, `Dockerfile` | 启动, 编排和构建 |
| `.env.example`, `config/` | 环境变量示例与节点配置 |
| `data/` | 节点身份, 凭据和浏览器数据, 迁移时保留 |
| `app/` | Python 服务, 管理页面与依赖锁文件 |
| `docker/` | 容器入口, 健康检查和 Nginx 配置 |
| `tests/` | 自动化测试 |
| [docs/mvp.md](docs/mvp.md) | 历史设计稿 |
