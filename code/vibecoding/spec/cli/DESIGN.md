# CLI 设计规范

让用户先找到要操作的对象，再看清它的状态，最后知道下一步可以执行什么。

沿用 Heap 的帮助页层级、Catrice 的任务树与键盘操作、NeoHive 的执行反馈。下文的排版和交互约定适用于不同语言的 CLI。Hive 是配套的可运行样机，命令名、业务分组和示例数据可以按项目替换。

## 先看效果

在本目录运行。需要 Python 3.10+，交互监控还需要支持 curses 的终端。只使用标准库。

```sh
./hive tour
./hive watch -i 1
```

`tour` 按 Enter 翻页，按 q 退出。进入 `watch` 后按两次 ↓ 选中任务，按 Enter 查看详情，Esc 返回，q 退出。所有状态均为模拟数据，`doctor --fix` 只展示成功画面。演示不会读取真实任务、连接服务或保存状态。

| 用户想知道 | 视图 | 参考命令 |
| --- | --- | --- |
| 有哪些功能，怎么调用 | Help | `./hive -h`、`./hive doctor -h` |
| 当前在哪里，状态如何 | Overview | `./hive` |
| 刚才发生了什么，如何处理 | Feedback | `./hive doctor`、`./hive doctor --fix` |
| 哪些任务属于同一组 | Snapshot | `./hive ps`、`./hive ps -v` |
| 哪个任务正在变化 | Monitor | `./hive watch` |

每个命令选择能回答问题的最简单视图。只有持续变化且需要浏览的数据才值得进入全屏。

## 视觉基础

### 用空白表达层级

以终端显示列计数，左边界为 0。使用空格，避免制表符。保留终端的字体、前景和背景。

| 元素 | 左缩进 | 样式 |
| --- | ---: | --- |
| 工具名和版本 | 0 | Cyan |
| Usage | 0 | 默认色 |
| 作用域或章节 | 0 | 粗体 |
| 功能组 | 2 | Cyan |
| 组内命令 | 4 | Cyan |
| 独立键值行、建议、选项 | 2 | 键用 Cyan |
| 描述、值 | 默认 21 | 默认色，续行对齐首字 |
| 补充提示、最近活动 | 对齐所属内容 | 弱化 |

章节和功能组之前各留一行，组内连续排列。少量命令可以省掉作用域，直接按任务分组。用树枝表达归属，用空白分隔章节，避免重复边框、横线和大幅标志。

### 用颜色表达角色

| 角色 | ANSI SGR | 使用位置 |
| --- | --- | --- |
| 主色 | `36` | 可输入的命令、分组、字段名、主任务 |
| 强调 | `1` | 章节、工作区、监控摘要 |
| 正文 | 终端默认 | 说明、普通值、任务名 |
| 次要信息 | `2` 或 `90` | 时间、示例标记、模型、活动 |
| 正常 | `32` | ✓ 成功、● 运行中 |
| 需要关注 | `33` | ! 警告或中断、○ 待审、● 长时间无活动 |
| 失败 | `31` | ✗ 操作失败、! Failed |
| 可选或跳过 | 默认或弱化 | ○ 配合文字说明 |

只给有意义的片段着色，片段结束立即复位。帮助页通常用主色、粗体和正文就够了。诊断页可给结果短句着色，密集表格只给状态单元格着色。反显整行留给当前选择。符号始终配文字，关掉颜色后仍能分辨每种状态。

### 先算宽度，再加颜色

- 同组说明起点取默认偏移 21 与「缩进 + 最长标签显示宽度 + 2」中的较大值。常规列表尽量跨组对齐。
- Hive 在不足 56 列或说明剩余不足 24 列时改为上下排列，说明比标签多缩进 2 格。不要截断用户需要复制的命令。
- 表格优先保留名称、耗时和状态。隐藏低优先级列后仍放不下时，从名称中间省略，保留前后缀，详情提供全名。
- 本样机的标签以英文为主。支持中文、组合字符和 emoji 的实现应按终端显示宽度计算，避免按字节或字符串长度切断字符。ANSI 转义序列不占列宽。

## 五种视图

### 1. Help · 从意图找到命令

首屏先给调用形式和默认行为。按操作目的分组，高频操作在前，迁移与兼容功能靠后。说明以动词开头，每行只讲一件事，短句不加句号。

```text
Hive 0.1.0  sample data
Usage: hive [command] [options]
Run hive to see the local overview.

Local service

  Health and diagnostics
    status           Show the local node and browser session
    doctor           Check the service and browser connection
    logs             Show recent service events
```

