download url：https://mirrors.aliyun.com/ubuntukylin/pool/partner/wps-office_12.1.0.17881_amd64.deb

`./clean.sh` 脚本，作用是

1. **尽可能去掉一切与云服务相关的服务**，只保留最纯粹的 word、ppt、excel 编辑、查看体验，使用后大概率无法正常登陆
2. 清除掉 wps-office 创建的各种隐私跟踪文件（包括最近打开的文件、备份的文件目录信息等）

## 安装与卸载

```bash
./install.sh --dir "$HOME/cargo/bin"
./install.sh --path "$HOME/cargo/bin/wps-office" --uninstall
```

保留原入口 `install-wps-office-green.sh` 和 `--install-dir`。可用 `--deb FILE` 指定本地包，或用 `--url URL` 切换下载源。安装到新目录或空目录，更新已验证的便携包加 `--force`。

`--yes` 只生成便携包。要注册桌面菜单和命令，进入安装目录执行 `./install-local.sh --link-bin`。加 `--set-default` 才接管文件关联，`--privacy-mode` 会在退出时清理用户数据。

卸载默认保留配置和文档恢复数据。安装目录内的 `./uninstall.sh --purge-user-data` 会单独确认清理范围。旧版无摘要时，使用新版安装器的 `--uninstall` 撤销可识别的入口，完整程序移至旁边的隐藏备份目录。

## 目录和确认

`--dir DIR` 追加 `wps-office`。目录末尾重名时可选择直接使用或再追加一层。`--path PATH` 精确指定最终目录，两者互斥。
交互时检查变更后输入 y，回车取消。自动化加 `--yes`，此时 `--dir` 始终追加名称。指定 `NO_COLOR=1` 可关闭颜色。
