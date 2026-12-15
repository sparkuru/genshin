# Homepage 导航与在线编辑

用 [Homepage](https://github.com/gethomepage/homepage) 做导航页，直接在浏览器里用 [code-server](https://github.com/coder/code-server) 改配置

## 首次部署

Linux 下用有 Docker 权限的普通用户操作，先装好 Docker Compose v2、Python 3.9+ 和 OpenSSL

把 `192.168.1.10` 换成浏览器访问服务器用的 IPv4 地址或域名，不带协议和端口

```sh
python3 init.py 192.168.1.10
docker compose up -d
docker compose ps
cat private/password
```

1. 看导航页：<http://192.168.1.10:8083>
2. 改配置：<https://192.168.1.10:8084/?folder=/config>，用上面查到的密码登录
    1. 第一次打开可能提示证书不受信任，在服务器上查指纹，跟浏览器里显示的核对一下：`openssl x509 -in private/cert.pem -noout -fingerprint -sha256`

导航页默认不用登录，code-server 里能打开容器终端，两个端口都只在可信网络开放

`init.py` 会生成 `.env`、随机密码、自签名证书和空白导航配置。同一个地址再跑一次会保留密码、证书、编辑器设置和导航。以后启动直接用 `docker compose up -d`

## 改导航

code-server 里打开的 `/config` 就是宿主机上的 `config/`。从左边文件树打开 `services.yaml`，第一次把文件里的 `[]` 换成下面的内容，改完按 `Ctrl+S` 保存，刷新导航页

```yaml
- 常用站点:
    - 示例:
        href: https://example.org
        description: 示例说明
```

1. 改标题、语言和布局：`settings.yaml`
2. 改小组件：`widgets.yaml`
3. 改书签：`bookmarks.yaml`

## code-server

1. 切回文件树：`Ctrl+Shift+E`
2. 显示或隐藏左侧栏：`Ctrl+B`
3. 右边还显示 Chat 的话，在命令面板里执行 `View: Toggle Secondary Side Bar`

`code-server/settings.json` 只用来初始化，默认关掉 AI、自动建议和 Git，保留活动栏。部署后要改编辑器设置，改 `editor/.local/share/code-server/User/settings.json`

`init.py` 会把 `code-server/layout/` 打包成 `editor/config-layout.vsix`，code-server 第一次启动时自动安装。打开 `/config` 时会切到文件树，收起右侧栏

## 换地址或续签证书

自签名证书有效期 825 天

1. 停服务：`docker compose down`
2. 把 `private/cert.pem` 和 `private/key.pem` 一起移到安全的备份目录，只移一个会报错
3. 换地址的话，改 `.env` 里的 `HOMEPAGE_HOST`。只续签就保留原地址
4. 用跟 `HOMEPAGE_HOST` 一样的地址重新生成证书：`python3 init.py 192.168.1.10`
5. 启动：`docker compose up -d`

## 备份和迁移

两个镜像都在 `compose.yaml` 里用摘要固定了版本，数据都在当前目录

1. 备份 `.env`、`config/`、`private/` 和 `editor/`，里面有密码、证书私钥和编辑历史，备份也要保管好
2. 这些文件和目录 都在 `.gitignore` 里，只拉 repo 拿不到
3. 换用户部署时，记得一起改文件所有者和 `.env` 里的 `PUID`、`PGID`
