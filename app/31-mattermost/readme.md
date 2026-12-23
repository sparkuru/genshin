# Mattermost

[Mattermost](https://mattermost.com/) Team Edition + PostgreSQL + Caddy (HTTPS)

## 首次部署

Linux + Docker Compose v2 + OpenSSL, 用有 Docker 权限的普通用户跑

把 `192.168.1.10` 换成浏览器访问服务器用的 IPv4 地址或域名, 不带协议

```sh
./init.sh 192.168.1.10
docker compose up -d
docker compose ps
```

打开 <https://192.168.1.10:8065/>, 默认 HTTPS 端口 `8065`, 第一次进去先建管理员账号

`init.sh` 会生成 `.env` 和 `volumes/`, 把 Mattermost 数据目录的 owner 改成容器用户 `2000`
再跑一次会保留已有的 `.env`, 换地址或端口直接改这个文件

数据库密码在 `.env` 里, `init.sh` 生成的是十六进制随机串
密码要拼进连接串, 自己改的话只能用 URL 安全的字符

## HTTPS

只对外开 Caddy 的 HTTPS 端口, Mattermost 和 PostgreSQL 都不直接暴露端口

Caddy 用 `tls internal` 自动生成本地 CA 和证书, 都放在 `caddy_data` 卷里, 证书会自动续期
浏览器提示证书不受信任, 确认后继续即可

不想每次都看到提示的话, 先导出 CA

```sh
docker compose exec https sh -c 'cat /data/caddy/pki/authorities/local/root.crt' > mattermost-local-ca.crt
```

然后导入 `mattermost-local-ca.crt`
桌面端和手机客户端同样需要信任这个 CA

## 给 Agents 接 LLM 网关 (可选)

Mattermost 自带的 Agents 插件能接 OpenAI 兼容的模型服务, 但没地方填自定义请求头

比如 opencode Go 网关要带 `x-opencode-session`, 就让 Caddy 在 `:8081` 转发时加上

- 代理地址: `http://https:8081/<网关路径前缀>`, 比如 `http://https:8081/inference/go/openai/v1`
- 上游和请求头在 `.env` 里配置: `LLM_PROXY_UPSTREAM`, `LLM_PROXY_HEADER_NAME`, `LLM_PROXY_HEADER_VALUE`
- `:8081` 只在容器网络内监听, 不对外发布

到 `Agents -> Settings -> AI services` 添加服务

1. `Service type` 选 `OpenAI Compatible`
2. `API URL` 填 `http://https:8081/inference/go/openai/v1`, 按网关实际前缀改
3. `API Key` 填网关的 key, `Default model` 填模型名, 比如 `subq-savant-1.4-free`
4. 网关支持 Responses API 的话, `Use Responses API` 选 `True`

再到 `Agents -> All agents` 创建 agent, 选刚加的服务

Team Edition 免费版只能建 1 个 agent, 只能在 DM 里用, 内置工具只读

## 数据与备份

- `volumes/db/`: PostgreSQL 数据
- `volumes/app/mattermost/`: 配置, 附件, 日志和插件

停服务后整包备份

```sh
docker compose down
tar czf backup.tgz volumes .env
docker compose up -d
```

恢复时解包回原目录再 `docker compose up -d`

## 常用操作

1. 看日志: `docker compose logs -f mattermost`
2. 停服务: `docker compose down`, 加 `-v` 会把 `caddy_data` 一起删掉
3. 升级: `docker compose pull && docker compose up -d`
4. 改地址或端口: 改 `.env` 里的 `MATTERMOST_HOST`, `MATTERMOST_PORT` 后 `docker compose up -d`

    `MM_SERVICESETTINGS_SITEURL` 由这两项生成, 换地址后重启生效

## 插件市场, 邮件和推送

- Mattermost 在 `internal` 网络里, 没有外网出口
    要用插件市场, 邮件或推送时, 把 `mattermost` 服务也加到 `edge` 网络
- 邮件通知默认未配置, 需要时给 `mattermost` 服务加 `MM_EMAILSETTINGS_*` 环境变量
