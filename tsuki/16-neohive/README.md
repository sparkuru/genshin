# NeoHive · 给 Agent 使用的持久化浏览器

在 Linux 主机上为 Codex、OpenCode 和 Claude Code 配置 BrowserOS neo。默认只有本机能访问浏览器。Agent 通过 MCP 操作持久化的浏览器，用户通过 Web 桌面完成登录、扫码等操作。

## 让 Agent 安装

把仓库链接和下面这段话交给能操作目标主机的 Agent。

> 请按 https://github.com/sparkuru/genshin/tree/main/tsuki/16-neohive 的说明安装或更新 NeoHive，仅本机使用。接入已有 AI 客户端，安装 NeoHive 技能，实际验证浏览器。保护已有浏览器资料和客户端配置。

## 在主机上安装

需要 Linux、Bash、Python 3.9+、Docker Engine 和可用的 Docker Compose 插件。以日常使用客户端的用户运行，确保该用户有 Docker 权限。缺少 uv 时安装器通过 Python venv 和 pip 安装到用户目录。首次构建需要网络。

在本目录执行

```bash
./install.sh
```

默认部署到 `~/cargo/bin/neohive`，命令位于 `~/.local/bin/neohive`。确保 `~/.local/bin` 在 PATH 中。安装完成后重启客户端或重新加载 MCP 与技能。试着让 Agent “用 NeoHive 打开一个网站并读出标题”。

- `neohive assist` 打开真实浏览器桌面。若需要桌面密码，自己在私人终端运行 `neohive assist --password`。不要把密码或验证码发给 Agent。
- `neohive open --code` 打开管理台并在终端签发一次性登录码。
- `neohive doctor` 检查服务和技能，`neohive doctor --browser` 还会打开、读取并关闭空白测试页。
- `neohive install --all` 接入后来安装的客户端。支持单独指定 `codex`、`opencode`、`claude`。
- `neohive update` 从 GitHub main 更新。也可在本目录运行 `neohive update --source .` 使用本地版本。

浏览器操作与人工接管规则见 [Agent 技能](skills/neohive/SKILL.md)。

## For installation agents

1. Inspect the target user's installation, Docker Compose project, ports, client paths and existing browser profiles. Prefer NeoHive on both desktop and headless Linux. Preserve existing deployments, network policy and login state. Never silently migrate or delete a standalone profile.
2. From a trusted checkout run `./install.sh`. For an existing deployment in a different directory pass `--install-path /absolute/path`. If already using a managed installation, run `neohive update --source /path/to/16-neohive`. Avoid running the installer as another user. Resolve missing host prerequisites within authorization.
3. Confirm the installer reports a healthy HTTPS gateway, working browser tab and registered clients with skills. If tools are loaded, verify `tabs` with action `list` without disclosing private tabs. Report which clients need reload. Never print secrets in chat or open LAN ports by default.
4. For sign-in or approval, follow the [handoff instructions](skills/neohive/references/human-assistance.md). Let the user enter credentials directly in the browser, wait for confirmation, then verify the outcome.

## 安装选项与升级

从仓库的 `tsuki/16-neohive` 目录运行 `./install.sh`。默认安装到 `~/cargo/bin/neohive`，仅监听本机 7889，关闭发现并使用 `local_only`。可用 `--install-path DIR` 指定目录，首次可用 `--port 37889` 指定端口。已有部署请指定原目录。脚本保留已有节点设置，不自动迁移旧 AppImage 或其他容器的数据。

安装器使用非交互启动，自动生成首次管理员凭据。它会验证 HTTPS、MCP 以及真实浏览器标签页，再注册客户端和技能。加 `--no-clients` 可以仅部署服务。没有检测到客户端时稍后运行 `neohive install --all`。

`neohive update` 通过 Git 获取 GitHub main 的项目子目录。只从受信任的版本更新。使用 `neohive update --source DIR` 可指定本地仓库、项目或 neohive 源目录。离线分发时可传入 `--image-id sha256:…`，必须使用从同一份源码构建、已导入本机且可信的完整镜像 ID。安装器校验镜像标识和兼容性标签，来源由操作者核实。

