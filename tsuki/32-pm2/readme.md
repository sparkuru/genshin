https://pm2.keymetrics.io/

## 安装

入口 `./install.sh` 和 `./install-pm2.sh` 等价。已有受管运行时会复用，安装前会列出环境文件和 shell 配置。升级仍需另选新目录。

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

## 目录和确认

`--dir DIR` 追加 `pm2`。目录末尾重名时可选择直接使用或再追加一层。`--path PATH` 精确指定最终目录，两者互斥。
交互时检查变更后输入 y，回车取消。自动化加 `--yes`，此时 `--dir` 始终追加名称。指定 `NO_COLOR=1` 可关闭颜色。
