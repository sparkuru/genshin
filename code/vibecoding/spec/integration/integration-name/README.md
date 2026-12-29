# integration-name

用户想检查任意路径下的表格，并把报告保存到自己指定的位置。随附的 [校验工具](upstream.py) 只认当前目录的 `input.csv` 和 `result.json`。直接运行它需要手工改名、切换目录，还可能覆盖上一次的报告。

## 先跑一次

在本目录用 Python 3.10+ 运行。只用标准库，无需安装或联网。

```sh
demo=$(mktemp -d)
python3 check.py sample.csv --out "$demo/report.json"
cat "$demo/report.json"
```

[样例](sample.csv) 第 3 行的数量为负。命令退出码为 0，表示完成了校验。打开报告可以看到一条错误记录。再执行同一条校验命令，入口会拒绝覆盖已有报告。

## 对照两条调用路径

在同一终端继续执行，直接使用校验工具。

```sh
mkdir "$demo/direct"
cp sample.csv "$demo/direct/input.csv"
tool="$PWD/upstream.py"
(cd "$demo/direct" && python3 "$tool")
cmp "$demo/direct/result.json" "$demo/report.json"
```

`cmp` 应无输出并返回 0。两份报告内容相同。[调用入口](check.py) 只处理路径、临时目录、进程状态和报告交付。只有校验工具知道数量是否合法。临时目录用于避免文件冲突，工具仍以当前用户权限运行。

## 交给 Agent

> 用这个目录里的 check.py 检查 sample.csv，把报告写入新的临时目录。告诉我有没有问题、出在哪一行，并给出报告路径。

收到请求后，按用户指定的文件和新报告路径运行入口。工具正常退出时，依据报告回答。工具失败时，保留错误信息，不能根据缺少报告推断数据合格。例如，缺少 `quantity` 列会导致工具退出失败。

## 换成自己的工具

先确认真实工具是否已经支持指定输入和输出路径。如果支持，直接验证它能否满足请求。如果仍需适配，替换调用命令和报告读取逻辑，用同一份输入对照原始结果。只有实际跨主机时才增加传输和目标选择。此示例在本机运行，不模拟网络或权限隔离。
