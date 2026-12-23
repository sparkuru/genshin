# 个人 Networking 探索

家里和公司工位的网段一样, 怎么互通?

- [`wireguard/`](wireguard/)
    - [x] VPS hub + 双向 Prefix NAT
    - [x] 客户端策略路由
    - [x] road-warrior
    - [ ] Split DNS, 还没部署
- [ ] [`openvpn/`](openvpn/) 先留个目录, 私有记录放它自己的 `handoff/`

下面的地址都是公开演示用的, 实际部署的 endpoint, 地址, 用户名, 路径和密钥别从这里推

## 网络代号

- lan1: 家里, `192.0.2.0/24`
- lan2: 公司工位的独立子网, 也是 `192.0.2.0/24`, 掌管我实际各种网络设备
- lan3: 公司内网, `172.x.x.x/22`, 通过网关连 www
- www: 公网
- vpn1: 已有的企业 overlay 网络
- frp1: 平常用的中转服务, 通过它联通各地网络设备, 个人 VPS 是买的云厂商服务, 有公网 IP
- vpn2: 数据面已经用 WireGuard 实现

个人工作 Linux 设备 (主力机), 在家叫 a1, 在公司叫 a2, 出差叫 a3

家里

- b: 个人 Windows 生活游戏设备
- c: OpenWrt, `192.0.2.1`, 掌管 lan1, 对外连 www
- d: Wi-Fi 路由器, `.6`, 平常 a1 都是通过 d 访问 lan1
- e: 家里其他 Wi-Fi 设备, 通过 d 连 lan1
- f: aio/nas, `.3`, 是个 PVE, 直连 c
- cx: 里面的各种 VM, 也是直连 c

工位上的网关 g 也是 OpenWrt, `192.0.2.1`, 掌管 lan2, 统一通过 lan3 分配的单个 IP 连到 lan3

## 地址怎么映射

[`docs/network/`](docs/network/) 里的 [拓扑和隔离要求](docs/network/topology.md), [地址规划](docs/network/address-plan.md), [包怎么走](docs/network/packet-flow.md)

- WG transit: `10.90.0.0/24`, VPS `10.90.0.1`, c `10.90.0.2`, g `10.90.0.3`
- 家里: `10.91.0.0/24`, `192.0.2.X <=> 10.91.0.X`
- 公司: `10.92.0.0/24`, `192.0.2.X <=> 10.92.0.X`
- road-warrior: `10.93.0.0/24`, 示例外出设备用 `10.93.0.10/32`, 再加设备从 `.11` 开始逐台分

VPS 上 WireGuard 用 UDP, 不用 TCP, 示例端口 `51820`, 实际看 `wg show wg0 listen-port`

## 本地复现

[`wireguard/compose.yaml`](wireguard/compose.yaml) 里有 VPS hub, 家里的 c, 工位上的 g, 外出 client 和两台验收用的 LAN 主机

逻辑上两个 LAN 都是 `192.0.2.0/24`
Docker 不能建网段重叠的 bridge network, 实验里拿 `192.168.101.0/24` 和 `192.168.102.0/24` 代替

在本目录跑, hub, 双向 Prefix NAT, 客户端策略路由和 road-warrior 都可以在本地验证

```sh
docker compose -f wireguard/compose.yaml config --quiet
docker compose -f wireguard/compose.yaml up -d --build
docker compose -f wireguard/compose.yaml exec away-test ping -c 3 10.91.0.100
docker compose -f wireguard/compose.yaml exec away-test ping -c 3 10.92.0.100
docker compose -f wireguard/compose.yaml down -v
```

## 部署

先看 [`docs/operations/`](docs/operations/) 里的运维范围和 [回滚](docs/operations/rollback.md)

公开的 [`configs/`](configs/) 目前都给 WireGuard 用, VPS 看 `vps/`, WRT-like 配置看 [家里的 c](configs/home-openwrt/) 和 [工位上的 g](configs/corp-openwrt/)

- c/g 原生跑 `/etc/init.d/overlap-vpn`
- [VPS 文档, 示例, 脚本和 Docker 实现](wireguard/vps/), 用 host network, WireGuard 还在宿主机的网络命名空间里
    - 挂载 `/etc/wireguard` 和 `/etc/overlap-vpn`, 原生的 `wg-quick@wg0` 可以禁用留着回滚
    - 容器重启后等各站点的 keepalive, 握手还没完成时第一个探测包可能会丢
- [a1 本机策略路由脚本](wireguard/clients/a1/)
    - 本地能直达就别绕 VPS, 客户端接口按需开关
    - 已经有 TUN 或策略路由的话, 只给 VPN 前缀加更高优先级的精确规则, 别把整个 `10/8` 都绕过去

公开副本默认用演示前缀和 `vpn.example.invalid`, 实际部署通过环境变量或生产 VPS 上受控的配置源改成真实值

### 加外出设备

c/g 接一次就够了, 之后用 `overlap-vpn-road-peer` 扩展设备, 不用再改 c/g

在 VPS 项目目录跑

```sh
./manage.sh road-issue client-name > client-name.conf
```

导入外出设备, 配置放在客户端只有 root 能访问的 WireGuard 目录里

### 备份 VPS

通过受控的 SSH 管理入口把 [`backup-wireguard-state.sh`](wireguard/vps/scripts/backup-wireguard-state.sh) 送给 `sudo -n sh -s` 执行
真实主机, 用户名和项目路径不写在公开文档里

备份只有 root 能访问的 `wg0.conf`, road-warrior 登记表, 运行状态和 Docker 部署源文件
归档默认放在 VPS 的 `/var/backups/overlap-vpn`, 不拷回本地

## 接手已部署的环境

让后续 agent 在本机看 [`wireguard/handoff/handoff-overlap-lan-vpn.md`](wireguard/handoff/handoff-overlap-lan-vpn.md)
远端主机, 路径, 地址规划, 公钥和验证记录都在里面, 不记私钥, 密码或 token

[`wireguard/handoff/`](wireguard/handoff/) 下的目录和文件都只给 owner 访问, `.gitignore` 默认排除, 本地复现用不着

[`docs/history/`](docs/history/) 里的 [agent prompts](docs/history/agent-prompts.md) 只是当时的设计输入, 别拿来判断现在跑的是什么, 也别当配置用

---

可以公开的有 `wireguard/compose.yaml`, 文档, 路由器配置参考, `*.example` 模板和脚本

真实部署配置, 客户端导出配置, WireGuard 私钥, road-warrior 登记表, `.env`, 备份归档和 `wireguard/handoff/` 留在本机或 VPS, **别提交**

有 `.gitignore` 也要在提交前看一下 `git diff --cached`, 别用 `git add -f` 绕过
