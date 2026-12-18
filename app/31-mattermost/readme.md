# Mattermost 团队协作

用 [Mattermost](https://mattermost.com/) Team Edition 部署团队聊天服务，PostgreSQL 存数据，Caddy 提供 HTTPS 入口

## 首次部署

Linux 下用有 Docker 权限的普通用户操作，先装好 Docker Compose v2 和 OpenSSL

把 `192.168.1.10` 换成浏览器访问服务器用的 IPv4 地址或域名，不带协议

```sh
./init.sh 192.168.1.10
docker compose up -d
docker compose ps
```

默认 HTTPS 端口 `8065`，访问 <https://192.168.1.10:8065/>，第一次打开会进入初始化页面，创建管理员账号

`init.sh` 生成 `.env`（含随机数据库密码）和 `volumes/` 数据目录，并把 Mattermost 数据目录的属主改成容器用户 `2000`。重复运行会保留已有 `.env`，换地址或端口直接改 `.env` 后 `docker compose up -d`

## HTTPS

只开放 HTTPS 入口，Mattermost 和 PostgreSQL 都不直接暴露端口。Caddy 用 `tls internal` 自动生成本地 CA 和证书，浏览器会提示证书不受信任，确认后继续即可；证书自动续期，CA 和证书保存在 `caddy_data` 卷里

要消除提示，把本地 CA 加入客户端信任列表：

```sh
docker compose exec https sh -c 'cat /data/caddy/pki/authorities/local/root.crt' > mattermost-local-ca.crt
```

然后导入 `mattermost-local-ca.crt`。桌面端和手机客户端同样需要信任这个 CA

## Agent 与 LLM 网关（可选）

Mattermost 自带的 Agents 插件可以接入 OpenAI 兼容的模型服务。AI 服务配置不支持自定义请求头，如果网关要求额外请求头（例如 opencode Go 网关要求 `x-opencode-session`），由 Caddy 的内部代理 `:8081` 代转发并注入：

- 代理地址：`http://https:8081/<网关路径前缀>`，例如 `http://https:8081/inference/go/openai/v1`
- 上游和请求头在 `.env` 里配置：`LLM_PROXY_UPSTREAM`、`LLM_PROXY_HEADER_NAME`、`LLM_PROXY_HEADER_VALUE`
- `:8081` 只在容器网络内监听，不对外发布

在 Agents → Settings → AI services 里添加服务：

1. Service type 选 `OpenAI Compatible`
2. API URL 填 `http://https:8081/inference/go/openai/v1`（按网关实际前缀调整）
3. API Key 填网关的 key，Default model 填模型名（例如 `subq-savant-1.4-free`）
4. 网关支持 Responses API 时，Use Responses API 选 `True`

然后在 Agents → All agents 创建 agent 并选择该服务。Team Edition 免费版限制 1 个 agent、仅 DM 可用、内置工具只读

## 数据与备份

- `volumes/db/`：PostgreSQL 数据
- `volumes/app/mattermost/`：配置、附件、日志和插件

停服务后整包备份：

```sh
docker compose down
tar czf backup.tgz volumes .env
docker compose up -d
```

恢复时解包回原目录再 `docker compose up -d`

## 常用操作

1. 看日志：`docker compose logs -f mattermost`
2. 停止：`docker compose down`（加 `-v` 会连 `caddy_data` 一起删除）
3. 升级：`docker compose pull && docker compose up -d`
4. 改地址或端口：改 `.env` 里的 `MATTERMOST_HOST`、`MATTERMOST_PORT` 后 `docker compose up -d`

## 说明

- Mattermost 在 `internal` 网络里，没有外网出口。要用插件市场、邮件或推送时，把 `mattermost` 服务也加到 `edge` 网络
- 邮件通知默认未配置，需要时给 `mattermost` 服务加 `MM_EMAILSETTINGS_*` 环境变量
- 数据库密码会拼进连接串，只能使用 URL 安全的字符；`init.sh` 生成的是十六进制随机串，手动改时注意
- `MM_SERVICESETTINGS_SITEURL` 由 `MATTERMOST_HOST` 和 `MATTERMOST_PORT` 生成，换地址后重启生效
