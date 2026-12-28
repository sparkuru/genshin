# Snipaste

```bash
./install.sh --dir "$HOME/cargo/bin"
./install.sh --path "$HOME/cargo/bin/snipaste" --force
./install.sh --path "$HOME/cargo/bin/snipaste" --uninstall
```

原入口 `install-snipaste.sh` 仍可使用。省略位置沿用 `~/.local/bin/snipaste`。从上游下载并解压 Linux AppImage，安装 OCR 辅助脚本和桌面入口。下载地址没有固定校验值。

新版记录程序目录摘要。额外文件或本地修改会阻止覆盖。旧版可识别的安装用新版 `--uninstall` 撤销桌面链接后，完整目录移至旁边的隐藏备份目录。

## 目录和确认

`--dir DIR` 追加 `snipaste`。目录末尾重名时可选择直接使用或再追加一层。`--path PATH` 精确指定最终目录，两者互斥。
交互时检查变更后输入 y，回车取消。自动化加 `--yes`，此时 `--dir` 始终追加名称。指定 `NO_COLOR=1` 可关闭颜色。
