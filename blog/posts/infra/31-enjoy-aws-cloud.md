---
title: "enjoy AWS Cloud"
description: "enjoy aws cloud services."
date: "2026-09-13T17:15:43+08:00"
tags: []
draft: false
layout: "post"
slug: "enjoy-aws-cloud"
---

# Enjoy AWS Cloud

各服务说明如下:

按东京 `ap-northeast-1` 的按需首档价估算, 2026-12, 每月按 730 小时算, 不扣免费额度和 credits, 不含税

| AWS 服务 | 用途 / 类似产品 | 收费标准 (USD) | 个人使用示例 (USD/月) | 费用分类 / 使用建议 |
|---|---|---|---|---|
| [EC2](https://aws.amazon.com/ec2/pricing/on-demand/) | 云服务器<br>VPS | Linux t3.micro 0.0136/小时 | 730 小时 9.93, 磁盘和公网 IP 另算 | 🟡 持续收费<br>优先复用已有机器, 留意磁盘和公网 IPv4 |
| [Lambda](https://aws.amazon.com/lambda/pricing/) | 云函数<br>Workers | x86 0.20/百万次 + 0.0000166667/GB·秒 | 256 MB, 100 ms, 10 万次约 0.062 | 🟢 非常便宜<br>适合个人 gateway 的短请求, 等上游响应也算执行时间 |
| [Amplify](https://aws.amazon.com/amplify/pricing/) | 网站部署<br>Vercel | 标准构建 0.01/分钟, 存储 0.023/GB·月, 出网 0.15/GB | 构建 10 分钟, 存 1 GB, 出网 5 GB 约 0.87 | 🟡 取决于用量<br>看构建时长和出网流量 |
| [API Gateway](https://aws.amazon.com/api-gateway/pricing/) | HTTP API 入口<br>托管 API 网关 | HTTP API 1.29/百万次, REST API 4.25/百万次 | 10 万次分别为 0.129 和 0.425 | 🟢 低成本<br>个人 API 优先看 HTTP API 能否满足需求 |
| [DynamoDB](https://aws.amazon.com/dynamodb/pricing/on-demand/) | NoSQL 数据库<br>KV / 文档数据库 | Standard 读 0.1425/百万单位, 写 0.715/百万单位, 存储 0.285/GB·月 | 10 万读单位, 1 万写单位, 存 0.1 GB 约 0.05 | 🟢 非常便宜<br>存短链接, 配置和任务状态 |
| [RDS PostgreSQL](https://aws.amazon.com/rds/postgresql/pricing/) | 托管关系型数据库<br>托管 PostgreSQL | 单可用区 db.t4g.micro 0.025/小时, gp3 0.138/GB·月 | 730 小时加 20 GB 存储共 21.01 | 🔴 持续费用较高<br>需要关系型数据库时再考虑 |
| [Aurora PostgreSQL](https://aws.amazon.com/rds/aurora/pricing/) | 云原生关系型数据库<br>Neon（部分场景） | Serverless v2 Standard 0.15/ACU·小时 | 持续 0.5 ACU 为 54.75, 存储和 I/O 另算 | 🔴 持续费用可能较高<br>确认最低容量和自动暂停条件 |
| [S3](https://aws.amazon.com/s3/pricing/) | 对象存储<br>Cloudflare R2 | Standard 存储 0.025/GB·月, GET 0.0037/万次, PUT 0.0047/千次 | 存 100 GB 为 2.50, 请求另算 | 🟢 低成本<br>存归档和大文件, 留意出网流量 |
| [CloudFront](https://aws.amazon.com/cloudfront/pricing/) | CDN<br>Cloudflare CDN | 日本节点按量出网 0.114/GB, HTTPS 0.012/万次 | 出网 100 GB 加 100 万次 HTTPS 共 12.60 | 🟡 取决于用量<br>按访客所在地区估算出网费用 |
| [Route 53](https://aws.amazon.com/route53/pricing/) | DNS 管理<br>Cloudflare DNS | 托管区 0.50/个/月, 标准 DNS 查询 0.40/百万次 | 1 个托管区加 10 万次标准查询共 0.54 | 🟢 低成本<br>已有 DNS 服务可以继续用 |
| [公网 IPv4](https://aws.amazon.com/vpc/pricing/) | 公网地址<br>独立 IPv4 | 0.005/个/小时 | 1 个用 730 小时为 3.65 | 🟡 持续收费<br>释放不用的弹性 IP |
| [EventBridge Scheduler](https://aws.amazon.com/eventbridge/pricing/) | 定时任务<br>crontab | 1/百万次调度 | 每分钟一次约 0.044 | 🟢 非常便宜<br>定时触发任务 |
| [SQS](https://aws.amazon.com/sqs/pricing/) | 消息队列<br>RabbitMQ（部分场景） | Standard 0.40/百万次请求, 收发和删除分别计数 | 10 万次请求 0.04 | 🟢 非常便宜<br>慢任务交给 worker 异步处理 |
| [SES](https://aws.amazon.com/ses/pricing/) | 邮件发送<br>Resend | 发信 0.10/千封, 附件流量另算 | 发 100 封 0.01 | 🟢 非常便宜<br>发通知邮件 |
| [Cognito](https://aws.amazon.com/cognito/pricing/) | 用户认证<br>Auth0 | Essentials 基础档 0.015/月活用户 | 100 个活跃用户 1.50 | 🟡 取决于用量<br>看月活用户数和套餐 |
| [Bedrock](https://aws.amazon.com/bedrock/pricing/) | AI 模型平台<br>OpenRouter | Nova Micro 标准推理每百万 token 输入 0.042, 输出 0.168 | 每次输入 2000, 输出 1000 token, 1 万次 2.52 | 🟡 取决于用量<br>按模型分别算输入和输出 token |
| [CloudWatch Logs](https://aws.amazon.com/cloudwatch/pricing/) | 日志和监控<br>Grafana + Loki（部分场景） | 标准日志写入 0.76/GB, 存储 0.033/GB·月 | 写入 0.1 GB 为 0.076 | 🟡 取决于用量<br>控制日志写入量, 设置保留期 |
| [Secrets Manager](https://aws.amazon.com/secrets-manager/pricing/) | 密钥管理<br>Vault | 0.40/个/月 + 0.05/万次 API 请求 | 存 10 个密钥 4.00, 调用另算 | 🟡 持续收费<br>留意密钥数量 |
| [IAM](https://aws.amazon.com/iam/) | 身份和权限管理<br>云资源权限系统 | 基础 IAM 不额外收费 | 0 | 🟢 基础功能免费<br>先学角色和最小权限 |
| [Budgets](https://aws.amazon.com/aws-cost-management/aws-budgets/pricing/) | 消费监控<br>预算预警 | 普通预算监控和通知不额外收费 | 0 | 🟢 基础功能免费<br>建议开预算提醒, 超预算不会自动停服 |
| [NAT Gateway](https://aws.amazon.com/vpc/pricing/) | 私有子网出网<br>NAT 网关 | 网关小时费 + 数据处理费 | 730 × 小时单价 + 处理 GB 数 × 每 GB 单价 | 🔴 固定费用较高<br>按小时和处理流量收费, 先确认是否需要 |

免费额度是 200$，体验真的很牛

参考 [脚本](https://www.nodeseek.com/post-809052-1): `bash <(curl -fsSL https://tcpquality.ibsgss.uk/run)`

lightsail jp 结果如下

```bash
------------------------------------------------------------
报告时间：2026-09-13 13:13:40 CST（北京时间）

IPv4回程 统计摘要  零丢包: 92    1-20%:  0    >20%:  1

三网概览                  电信        /               联通        /               移动
河北                163   71ms     0% /        4837  107ms     0% /         CMI   71ms     0%
山西                163   67ms     0% /        4837  106ms     0% /         CMI   71ms     0%
辽宁                163   73ms     0% /        4837  111ms     0% /         CMI   97ms     0%
吉林                163   81ms     0% /        4837   -1ms   100% /         CMI   73ms     0%
黑龙江              163  177ms     0% /        4837  122ms     0% /         CMI   73ms     0%
江苏                163   75ms     0% /        4837   96ms     0% /         CMI   46ms     0%
浙江                163   69ms     0% /        4837   96ms     0% /         CMI   60ms     0%
安徽                163   62ms     0% /        4837   90ms     0% /         CMI   54ms     0%
福建                163   64ms     0% /        4837   97ms     0% /         CMI   80ms     0%
江西                163   77ms     0% /        4837   81ms     0% /         CMI   67ms     0%
山东                163   87ms     0% /        4837  100ms     0% /         CMI   65ms     0%
河南                163   79ms     0% /        4837   95ms     0% /         CMI   63ms     0%
湖北                163   64ms     0% /        4837   90ms     0% /         CMI   70ms     0%
湖南                163   68ms     0% /        4837   92ms     0% /         CMI   86ms     0%
广东                163  170ms     0% /        4837   88ms     0% /         CMI  100ms     0%
海南                163   61ms     0% /        4837  102ms     0% /         CMI   72ms     0%
四川                163   78ms     0% /        4837  106ms     0% /         CMI   93ms     0%
贵州                163   70ms     0% /        4837  103ms     0% /         CMI   85ms     0%
云南                163   88ms     0% /        4837  100ms     0% /         CMI   95ms     0%
陕西                163   68ms     0% /        4837  104ms     0% /         CMI   96ms     0%
甘肃                163   75ms     0% /        4837  104ms     0% /         CMI   99ms     0%
青海                163  142ms     0% /        4837  117ms     0% /         CMI   74ms     0%
内蒙古              163   68ms     0% /        4837  102ms     0% /         CMI   87ms     0%
广西                163  185ms     0% /        4837   94ms     0% /         CMI   70ms     0%
西藏                163   83ms     0% /        4837  127ms     0% /         CMI   82ms     0%
宁夏                163   85ms     0% /        4837  104ms     0% /         CMI   93ms     0%
新疆                163   66ms     0% /        4837  108ms     0% /         CMI  114ms     0%
北京                163   56ms     0% /        4837  100ms     0% /         CMI   56ms     0%
天津                163   61ms     0% /        4837   99ms     0% /         CMI   60ms     0%
上海                163   50ms     0% /        4837  258ms     0% /         CMI   40ms     0%
重庆                163   78ms     0% /        4837  101ms     0% /         CMI   89ms     0%
颜色: 正常  延迟151-240ms或1-20%重传  延迟>240ms或>20%重传，或失败
```

## lightsail

默认用户是 admin，改成了 wkyuu，要记得在 `/etc/ssh/sshd_config` 里信任 lightsail 的 ca，并且将自己的 pub 放到 `/home/admin/.ssh/authorized_keys` 里

```ini
# Port 22
# AddressFamily any
# ListenAddress 0.0.0.0
# ListenAddress ::

Include /etc/ssh/sshd_config.d/*.conf

AddressFamily inet
X11Forwarding yes
UsePAM yes
UseDNS no

SyslogFacility AUTHPRIV
PermitRootLogin yes
PubkeyAuthentication yes
KbdInteractiveAuthentication no
ChallengeResponseAuthentication no
PasswordAuthentication no

PrintMotd no
AcceptEnv LANG LC_*
Subsystem sftp /usr/lib/openssh/sftp-server
TrustedUserCAKeys /etc/ssh/lightsail_instance_ca.pub
```

### 运营商不当人

```markdown
对照测试完成，结果支持“lan1 出口到 VPS 的 TCP/22 路径被间歇性处理”。

路径                                测试结果
lan1 a1 → VPS                      第一轮前 3 次成功，随后连续失败；第二轮 8 次全部在 banner 阶段超时
lan1 c → VPS:22                    反复只有 SYN 重传，没有 SYN/ACK
lan1 c → VPS:443/3440/3445/3447	   均能收到 SYN/ACK
跳板链 → VPS                         全部成功
VPS SSH 日志                        跳板连接来自 45.62.172.112，均能正常认证

现在结论可以更新为：

- VPS 的 sshd、资源和服务本身没有表现出导致此次故障的异常；
- lan1 到 VPS 并非整个 IP 不通，因为其他端口正常；
- 故障高度集中在 112.172.116.42 → VPS:22；
- 故障时有些 SYN 根本到不了 VPS，另一些连接则到达后在认证前超时；
- 最可能是 lan1 运营商或其上游对 TCP/22 的临时过滤、限流或路由异常；
- 仍不能完全排除 AWS/Lightsail 外层对该来源 IP 的端口策略，但 VPS 内部防火墙和 sshd 已基本排除。

所以目前可以较有把握地说：这是“lan1 出口/上游与该 VPS TCP/22 的路径问题”，不是 VPS 被 DDoS 打垮。
```

## tab

参考 `https://raw.githubusercontent.com/sparkuru/genshin/refs/heads/main/katheryne/005-gpt-aws-lightsail-billing-credits.md`