更新保留 `data/`、`.env` 和 `config/node.toml`，部署文件备份位于输出的 `.rollback-*` 目录。已有运行实例启动失败时会尝试恢复原配置及镜像。客户端接入失败会保留已启动的新服务。手工恢复时核实目录和原镜像标签后将备份文件复制回原路径、恢复原镜像标签并运行 `docker compose up -d --no-build --wait`。发布备份不含浏览器资料，重要升级前请单独停机备份 data 及自定义网络配置。

## 在源码目录手动启动与登录

在 Docker 宿主机上运行

```sh
./deploy.sh
```

首次在终端部署时，脚本会在启动网关前要求输入两次管理员令牌，输入不回显。建议用密码管理器为每个节点生成独立的 32 位随机字符串并保存。支持 24 到 256 位英文字母、数字和 `._~+/-`，请避开系统保留的 `nhweb_`、`nhsetup_`、`nha_`、`nhp_`、`nhc_`、`nhpair_` 前缀。通过 SSH 交互部署时请分配终端（`ssh -t`）。

在管理台的“登录码或管理员令牌”框中输入该令牌。noVNC 密码和 Agent 令牌各自独立。无人值守部署或直接运行 Docker Compose 时自动生成管理员令牌。重复部署保留已有令牌。旧版升级先运行 `./deploy.sh build` 重建镜像，再运行 `./deploy.sh start` 应用更新。

```sh
./deploy.sh setup-code   # 获取临时登录码
./deploy.sh admin-token  # 在可信终端查看本节点令牌
./deploy.sh admin-set    # 交互输入新令牌，原令牌和管理会话随即失效
./deploy.sh admin-reset  # 随机生成替换令牌并显示
```

管理员令牌的本地副本位于容器内 `/data/node/admin.token`，权限为 `0600`。请保护宿主机的 `data/` 目录及备份。

