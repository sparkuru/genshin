# BrowserOS Neo

repo: https://github.com/browseros-ai/BrowserOS.git

按运行环境选择一种安装方式
    三种方案分别管理自己的浏览器配置和数据

| 目录 | 适用场景 | 入口 |
| --- | --- | --- |
| [local/](local/readme.md) | Linux 桌面，安装 AppImage，使用桌面启动器及可选的 Codex 代理 | `./local/install.sh install --install-path ~/apps/browseros-neo` |
| [headless/](headless/readme.md) | 无桌面 Linux 服务器，使用 Docker Compose 运行 Neo 和 Nginx | `cd headless && docker compose up -d --wait` |
| [neohive/](neohive/README.md) | 需要 HTTPS、管理台、Agent 令牌或多节点调度 | `cd neohive && ./deploy.sh` |

Headless Docker 默认在所有接口发布 noVNC 6080 和 MCP 9010
    启动前请确认访问范围

neohive 默认只在宿主机 `127.0.0.1:7889` 提供 HTTPS 网关

这些目录可能含登录状态和凭据，需要单独备份

## For agents

If you are an agent helping someone deploy or maintain BrowserOS Neo, check the target host for an existing installation first. Use the table above to choose a deployment and read its guide before making changes.

1. **Choose the deployment.** Use [Local](local/readme.md) for a Linux desktop, [Headless](headless/readme.md) for a standalone server, or [NeoHive](neohive/README.md) for authenticated HTTPS access and multi-node routing.
2. **Check network access.** Headless publishes noVNC on `6080` and MCP on `9010` on all interfaces by default. NeoHive binds to `127.0.0.1:7889`. For a cluster, set each node’s bind address and TLS names before first startup and verify that each peer can reach the other.
3. **Keep credentials private.** Let the operator enter the NeoHive administrator token in a trusted terminal. Use a separate Agent token for MCP. Keep tokens, passwords and login codes out of chat, logs and commits.
4. **Verify the result.** Check container health with `docker compose ps` for Headless or `./deploy.sh status` for NeoHive. From the intended MCP client, list the tools and call `tabs` with `action="list"`. For a cluster, verify routing in both directions.
5. **Preserve existing state.** Back up configuration before upgrades. Keep browser profiles, node identities and pairing data separate for each installation. Report the endpoint, checks performed, any remaining issues and how to roll back.
