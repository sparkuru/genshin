https://pm2.keymetrics.io/

## 安装

Linux x64 / arm64, glibc, `--path` 指向新目录或空目录

```bash
./install-pm2.sh --path "/path/to/portable/pm2/dir"
source "$HOME/.local/share/portable-pm2/env.sh"
```

## 启动

在项目根目录选一种跑

1. 直接跑 `pm2 start app.js`

2. 把 [`ecosystem.config.json`](./ecosystem.config.json) 复制到项目根目录, 改下 `name`, `script` 和 `PORT`

    默认跑一个进程, 不监听文件改动, 内存超过 `512M` 会重启, 按需改 `max_memory_restart`

    ```bash
    pm2 start ecosystem.config.json
    ```

    生产环境用 `env_production` 里的配置

    ```bash
    pm2 start ecosystem.config.json --env production
    ```

## 开机自启

```bash
pm2 save
pm2 startup
```

没开 `linger` 的话, 可以把 `pm2 startup` 换成 `pm2 startup --login`, 登录后再启动
