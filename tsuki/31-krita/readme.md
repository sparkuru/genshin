# Krita + Wacom (Windows)

本机用过, 验证过的配置

- Krita 5.3.3 便携版 + Wacom 6.4.15-1
- Intuos BT M (CTL-6100WL), USB `VID_056A&PID_0378`

## 数位板

Krita 的数位板接口选 `Windows Ink / Windows 8+ Pointer`

Wacom 里单独给 `D:\software\krita\bin\krita.exe` 配

- 打开 `Windows Ink`
- 靠笔尖的侧键设成中键, 拖动画布
- 另一个设成擦除, 按住擦, 松开回到画笔
- 关掉笔尖双击距离

Windows 的 `笔和触控` 里关掉 `按住进行右键单击`, 备份时是 `HoldMode=3`

`WTabletServicePro` 手动启动, 插上 USB 数位板自动启动, 没配拔掉时停止
触发器用的是上面的设备 ID, 换型号得重新看一下

## 安装目录

`install-krita.ps1 -ArchivePath FILE -Dir D:\software` 会追加 `krita`。若目录末尾已是 krita，交互时会列出两个落点。精确路径使用 `-Path` 或原来的 `-Destination`。无人值守加 `-Yes`，此时 `-Dir` 始终追加名称。目标父目录需已存在。

## 下载

这里没放安装包

| 软件 | 官方下载 | 本次使用的 SHA-256 |
| --- | --- | --- |
| Krita 5.3.3 Windows x64 ZIP | [KDE 直链](https://download.kde.org/Attic/krita/5.3.3/krita-x64-5.3.3.zip) · [官方校验信息](https://download.kde.org/Attic/krita/5.3.3/krita-x64-5.3.3.zip?mirrorlist) | `87278594fac0267680303280e410578388d606aec5a290f2b0d009909f4254f0` |
| Wacom 6.4.15-1 Windows 驱动 | [Wacom 直链](https://cdn.wacom.com/u/productsupport/drivers/win/professional/WacomTablet_6.4.15-1.exe) · [版本说明与机型](https://cdn.wacom.com/u/productsupport/drivers/win/professional/releasenotes/Windows_6.4.15.html) | `05e639d68af2f411e9df5c98205fa3e66636eb6a271bbe408c36af4c40efd01c` |

Wacom 的签名发布者是 `Wacom Co., Ltd.`

```powershell
Get-FileHash 'E:\download\WacomTablet_6.4.15-1.exe' -Algorithm SHA256
Get-AuthenticodeSignature 'E:\download\WacomTablet_6.4.15-1.exe' | Format-List Status, SignerCertificate
```

驱动得用管理员权限装, 会写到 Windows 系统目录, 跑下载好的签名安装包, 按提示装完重启

看过包里有驱动文件和 Wacom Center, **没断网装过**, 不保证全程都不用联网

## 装 Krita

把这个目录拷到 Windows, 下载好 ZIP, 在 PowerShell 里跑

默认解压到 `D:\software\krita`, 父目录得先建好, 目标目录已存在就不覆盖
换路径加 `-Destination 'E:\software\krita'`

```powershell
.\install-krita.ps1 -ArchivePath 'E:\download\krita-x64-5.3.3.zip'
```

脚本会校验 ZIP 的 SHA-256, 不改 `PATH`, 不建快捷方式

Krita 是便携版, 配置还在 Windows 用户目录里, 得另外备份

## 备份

`snapshots/x/` 里是本机导出的快照, 约 100 MB, 包含本机路径, 软件使用信息和用户资源

- `krita/local/`: `kritarc`, `kritadisplayrc`, 有 `kritaopenglrc` 也一起备份
- `krita/resources/`: `%APPDATA%\krita` 下的笔刷, 预设, 工作区等用户资源和资源数据库, **不含 `.kra` 画作**
- `wacom/Wacom.wacomprefs`: Wacom 官方工具导出的当前用户配置, 包括 Krita 关联, 侧键, 双击和 Windows Ink
- `system/settings.json`, `system/wacom-trigger.txt`: Windows 笔设置和服务触发器
- `manifest.json`: 每个文件的大小和 SHA-256

## 恢复

把要用的 `snapshots/x/` 拷到 Windows, 装好对应的 Krita 和 Wacom 驱动, 接上数位板
保存画作, 完全退出 Krita

### Wacom

用官方工具 `C:\Program Files\Tablet\Wacom\PrefUtil.exe`

先在 `我的首选项` 下备份这台机器原来的设置, 再点 `恢复`, 选快照里的 `wacom\Wacom.wacomprefs`
恢复时会重启 Wacom 的用户驱动进程

Krita 和 Wacom 的应用专用配置都记了程序路径
换过路径的话, 恢复后在 `Wacom 数位板属性` 里给新的 `krita.exe` 重新建应用配置, 再看一下侧键和 Windows Ink

### Krita + Windows 笔设置

在本目录跑第一行预览, 看清楚路径再跑第二行
回滚目录不能已存在, 父目录要先建好

```powershell
.\restore-config.ps1 -SnapshotPath '.\snapshots\x' -RollbackDirectory 'E:\tmp\krita-before-restore' -RestoreWindowsPen
.\restore-config.ps1 -SnapshotPath '.\snapshots\x' -RollbackDirectory 'E:\tmp\krita-before-restore' -RestoreWindowsPen -Apply
```

脚本先校验 `manifest.json`, 再恢复 Krita 配置和整个资源目录
恢复失败会尝试撤销已经做过的 Krita 改动

- 旧配置放回滚目录的 `local/`
- 旧资源目录原地改名, 路径记在回滚目录的 `resources.json`

`-RestoreWindowsPen` 恢复 `HoldMode`, 没马上生效就注销或重启再看

不想用脚本恢复注册表也可以手动关

`Win+R` -> `control /name Microsoft.PenAndTouch` -> `笔选项` -> `按住` -> `设置` -> 取消勾选 `启用按住进行右键单击`

### 插上数位板再启动服务

要恢复这个触发器的话, 在**管理员 PowerShell** 里先预览, 再应用

```powershell
.\wacom-usb-trigger.ps1
.\wacom-usb-trigger.ps1 -Apply
```

服务没配触发器或已经是同一个才行, 有别的触发器就不覆盖
不会重启服务, 也不会加拔掉时停止的触发器

```powershell
sc.exe qtriggerinfo WTabletServicePro
Get-Service WTabletServicePro
```

---

重新打开 Krita, 画几个小圈试试笔压, 侧键拖动画布, 按住擦除, 松开回到画笔

先开了 Krita 才插数位板, 没笔压的话, 保存画作再重开 Krita
