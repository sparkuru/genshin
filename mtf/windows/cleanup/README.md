# Windows 计划任务清理

脚本可禁用 5 个与启动项提醒、用户反馈和错误报告相关的计划任务。它会保留任务定义、已安装应用和系统预配包，无需重启。

## 使用方法

将 `Cleanup.cmd`、`Restore.cmd` 和 `Cleanup.ps1` 放在同一目录。双击对应的启动文件并确认 UAC 提示，或在该目录下以管理员身份运行 Windows PowerShell 5.1。

| 操作 | 双击运行 | PowerShell 命令 |
|---|---|---|
| 禁用指定任务 | `Cleanup.cmd` | `.\Cleanup.ps1` |
| 恢复已记录的任务 | `Restore.cmd` | `.\Cleanup.ps1 -Restore` |

清理时会跳过不存在或已禁用的任务。重复运行会保留之前的恢复记录。退出码为 0 表示执行完成，包含跳过的项目。非零表示部分操作可能失败，请查看控制台提示。

恢复记录保存在 `HKLM\SOFTWARE\LocalTaskCleanup\FeedbackTasksV1`。恢复时，脚本只重新启用有记录的任务，并在成功后清除对应记录。如果清理后手动调整过这些任务，请在恢复前确认是否仍希望启用它们。

## 计划任务

路径相对于 `\Microsoft\Windows\`。不同 Windows 版本包含的任务可能不同。脚本只处理标为“禁用”的项目，修改此表不会改变脚本行为。

| 任务相对路径 | 脚本动作 | 功能 |
|---|---|---|
| Application Experience\Microsoft Compatibility Appraiser | 跳过 | 系统兼容性评估 |
| Application Experience\ProgramDataUpdater | 跳过 | 应用兼容性数据更新 |
| Application Experience\StartupAppTask | 禁用 | 扫描启动项并在数量过多时提醒用户 |
| Customer Experience Improvement Program\Consolidator | 跳过 | 客户体验改善计划 |
| Customer Experience Improvement Program\UsbCeip | 禁用 | USB 设备体验信息收集 |
| Feedback\Siuf\DmClient | 禁用 | Windows 反馈提示 |
| Feedback\Siuf\DmClientOnScenarioDownload | 禁用 | 下载反馈场景后触发反馈任务 |
| Windows Error Reporting\QueueReporting | 禁用 | 处理并尝试上传排队中的错误报告 |

禁用 `StartupAppTask` 会停止该任务的启动项提醒，已配置的自启动项仍可运行。禁用 `QueueReporting` 会影响排队报告的自动上传，Windows 错误报告服务的配置保持不变。

## 应用和预配包参考

以下清单选自 WinRust `purge` 涉及的应用，供核对包名。清理和恢复脚本均不处理这些包。预配决定新账户初始获得哪些应用，现有账户的安装状态可能不同。

| 序号 | 名称 | 包名 |
|---|---|---|
| 1 | 新版 Outlook | `Microsoft.OutlookForWindows` |
| 2 | Bing 搜索 | `Microsoft.BingSearch` |
| 3 | Cortana | `Microsoft.549981C3F5F10` |
| 4 | 天气 | `Microsoft.BingWeather` |
| 5 | 获取帮助 | `Microsoft.GetHelp` |
| 6 | 使用技巧 | `Microsoft.Getstarted` |
| 7 | 3D 查看器 | `Microsoft.Microsoft3DViewer` |
| 8 | Office Hub | `Microsoft.MicrosoftOfficeHub` |
| 9 | 微软纸牌 | `Microsoft.MicrosoftSolitaireCollection` |
| 10 | 混合现实门户 | `Microsoft.MixedReality.Portal` |
| 11 | OneNote 商店版 | `Microsoft.Office.OneNote` |
| 12 | 人脉 | `Microsoft.People` |
| 13 | Skype | `Microsoft.SkypeApp` |
| 14 | 钱包 | `Microsoft.Wallet` |
| 15 | Dev Home | `Microsoft.Windows.DevHome` |
| 16 | 时钟 | `Microsoft.WindowsAlarms` |
| 17 | 邮件和日历 | `Microsoft.windowscommunicationsapps` |
| 18 | 反馈中心 | `Microsoft.WindowsFeedbackHub` |
| 19 | 地图 | `Microsoft.WindowsMaps` |
| 20 | 录音机 | `Microsoft.WindowsSoundRecorder` |
| 21 | Xbox TCUI | `Microsoft.Xbox.TCUI` |
| 22 | Xbox 游戏覆盖层 | `Microsoft.XboxGameOverlay` |
| 23 | Xbox Game Bar | `Microsoft.XboxGamingOverlay` |
| 24 | Xbox 语音文本覆盖层 | `Microsoft.XboxSpeechToTextOverlay` |
| 25 | 手机连接 | `Microsoft.YourPhone` |
| 26 | 媒体播放器（ZuneMusic） | `Microsoft.ZuneMusic` |
| 27 | 电影和电视 | `Microsoft.ZuneVideo` |
