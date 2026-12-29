# 帮用户安装 ReaHive

本指引只适用于安装、接入和更新。用户只想了解方案时先解释，不启动安装。日常分析按安装目录下的 SKILL.md 操作。

## 先判断这台设备的用途

沿用用户已经给出的选择。检查当前客户端、已有 ReaHive 链接和节点配置，避免输出整个配置。缺少决定时一次问清，例如「这台设备要连接已有节点，还是自己运行分析？如果已有节点，请给我地址。」

- **已有节点**。安装客户端即可。需要节点 URL 和目标 Agent。没有地址时不猜测、不扫描局域网、不自动改成本机部署。README 里的地址仅作示例。
- **只在本机分析**。安装节点和当前客户端，默认监听 127.0.0.1:7891。
- **给其他设备共享**。明确要绑定的本机 IPv4、端口和可信来源 CIDR。告知用户默认 HTTP 明文且无密码，获准设备可以提交文件和占用算力。未明确授权不要开放局域网、修改防火墙或发布到公网。

## 用包内的 install.py 安装

确认来源可信，在包根目录找到 install.py 和 README.md（若本文件位于 installer 目录，则进入上一级）。使用 Python 3.10+。先核对已安装位置和冲突。优先沿用已有可信安装，否则选解压目录外的持久路径，例如 `$HOME/.local/share/reahive`。--prefix 指向最终目录。不要把链接指向临时解压目录，也不要删除已有链接、配置或上游 checkout。

从解压目录运行下列对应的一条命令。先将 P 设为选定的安装目录，将 URL 设为获准的实际节点地址。示例中的 --codex 按目标换成 --opencode、--dsh-home 加实际目录，或 --skills-dir 加自定义目录。只接入用户选择的客户端。需要终端命令时加 --cli。

```sh
# 接入已有节点。--connect 会将该节点设为默认，保留其余节点。
python3 install.py --prefix "$P" --connect "lab=$URL" --codex

# 本机节点和客户端。需要用户同意安装和启动 systemd 服务。
python3 install.py --prefix "$P" --server --service --codex

# 共享节点。BIND、PORT 和 CIDR 使用已确认的值。
python3 install.py --prefix "$P" --server --service --bind "$BIND" --port "$PORT" --allow "$CIDR"
```

接入时用实际节点名替换 lab，如需改变已有默认节点或覆盖同名地址，先确认用户意图。已有正确的节点配置且只需新增客户端时省略 --connect。仅客户端无需 Git、Docker 或服务器登录权限。

节点需 Linux x86-64、Git、Docker Engine、BuildKit 和本机 Docker 权限。用普通用户安装，--server 会联网克隆并构建。--service 另需 sudo 和 systemd，重装会重启该服务。若只需前台运行，按 README.md 省略 --service 并将监听参数交给 serve。更新上游与更新分发包是两项独立操作。

## 确认用户能实际使用

1. 检查安装退出状态和选定客户端的 reahive 链接，确认它指向 P，且能读到 SKILL.md 和 scripts/reahive。遇到失败先说明已完成的步骤，不擅自换节点或覆盖配置。
2. 设 R 为已安装的 `$P/scripts/reahive`。执行 `"$R" nodes`，核对默认节点。将 lab 换成实际名称（本机默认 local），执行 `"$R" --node lab health` 和 `"$R" --node lab decompile /opt/reahive/sample ticket_price --json`。只安装服务端且未配置客户端时，按 nodes.example.json 的格式创建只含本次监听地址的临时文件，将 REAHIVE_CONFIG 设为该文件路径，不改个人默认节点。
3. 检查 normalized_result 是否等价于数量乘 7 再加 13。无需上传用户文件。轻量节点仅验收 inspect-artifact 对内置样例的 ELF 识别，并说明未验证反编译。
4. 告诉用户安装目录、节点地址、接入的客户端和实测结果。区分脚本调用成功与 Agent 已发现技能。需要时提示重新加载客户端，给出一句带实际节点名的试用请求。

例如「请用 reahive 在 lab 分析内置样例的 ticket_price 函数，解释买三张票要付多少，并给出依据。」
