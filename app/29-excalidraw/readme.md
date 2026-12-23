https://github.com/excalidraw/excalidraw

用 [Excalidraw 社区协作方案](https://github.com/alswl/excalidraw-collaboration) 搭个内网白板, 支持实时协作和分享

Compose 里有前端, 协作服务, 存储服务, Redis 和 HTTPS 网关, 只有网关对外开端口

```sh
cp .env.example .env
# 将 .env 中的 EXCALIDRAW_HOST 改为客户端访问时使用的内网 IP 或域名
docker compose -f excalidraw.yaml config
docker compose -f excalidraw.yaml pull
docker compose -f excalidraw.yaml up -d
```

默认监听 `0.0.0.0:5000`, 打开 `https://<EXCALIDRAW_HOST>:5000/`

网关自己生成本地 CA 和证书, 都放在 Docker 数据卷里
浏览器会提示证书不受信任, 证书自动续期后可能还会再提示一次

浏览器不让继续访问, 或者没法协作的话, 把这个 CA 加到客户端的信任列表里
