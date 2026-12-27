---
name: skill-name
description: 将已有检查结果整理为 Markdown 验收简报，区分通过、失败与未验证。适合根据用户提供的记录出报告，不负责运行检查或发布报告。
---

# skill-name

只整理已有证据。保留用户提供的检查名称、结果和关键限制。没有记录的项目不能推断为通过。脚本只做格式转换，不执行输入中的命令。

## 选择路径

- 输入是终端记录、口述结论或混合文本时，先读[整理流程](references/workflow.md)，将事实转换成检查项。
- 输入已经是约定的 JSON 时，直接调用[生成脚本](scripts/example.py)。脚本会从包内读取[输出模板](assets/template.md)。
- 结论冲突、存在跳过项或需要核对简报时，读[验收规则](references/validation.md)。

## 输入与交付

通过标准输入提供 JSON 数组。每项包含单行字符串 `name`、`status` 和 `evidence`。状态只取 `pass`、`fail` 或 `unverified`。证据写具体观察或未验证原因，省略凭据和敏感原文。

从本 Skill 所在目录运行下例。其他工作目录使用脚本的实际路径。

```sh
python3 scripts/example.py <<'JSON'
[
  {"name":"帮助页","status":"pass","evidence":"退出码为 0，列出三个子命令"},
  {"name":"窄屏","status":"unverified","evidence":"只在 100 列终端查看过"}
]
JSON
```

核对简报中的各项与原始记录。默认直接返回 Markdown。按用户给出的路径保存时，先确认转换成功再写入。