根帮助末尾保留子命令帮助入口。子命令按调用形式、用途、选项、示例展开。交互命令补充快捷键。参数默认值和限制放到对应选项旁边。

### 2. Overview · 无参数时快速定位

选择少量能帮助用户判断下一步的字段，按照身份、健康状况、上下文排列。没有数据时说明原因和首次可执行的动作。若裸命令有实际副作用，在根帮助里明确说明。

```text
Status
  Node               atlas.local
  Service            ✓ Running
  Browser            ✗ Disconnected
  Workspace          studio
  Peers              2 online, 1 discovered
```

### 3. Feedback · 给出结果与下一步

每行呈现对象、状态和可观察的事实。失败时保留有用的上下文，例如等待时长、失败对象或路径。建议区只列当前有用的动作，左侧命令可直接复制，右侧解释效果。成功且无需后续操作时自然结束。

```text
Doctor
  Service            ✓ Running on port 37889
  Sessions           ! One OpenCode session needs attention
  Browser            ✗ Connection timed out after 5 seconds
  Desktop            ○ Optional check skipped

Suggestions
  hive doctor --fix  Reconnect failed sessions
  hive logs          Inspect recent events
```

实际工具应通过退出码表达执行结果，诊断错误写入 stderr。样机的失败画面表示模拟场景，展示成功时退出码为 0。

### 4. Snapshot · 一次读完任务树

摘要给出范围、数量和异常分布。树的左侧表达归属，右侧固定对齐轮次、耗时和状态。示例中的 MA 表示主代理，SA 表示子代理。其他领域按自身对象命名。

```text
Workspace / Job                        Round  Elapsed  Status
~/studio/heap
├─ MA codex · a71f92bd
│  ├─ SA help-layout                       1   01m23s  ● Running
│  │     Read help.ts · 0s ago
│  └─ SA narrow-terminal                   2      56s  ○ Review
└─ MA opencode · ba91268c
   └─ SA installer-log                     3   03m24s  ● Silent
         Silent for 02m13s
```

默认只在运行中的任务下展示最近活动。长时间无活动时标出静默时长，仍计入运行中。`-v` 补充执行器、模型和其他任务的活动。Hive 的树最多使用 120 列，不足 58 列隐藏轮次，不足 48 列缩短状态，不足 41 列简化树枝。

### 5. Monitor · 在同一棵树上操作

沿用快照的数据顺序、列宽算法和状态语义。顶部固定摘要，中间滚动任务树，底部显示刷新间隔、暂停状态和常用键。刷新时原地更新，保持选择、折叠和滚动位置。详情页展示完整名称、耗时、模型、用量与活动时间线。

| 按键 | 行为 |
| --- | --- |
| ↑ ↓ 或 k j | 选择节点，详情中逐行滚动 |
| ← → 或 h l | 折叠、展开 |
| Enter | 切换分组，或进入任务详情 |
| Esc | 从详情返回 |
| v | 切换紧凑与详细模式 |
| p | 在树视图暂停或恢复刷新 |
| PgUp / PgDn | 翻页 |
| q | 退出并恢复终端 |

## 终端与脚本

- 交互终端按语义着色。设置 `NO_COLOR`、使用 `TERM=dumb` 或重定向输出时，普通文本关闭 ANSI 样式。全屏无色模式仍用反显指示选择。
- `ps` 输出一次后结束。`watch` 只有在输入和输出都支持交互时进入全屏，否则输出一份 JSON 快照并退出。
- `--json` 只向 stdout 写入可解析的数据，避免混入标题、提示、控制序列和进度动画。正式工具宜单独提供稳定的状态字段。
- 生产实现要考虑空列表、长名称、窗口缩放、异常退出和数据刷新失败。终端退出后应恢复光标与输入模式。

## 对照检查

```sh
COLUMNS=48 ./hive -h
COLUMNS=36 ./hive ps
NO_COLOR=1 ./hive doctor
./hive watch --json | python3 -m json.tool
```

检查说明换行后是否还能找到所属命令，去掉颜色后能否识别异常，任务名称缩短后能否区分，退出监控后终端能否正常输入。

实现入口见 [hive](./hive)，包括分组、样式、帮助页和反馈。任务树、交互监控与模拟事件见 [hive_monitor.py](./hive_monitor.py)，渲染逻辑改编自 Catrice 的 `scripts/monitor.py`。
