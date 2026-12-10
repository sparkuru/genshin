
我认为没法开箱即用, 兼容性垃圾的终端生态软件都是 shit

比如 MacOS 的终端

---

推荐 elyterminal: https://github.com/ELY-Open-Source/ELYTerminal.git

## 安装

```bash
./install.sh --path "$HOME/.local/opt/elyterminal"
```

安装器下载并校验最新发布版本，支持 Linux x86_64 和 macOS Apple Silicon，需要 `curl` 和 Python 3。Linux 还需要图形桌面及上游要求的运行库，安装时会注册用户级应用菜单；macOS 应用包位于指定目录。

命令链接默认放在 `~/.local/bin/elyterminal`，可用 `ELYTERMINAL_BIN_DIR` 修改。重新安装并替换已有文件时加 `--force`；卸载使用 `./install.sh --uninstall --path "$HOME/.local/opt/elyterminal"`，保留配置。Linux 卸载时需使用安装时相同的 `XDG_DATA_HOME`。

## 同步配置

编辑 `sync.config.json`，运行 `./sync.sh`。
	其中初始的语言、主题和字体设置取自当前 ELYTerminal 配置；
	其他设置不受管理。
	对象按字段合并，数组和其他值整体替换。

已有配置需要更新时，运行 `./sync.sh --force`；
	脚本会将原文件备份到临时目录中的私有 `elyterminal-config-backup-*` 目录，保留未管理的设置。
	首次创建配置或配置没有变化时不需要 `--force`。
	请先关闭 ELYTerminal，以免应用保存设置时覆盖同步结果。

默认目标为 Linux 的 `${XDG_CONFIG_HOME:-$HOME/.config}/ELYTerminal/settings.json` 
	或 macOS 的 `~/Library/Application Support/ELYTerminal/settings.json`。
	可以设置 `ELYTERMINAL_CONFIG_PATH` 
	或使用 `./sync.sh --path /path/to/settings.json` 指定其他路径；
	如果使用可执行文件旁的便携 `data` 目录，需显式指定其中的 `settings.json`。

同步需要 Python 3.9 及以上版本，不接受指向符号链接的配置文件。
	`sync.config.json` 中的字段和值需符合 ELYTerminal 的设置格式；应用不会加载不合法的设置。
