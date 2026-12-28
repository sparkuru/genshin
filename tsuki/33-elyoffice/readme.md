# ElyOffice

[上游发布页](https://github.com/ELY-Open-Source/ElyOffice/releases/latest)

Linux x86_64，依赖 Bash、curl、Python 3、GNU coreutils、desktop-file-utils 和图形桌面。

```bash
./install.sh --set-default
./install.sh --force
./install.sh --uninstall
```

默认安装到 `~/cargo/bin/elyoffice`。换目录用 `--path`，路径限英文、数字和 `_./+@-`。
命令放在 `~/.local/bin`，可用 `ELYOFFICE_BIN_DIR` 修改。卸载时沿用安装时的路径和 XDG 环境。

脚本查询最新 Release，用 GitHub 发布的 SHA-256 校验 AppImage 后解压，不需要 FUSE。
已有最新安装包可传 `--appimage FILE`，仍需联网查询校验值。
更新前先退出套件，使用 `--force` 替换脚本管理的安装和未修改的受管菜单项。
安装目录只存程序，升级和卸载会移除整个旧目录。卸载保留应用数据。

运行 `elyoffice` 选择组件，也可以直接用 `ely-table 文件.xlsx`。
桌面菜单注册七个组件。只有传入 `--set-default` 才按上游 desktop 声明设置文件默认应用，之前的处理程序排在后面。

| 命令 | 文件 |
| --- | --- |
| ely-doc | DOC、DOCX、ODT、RTF |
| ely-table | XLS、XLSX、ODS、CSV、TSV |
| ely-show | PPT、PPTX、ODP |
| ely-pdf | PDF、EPUB |
| ely-mark | Markdown |
| ely-mail | EML |
| ely-tree | 右键打开目录，保留默认文件管理器 |

不主动更改 mailto 协议。WPS、ET、DPS 未列在上游文件关联中。

启动器直接使用解压目录里的引擎。已有 AppImage 登录服务会迁移到新路径，首次安装不会新增登录服务。
再次直接运行原 AppImage 会让上游重写菜单和服务路径，可用 `./install.sh --force` 恢复。

## 目录和确认

`--dir DIR` 追加 `elyoffice`。目录末尾重名时可选择直接使用或再追加一层。`--path PATH` 精确指定最终目录，两者互斥。
交互时检查变更后输入 y，回车取消。自动化加 `--yes`，此时 `--dir` 始终追加名称。指定 `NO_COLOR=1` 可关闭颜色。
