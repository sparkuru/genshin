# neohive 集群

一个目录、一个容器、一个 HTTPS 入口

## 启动与登录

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

默认访问 [管理台](https://127.0.0.1:7889/)。交互式首次启动会显示桌面密码和登录码。再次生成登录码会替换旧码，5 分钟内限用一次，登录后管理会话有效 1 小时。管理台也支持管理员令牌。退出管理台不会关闭独立的 noVNC 桌面。

| 地址 | 用途 | 认证 |
| --- | --- | --- |
| `/` | 管理台 | 登录码或管理员令牌 |
| `/api/v1/` | 节点管理、连接列表、配对、令牌 | 管理员 Bearer，登录接口使用一次性登录码 |
| `/mcp` | Streamable HTTP MCP | Agent Bearer |
| `/vnc/` | 浏览器桌面和 WebSocket | 独立 Basic Auth，用户名 neohive |
| `/peer/v1/` | 对端身份和配对、状态、转发 | 公开身份，配对码，已配对凭据 |
| `/healthz` | 就绪状态 | 公开，仅返回 ready |

## 直接接入 Codex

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
| [docs/mvp.md](docs/mvp.md) | 历史设计稿，引用的 Neo 代理源码位于同仓库的 local 目录 |
