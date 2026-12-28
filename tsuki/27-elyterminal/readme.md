
我认为没法开箱即用, 兼容性垃圾的终端生态软件都是 shit

比如 MacOS 的终端

---

推荐 elyterminal: https://github.com/ELY-Open-Source/ELYTerminal.git

## 安装

Linux x86_64 / macOS Apple Silicon, 需要 `curl` 和 Python 3
Linux 还得有图形桌面, 装好上游要求的运行库

下载并校验最新 release, 重装要覆盖已有文件就加 `--force`

```bash
./install.sh --path "$HOME/.local/opt/elyterminal"
```

Linux 会注册到当前用户的应用菜单, macOS 的 app 放在 `--path` 指定的目录

命令默认链接到 `~/.local/bin/elyterminal`, 要换目录改 `ELYTERMINAL_BIN_DIR`

## 卸载

保留配置, Linux 的 `XDG_DATA_HOME` 要和安装时一样

```bash
./install.sh --uninstall --path "$HOME/.local/opt/elyterminal"
```

## 同步配置

需要 Python 3.9+, 先关掉 ELYTerminal, 免得退出时又把配置写回去

改 `sync.config.json`, 跑 `./sync.sh`
初始的语言, 主题和字体取自当前 ELYTerminal 配置, 其他设置不动

对象按字段合并, 数组和其他值整个替换
字段和值要符合 ELYTerminal 的格式, 否则应用不会加载

要改已有配置才需要 `./sync.sh --force`, 第一次创建或配置没变都不用加
原文件会备份到临时目录下私有的 `elyterminal-config-backup-*` 目录

默认改这里, 配置文件不能是软链接

- Linux: `${XDG_CONFIG_HOME:-$HOME/.config}/ELYTerminal/settings.json`
- macOS: `~/Library/Application Support/ELYTerminal/settings.json`

换路径用 `ELYTERMINAL_CONFIG_PATH` 或 `./sync.sh --path /path/to/settings.json`

便携版用的是可执行文件旁边的 `data` 目录, 得手动指定里面的 `settings.json`

## 目录和确认

`--dir DIR` 追加 `elyterminal`。目录末尾重名时可选择直接使用或再追加一层。`--path PATH` 精确指定最终目录，两者互斥。
交互时检查变更后输入 y，回车取消。自动化加 `--yes`，此时 `--dir` 始终追加名称。指定 `NO_COLOR=1` 可关闭颜色。
