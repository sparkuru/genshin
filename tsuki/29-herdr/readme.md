
paste this

```text
Help me understand and set up Herdr. Read https://herdr.dev/agent-guide.md first, then walk me through it step by step.
```

## 安装

```bash
./install.sh --dir "$HOME/cargo/bin"
./install.sh --uninstall --path "$HOME/cargo/bin/herdr"
```

原入口 `install-herdr.sh` 仍可使用。已有普通安装可用 `--force` 更新。自定义 releases 链接交给原有版本管理工具维护。

Windows 沿用 `install-herdr.ps1`，`-Dir` 追加 Herdr，`-Path` 等同于 `-InstallRoot`，无人值守使用 `-Yes`。

## sync config

Python 3.11+, edit `sync.config.json` and run

```bash
./sync.sh --force
```

only the marked section changes. drop `--force` if the config is new or already matches

- config lookup: `HERDR_CONFIG_PATH` -> `XDG_CONFIG_HOME` -> `~/.config/herdr/config.toml`
- no symlink targets
- backup: a private `herdr-config-backup-*` directory under the system temp directory

`terminal.kitty_graphics = false` affects **every program** on that Herdr server

`./sync.sh` won't restart Herdr. restart the server or reconnect its client, then restart Codex

## 目录和确认

`--dir DIR` 追加 `herdr`。目录末尾重名时可选择直接使用或再追加一层。`--path PATH` 精确指定最终目录，两者互斥。
交互时检查变更后输入 y，回车取消。自动化加 `--yes`，此时 `--dir` 始终追加名称。指定 `NO_COLOR=1` 可关闭颜色。