默认访问 [管理台](https://127.0.0.1:7889/)。每次在交互终端执行 `neohive` 都会显示一次性管理台链接，点击即可登录，请勿分享。再次生成登录码会替换旧码，5 分钟内限用一次，登录后管理会话有效 1 小时。管理台也支持管理员令牌。登录后点击“打开浏览器”，即可在新标签页自动连接本机桌面，管理台保留在原标签页。桌面凭证最长有效 90 秒，退出管理台会撤销该凭证，已连接的桌面不会断开。断线后可从管理台重新打开，也可用独立账号密码直接访问 noVNC。

| 地址 | 用途 | 认证 |
| --- | --- | --- |
| `/` | 管理台 | 登录码或管理员令牌 |
| `/api/v1/` | 节点管理、连接列表、配对、令牌 | 管理员 Bearer，登录接口使用一次性登录码 |
| `/mcp` | Streamable HTTP MCP | Agent Bearer |
| `/vnc/` | 浏览器桌面和 WebSocket | 独立 Basic Auth，用户名 neohive |
| `/peer/v1/` | 对端身份和配对、状态、转发 | 公开身份，配对码，已配对凭据 |
| `/healthz` | 就绪状态 | 公开，仅返回 ready |

## 宿主机日常管理

在部署目录运行一次 `./deploy.sh link`，将 `neohive` 链接到用户的 `~/.local/bin`。请将该目录加入 PATH。已有同名命令会保留。也可以始终使用 `./deploy.sh`。

```sh
neohive doctor
neohive doctor --browser
neohive assist        # 直接打开 noVNC 桌面，保留当前页面
neohive install --all
neohive open          # 打开管理台，无桌面环境时显示地址
neohive open --code   # 同时签发新登录码，旧码随即失效
```

日常可用 `neohive status`、`start`、`stop`、`restart` 和 `logs`。修改部署配置后用 `start` 应用变更。

`doctor` 和 `install` 依赖宿主机的 uv，首次执行会下载 Python 依赖。诊断检查 Docker、容器、使用本节点证书验证的 HTTPS 网关和浏览器就绪状态，再通过 `deploy.sh mcp` 申请一次性令牌，完成握手并统计工具。服务或配置检查失败时返回非零退出码。

`install --all` 检测 PATH 中的 Codex、OpenCode 和 Claude Code，也可指定 `install codex`、`install opencode` 或 `install claude`。MCP 连接成功后，在用户配置中注册名为 `neohive` 的条目，使用部署脚本的绝对路径，不写入令牌。变更前在原文件旁保存权限为 0600 的 `.bak-*` 备份，请妥善保管。写入后重新读取配置校验，重启客户端加载变更。

宿主机技能分别安装在 `~/.agents/skills/neohive`、`~/.config/opencode/skills/neohive` 和 `~/.claude/skills/neohive`。容器不挂载这些目录。技能包含托管版 BrowserOS neo 操作指引、人工协助与恢复流程。安装器保留用户修改和旧技能，提示可能的冲突。显式指定客户端并加 `--replace` 才会替换其他同名接入配置。

用户需要接管时，在目标节点运行 `neohive assist`，命令会打开一次性链接并自动连接桌面，无需输入账号密码。无图形桌面时可在私人终端复制链接，90 秒内有效一次，请勿转发。noVNC 默认用户名为 `neohive`，仅用户本人在私人终端运行 `neohive assist --password` 查看密码。由用户直接登录、扫码或确认，再在对话中告知 Agent 继续。Agent 重新定位标签页并验证结果。浏览器设置 `NEOHIVE_HUMAN_HELP` 默认开启，可在 .env 设置为 false。对话提醒由客户端技能指导，不依赖专门的 MCP 求助工具。

`doctor --fix` 会启动本部署已停止的容器、补齐受管理的技能，并修复名为 `neohive` 且仍指向本机 HTTP 9010 端口或失效的 `deploy.sh mcp` 路径的条目。其他名称的 9010 连接只提示，避免影响独立部署。OpenCode 存在多份全局配置或自定义配置路径时，脚本会停止处理该客户端。

### 组网后的默认浏览器

需要让本机客户端始终使用指定节点时，把管理台显示的节点 ID 单独写入部署目录的 `config/default-node`。使用 `remote_then_local` 路由允许跨节点连接。自动签发令牌的 `neohive mcp` 默认选择文件中的节点，节点不可用时会报错。显式指定 `NEOHIVE_TARGET_NODE` 或 `NEOHIVE_LABELS` 会覆盖该默认值。自带令牌和 HTTPS 连接继续遵循令牌及服务端的路由设置。

## 远程 Codex 的 HTTPS 接入

1. 在管理台创建 Agent 令牌。每个客户端使用独立令牌，建议选择有限有效期。需要固定节点时在创建时指定。一次性令牌用于一次连接兑换，重新连接建议使用可重复兑换的令牌。
2. 在可信终端上执行以下命令，导出公开证书、查看节点指纹和客户端配置。只将公开证书通过可信渠道交给客户端，私钥始终留在节点上。

```sh
./deploy.sh certificate > neohive.pem
./deploy.sh identity
./deploy.sh client-config https
```

3. 将输出合入客户端的 Codex 配置。同机默认配置如下。

```toml
[mcp_servers.neohive]
url = "https://127.0.0.1:7889/mcp"
bearer_token_env_var = "NEOHIVE_TOKEN"
```

4. 在启动 Codex 的 Bash 终端中设置环境。交互输入令牌，避免将其写入配置、命令参数或历史记录。

```bash
export CODEX_CA_CERTIFICATE="$PWD/neohive.pem"
read -rs -p 'Agent token: ' NEOHIVE_TOKEN
export NEOHIVE_TOKEN
codex
```

使用 HTTPS 客户端时必须验证证书和主机名。新节点使用自签名服务器证书。旧 CA 身份升级时保留节点 ID、原证书和配对指纹，并签发单独的服务器证书。严格校验旧 CA 时若提示缺失 Subject Key Identifier，可用 `./deploy.sh gateway-certificate` 导出服务器证书供支持直接信任叶证书的客户端使用。浏览器中看到的叶证书指纹在旧节点上可能与节点指纹不同。

传统 MCP 客户端可用 `./deploy.sh client-config` 获取本机 stdio JSON，或用 `./deploy.sh client-config codex` 获取 stdio TOML。该模式需要本机 Docker 权限，默认每次启动签发一次性令牌，也可设置 NEOHIVE_AGENT_TOKEN_FILE 或 NEOHIVE_AGENT_TOKEN。HTTP 会话保存在进程内，重启后客户端需重新握手。传统协议按会话 ID 隔离，server/discover 模式按 Agent 令牌固定节点。

## 允许其他设备访问

默认只在宿主机的 127.0.0.1 发布网关。其他电脑上的 127.0.0.1 指向它们自己。仅在网络政策允许时，为新节点在首次启动前复制 `.env.example` 到 `.env`，按实际地址修改例如

```dotenv
NEOHIVE_BIND=192.168.1.50
NEOHIVE_PORT=7889
NEOHIVE_TLS_NAMES=192.168.1.50,neo.example.lan
```

保留默认的 COMPOSE_FILE 组合。使用受信网络和来源限制。不要对公网开放。更改监听后执行 `./deploy.sh`。证书名称只在签发时读取，已有证书不会随地址自动轮换。可以运行 `./deploy.sh client-config https neo.example.lan` 指定客户端访问的名称。多个副本应在各自 .env 中设置不同的 COMPOSE_PROJECT_NAME 和端口。

通过安装器创建的单机部署需要显式调整 `config/node.toml`。在受信任网络内按需启用 `[discovery]` 的 `enabled`，并将路由改为 `remote_then_local`。修改后重启。可设置 `config/default-node` 保持本机默认选择。运行 `neohive peers` 查看已配对、未认证候选和身份冲突。使用 `neohive pair --candidate KEY` 选择候选地址，仍须在对端独立核对 `neohive identity` 并获取 `neohive pairing-code`。发现不会自动授予权限。

两台节点之间须能直接访问对方的 HTTPS 网关。在一端生成配对码，在另一端输入地址、端口、带外核对过的节点指纹及配对码。若 NAT 导致反向地址不正确，在管理台点击“改地址”，网关会先验证对端证书与节点 ID。跨网段和 Docker 网桥不保证 mDNS 发现。原有 host 网络模式会占用 Neo 内部端口，不适合需要仅发布单个端口的部署。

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

镜像不存在或不支持交互设置管理员令牌时自动构建，更新源代码后依次运行 build 和 start。build 只构建镜像，不启动或替换容器。缺少 Buildx 时使用 Docker 传统构建器，需 Docker 仍支持该模式。首次构建需下载 APT 和 Python 依赖，默认保留上游软件源和 By-Hash 设置。仅修改应用代码时可复用锁定的依赖层。已有部署从旧版升级时在 .env 设置 NEOHIVE_IMAGE=neohive:gateway，保留原有 data 和 config。旧 NEOHIVE_NOVNC_PORT 作为 NEOHIVE_PORT 的后备值。down 保留数据。移动目录前先停机，保留权限和所有者，避免同时运行相同节点身份的两个副本。


## 目录导航

| 路径 | 用途 |
|---|---|
| `deploy.sh`、`compose*.yaml`、`Dockerfile` | 启动、编排和构建 |
| `.env.example`、`config/` | 环境变量示例与节点配置 |
| `data/` | 节点身份、凭据和浏览器数据，迁移时保留 |
| `app/` | Python 服务、管理页面与依赖锁文件 |
| `docker/` | 容器入口、健康检查和 Nginx 配置 |
| `tests/` | 自动化测试 |
| [docs/mvp.md](docs/mvp.md) | 历史设计稿 |
