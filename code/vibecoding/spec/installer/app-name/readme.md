# app-name

Linux 用户级安装示例，依赖 Bash 4+ 和 GNU coreutils。随附的 [app-name](app-name) 就是安装内容，无需联网或 sudo。

在此目录运行，使用临时 HOME 体验一次完整操作。

```bash
demo=$(mktemp -d)
HOME="$demo" ./install.sh --dir "$demo/tools/app-name"
"$demo/.local/bin/app-name" --version
HOME="$demo" ./install.sh --force --yes
HOME="$demo" ./install.sh --uninstall --yes
```

第一次按 Enter 选择较短路径，再输入 y。用 ↓ 选第二项会多一层 app-name。升级和卸载按命令链接定位。

- `--dir DIR` 会追加应用名。首次交互时遇到同名目录会询问，传 `--yes` 就始终追加。
- `--path PATH` 精确指定最终目录。程序位于 `PATH/bin/app-name`。
- `--force` 只更新已验证的安装。卸载保留额外文件和用户配置。

复制模板时修改 APP、VERSION、随附程序和 prepare_payload。发布包校验、多组件清单和桌面集成见 [设计规范](../DESIGN.md)。示例只处理单进程的常规失败，避免并发修改同一安装。
