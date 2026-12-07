# RTL8198D 命令参考（BPI-RT2 BSP / diagshell）

> 本文是交换机控制面的**命令字典**：38 个模块、2890 条原始命令逐条列出，核心模块附示例。
> 前半部分讲清楚"这些命令是怎么落到硬件上的"，后半部分按模块查。

## 1. 先搞清楚你面对的是哪套栈

RTL8198D 有两套完全不同的开源实现，命令互不通用：

| | OpenWrt / ImmortalWrt 上游 | BPI-RT2 的 Realtek BSP（本文） |
|---|---|---|
| 设备树节点 | `ethernet-switch@1b000000`，`compatible = "realtek,rtl9607c-switch"` | `switch@0`，`compatible = "rtk,switch"` |
| 驱动模型 | DSA（`drivers/net/dsa/rtl960x/`） | 私有 platform 驱动 + Realtek Switch SDK |
| 配置入口 | `ip`、`bridge`、`ethtool` | `/bin/diagshell` 交互命令 |
| 内核通道 | netlink / switchdev | `/dev/rtcore` 字符设备 ioctl |
| 私有调试节点 | 无（`grep debugfs_create` 命中 0） | `/proc/rg`、`/proc/igmp`、`/proc/phy_recovery` 等 |

所以在 BSP 固件上敲 `bridge vlan add` 或 `swconfig` 不会碰到这台交换机；能碰到它的只有 `diagshell`。反过来，在 OpenWrt 官方固件上也没有 `diagshell`。**先确认固件，再谈命令。**

## 2. diagshell 是什么

`diagshell` 是 Realtek 的交换机/PON 运行态调试工具，包定义写得很直白：

```
PKG_NAME:=diagshell
PKG_VERSION:=4.1
TITLE:=Realtek switch/pon debug Tool
description:=Switch/Pon runtime debug/configuration tool
```

它由三部分组成：

1. **命令树**：`sdk/src/app/diag_rtk/config/*.cli`，一个模块一个文件，本文的 2890 条就是从这些文件里原样取出的。编译时 `mk_parser.py` 把 `.cli` 生成 C 解析树（`cparser_tree.c`），所以命令的拼写、可选参数、枚举值都以 `.cli` 为唯一事实。
2. **用户态库**：`librtk.so` / `libut.so`，安装到 `/lib`，把 CLI 参数翻译成 SDK API 调用。
3. **内核通道**：SDK 的 `rtcore` 字符设备，主设备号 **200**，设备名 `rtcore`，通过 `ioctl` 把读写请求送进 DAL/HAL，最终落到交换核心寄存器。

调用链可以记成一句话：

```
diagshell 命令 → librtk.so → /dev/rtcore ioctl → dal_rtl9607c_*.c → 交换核心寄存器
```

板级初始化在 `drivers/soc/realtek/board_rtl8198d.c`，交换机平台层是 `sdk/src/dal/rtl9607c/`（`dal_rtl9607c_switch.c`、`_l2.c`、`_acl.c`、`_classify.c`、`_qos.c`、`_flowctrl.c`、`_led.c`、`_intr.c`、`_i2c.c`、`_gpio.c`、`_epon.c`、`_gpon.c`）。

## 3. 进入与退出

固件的 init 脚本 `/etc/init.d/diagshell` 在启动时做四件事：准备 `scfg` 配置文本、加载模块、执行 `/etc/insdrv.sh` 建驱动节点、最后用 `nice -n -18` 跑 `/etc/runsdk.sh`。也就是说 **diagshell 依赖的 SDK 服务是开机自起的**，不需要你手动 insmod。

进入交互：

```sh
diagshell
```

退出：

```
exit
```

`exit` 是 `diag_shell.cli` 里唯一的顶层命令，其余全部挂在各模块下。命令不区分大小写以外的写法差异，但**枚举值必须与 `.cli` 完全一致**（例如 `wfq` 不能写成 `WFQ`）。

## 4. 语法约定

| 写法 | 含义 | 例子 |
|---|---|---|
| `{ ... }` | 可选参数，可省略 | `register get <addr> { <words> }` |
| `( a \| b \| c )` | 必选其一 | `state ( disable \| enable )` |
| `<UINT:name>` | 占位符，`name` 是参数名 | `<UINT:vid>` |
| 方括号外的普通单词 | 字面量，必须原样输入 | `mac-ucast`、`spn` |
| 一行多条 | `.cli` 中同一命令的不同参数组合，等价于多条语法 | 见 `l2-table add mac-ucast` 的十余种写法 |

**注意**：同一模块里大量"看起来重复"的行，其实是同一命令的不同参数组合（例如 `l2-table add mac-ucast` 既有 `vid` 形式也有 `filter-id` 形式）。`diagshell` 的解析器按最长匹配选分支，你只要按语义给全参数即可。

## 5. 参数类型

| 类型 | 含义 | 取值范围 / 写法 |
|---|---|---|
| `UINT` | 无符号整数 | 十进制或 `0x` 十六进制；宽度由具体字段决定（VID 12 位、端口 4 位、队列 3 位等） |
| `UINT64` | 64 位无符号 | 用于日志模块位掩码等 |
| `HEX` | 十六进制数据 | 通常带 `0x` 前缀 |
| `MACADDR` | MAC 地址 | `00:11:22:33:44:55` |
| `IPV4ADDR` | IPv4 地址 | 点分十进制 |
| `IPV6ADDR` | IPv6 地址 | 标准冒号分隔写法 |
| `PORT_LIST` | 端口列表 | 单端口写 `1`；多端口用逗号/连字符列表；`all` 表示全部；`none` 表示空集 |
| `MASK_LIST` | 位掩码列表 | 用于一次命中多个队列/优先级/VID |
| `STRING` | 字符串 | 文件名、测试组名等 |

端口列表的具体分隔符由 cparser 的 list 解析器决定，不同版本可能接受 `1,3-5` 或 `1 3 5`。**第一次上机时先用 `port get status port all` 确认端口号，再用单端口命令验证写法**，不要直接照抄多端口表达式。

## 6. RTL8198D 的端口编号

BSP 的 `arch/mips/boot/dts/realtek/rtl8198d_soc.dtsi` 只声明了 `switch@0` 与 `ethernet@0` 两个节点，具体端口在板级 dts（`vendor/Realtek_ap/conf2203/BPI-RT2/dts/rtl8198d_engboard.dts`）里分配。按 RTL9607C 的通用布局：

| 端口号 | 用途 | 说明 |
|---|---|---|
| 0–4 | 内置 1G PHY | 直连 RJ45，通常对应 lan1–lan4 |
| 5 | 第 1 路 HSGMII | 可接 2.5G PHY 或外部交换机 |
| 6 | 第 2 路 HSGMII | 与 PCIe1 复用 |
| 7 | 第 3 路 HSGMII | 与 PCIe1 或 GMAC2 复用 |
| 8 | 保留 | — |
| 9 / 10 | CPU 端口 | 接 GMAC0 / GMAC1，报文从这里进出 CPU |

**以实机为准**：不同板子的 dts 会改 `reg` 与 `phy-handle`，命令里的端口号必须和 `port get status port all` 的输出对齐，否则会把配置下到错误的 MAC 上。

## 7. 一次完整的操作流程

以"把 port 1 强制成千兆全双工并打开流控"为例：

```sh
diagshell
port get status port 1                                  # 1. 先看当前状态
port set mac-force port 1 ability 1000f flow-control enable   # 2. 强制能力
port get mac-force port 1                                # 3. 回读确认
```

再看一眼链路是否真的起来了：

```sh
port get status port 1
```

如果要做的是 L2 侧（例如把某个 MAC 钉在端口 2）：

```sh
l2-table add mac-ucast vid 100 mac-address 00:11:22:33:44:55 spn 2 static state enable
l2-table get mac-ucast vid 100 mac-address 00:11:22:33:44:55
```

**改动是运行态的。** 是否掉电保留取决于 `scfg`（`/etc/scfg.txt`、`/var/config/scfg.txt`）和上层脚本有没有把这条配置写回去；`diagshell` 本身不承诺持久化。生产环境改完要确认 `scfg` 是否同步，否则重启即回到旧配置。

## 8. 模块索引

| 模块 | 命令数 | 用途 |
|---|---|---|
| `port` | 73 | 物理端口层：MAC/PHY 能力、自协商、强制速率、SerDes、EEE、隔离与环回 |
| `switch` | 47 | 交换机全局：MAC 地址、最大帧长、IPG 补偿、背压、全局复位、系统初始化（scfg 生效入口） |
| `vlan` | 81 | VLAN 表：添加/删除 VLAN、成员端口、 tagging 模式、VID 转换 |
| `svlan` | 94 | SVLAN（外层 VLAN）表与 VLAN 转换规则，用于 PON/OLT 场景的 QinQ |
| `l2` | 217 | L2 转发表：单播/组播/IP 组播表项、学习与老化、洪泛与未命中动作、hash 调试 |
| `acl` | 151 | ACL：规则字段、动作（放行/丢弃/上送/镜像/重定向/计量）、模板与范围表 |
| `classf` | 108 | 分类器：按 VLAN/优先级/以太类型/协议位做流分类，并给出上行/下行动作（改 VID、改优先级、丢弃、上送） |
| `qos` | 49 | QoS：优先级选择器、优先级到队列映射、调度算法（strict/wfq/wrr）、权重、DSCP/802.1p 重标记 |
| `meter` | 16 | 计量器：令牌桶参数（CIR/CBS/EBS）与着色动作，供 ACL/QoS 引用 |
| `bandwidth` | 26 | 带宽：端口/队列级限速、入向流控、IFG 计入方式、主机级带宽表 |
| `flowctrl` | 94 | 流控：端口 pause 帧、水线、丢包策略与拥塞管理 |
| `storm_control` | 11 | 风暴抑制：广播/组播/未知单播的速率上限与动作 |
| `mirror` | 5 | 端口镜像：把指定端口的进出流量复制到监控口 |
| `stp` | 3 | 生成树：端口 STP 状态设置（转发/阻塞） |
| `trunk` | 15 | 链路聚合：成员端口与负载均衡方式 |
| `igmp` | 18 | IGMP/MLD 侦听：组播组成员、快速离开、查询参数 |
| `dot1x` | 16 | 802.1X：端口认证状态与 Guest VLAN |
| `sec` | 13 | 安全：MAC 限制、端口安全、非法帧处理 |
| `rldp` | 28 | RLDP：环路检测协议，检测端口侧自环并处置 |
| `auto_fallback` | 19 | 链路自愈：误码/丢包超阈值时降速或复位端口 |
| `counter` | 33 | MIB 计数器：按端口读取 RMON/IF-MIB 计数，支持清零与计数模式 |
| `cpu` | 13 | CPU 端口：哪些端口被视为 CPU aware、CPU tag 格式、上送是否插标签 |
| `trap` | 19 | 上送 CPU：各类协议报文的上送开关与优先级 |
| `led` | 20 | LED：端口灯的定义与闪烁模式 |
| `intr` | 12 | 中断：查看/使能交换机中断源 |
| `i2c` | 24 | I2C：读写外部器件（EEPROM、光模块） |
| `time` | 27 | 时间：芯片时钟/时戳相关读写 |
| `debug` | 275 | 调试面：日志、寄存器/内存/PHY 直接读写、HSB/HSD/FB 头、收发包、GPIO、Europa 光模块 |
| `reg` | 4 | 寄存器读写：按地址直接读写交换核心寄存器（32 位字） |
| `rg` | 554 | RG 转发引擎：L3 路由表、NAT、PPPoE、隧道等内核侧表项的查询与配置 |
| `rg_acl` | 208 | RG（路由引擎）侧 ACL，用于 L3 报文的过滤与策略，字段与动作比 L2 ACL 更贴近五元组 |
| `l34` | 215 | L3/L4 转发：五元组流表、路由动作、TTL/校验和处理 |
| `l34lite` | 44 | L3/L4 Lite：精简流表模式，适合低表项需求 |
| `oam` | 12 | OAM：以太网 OAM 链路检测与环回 |
| `rma` | 5 | RMA：保留 MAC 地址表（免于老化/学习） |
| `iol` | 6 | IOL：内部环回测试 |
| `ppstod` | 17 | PPS-ToD：秒脉冲与时间同步帧 |
| `sdk` | 2 | SDK 自测：按测试组/用例号跑内置用例 |
| `diag_shell` | 1 | diagshell 自身：exit 退出 |
| `epon` | 99 | EPON MAC：注册、测距、DBA、告警 |
| `gpon` | 90 | GPON MAC：ONU 激活、PLOAM、告警 |
| `ponmac` | 52 | PON MAC 公共层：模式、复位、计数 |
| `pbo` | 74 | PBO：PON 突发输出/光功率参数 |

## port（73 条）

物理端口层：MAC/PHY 能力、自协商、强制速率、SerDes、EEE、隔离与环回。改速率优先用 auto-nego/mac-force，改 PHY 寄存器用 phy-reg。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>port init</code> | 初始化配置 |
| 2 | <code>port dump isolation</code> | 导出端口隔离 |
| 3 | <code>port get auto-nego port ( &lt;PORT_LIST:ports&gt; &#124; all ) ability</code> | 查询自协商（ports） |
| 4 | <code>port get auto-nego port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询自协商（ports） |
| 5 | <code>port get status port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 6 | <code>port get enhanced-fid port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询增强 FID（ports） |
| 7 | <code>port set enhanced-fid port ( &lt;PORT_LIST:ports&gt; &#124; all ) enhanced-fid &lt;UINT:efid&gt;</code> | 设置增强 FID（ports、efid） |
| 8 | <code>port get force-dmp port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询强制 DMP（ports） |
| 9 | <code>port get force-dmp</code> | 查询强制 DMP |
| 10 | <code>port set force-dmp port ( &lt;PORT_LIST:ports&gt; &#124; all ) port-mask ( &lt;PORT_LIST:port_mask&gt; &#124; all &#124; none )</code> | 设置强制 DMP（ports、port_mask） |
| 11 | <code>port set force-dmp port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置强制 DMP（开关）（ports） |
| 12 | <code>port set force-dmp state ( disable &#124; enable )</code> | 设置强制 DMP（开关） |
| 13 | <code>port get isolation ext &lt;PORT_LIST:ext&gt;</code> | 查询端口隔离（ext） |
| 14 | <code>port get isolation ext-l34 &lt;PORT_LIST:ext&gt;</code> | 查询端口隔离（ext） |
| 15 | <code>port get isolation port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口隔离（ports） |
| 16 | <code>port get isolation port-l34 ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口隔离（ports） |
| 17 | <code>port set isolation ext &lt;PORT_LIST:ext&gt; vlan-index &lt;UINT:vidx&gt;</code> | 设置端口隔离（ext、vidx） |
| 18 | <code>port set isolation ext-l34 &lt;PORT_LIST:ext&gt; vlan-index &lt;UINT:vidx&gt;</code> | 设置端口隔离（ext、vidx） |
| 19 | <code>port set isolation port ( &lt;PORT_LIST:ports&gt; &#124; all ) vlan-index &lt;UINT:vidx&gt;</code> | 设置端口隔离（ports、vidx） |
| 20 | <code>port set isolation port-l34 ( &lt;PORT_LIST:ports&gt; &#124; all ) vlan-index &lt;UINT:vidx&gt;</code> | 设置端口隔离（ports、vidx） |
| 21 | <code>port set isolation port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( mode0 &#124; mode1 ) egress-port ( &lt;PORT_LIST:egressports&gt; &#124; none )</code> | 设置端口隔离（ports、egressports） |
| 22 | <code>port set isolation port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( mode0 &#124; mode1 ) egress-ext ( &lt;PORT_LIST:egress_ext&gt; &#124; none )</code> | 设置端口隔离（ports、egress_ext） |
| 23 | <code>port get isolation port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( mode0 &#124; mode1 )</code> | 查询端口隔离（ports） |
| 24 | <code>port set isolation ext &lt;PORT_LIST:ext&gt; ( mode0 &#124; mode1 ) egress-port ( &lt;PORT_LIST:egressports&gt; &#124; none )</code> | 设置端口隔离（ext、egressports） |
| 25 | <code>port set isolation ext &lt;PORT_LIST:ext&gt; ( mode0 &#124; mode1 ) egress-ext ( &lt;PORT_LIST:egress_ext&gt; &#124; none )</code> | 设置端口隔离（ext、egress_ext） |
| 26 | <code>port get isolation ext &lt;PORT_LIST:ext&gt; ( mode0 &#124; mode1 )</code> | 查询端口隔离（ext） |
| 27 | <code>port set isolation ctag ( mode0 &#124; mode1 )</code> | 设置端口隔离 |
| 28 | <code>port get isolation ctag</code> | 查询端口隔离 |
| 29 | <code>port set isolation l34 ( mode0 &#124; mode1 )</code> | 设置端口隔离 |
| 30 | <code>port get isolation l34</code> | 查询端口隔离 |
| 31 | <code>port get master-slave port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询主从模式（ports） |
| 32 | <code>port set master-slave port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( auto &#124; master &#124; slave )</code> | 设置主从模式（ports） |
| 33 | <code>port get phy-reg port ( &lt;PORT_LIST:ports&gt; &#124; all ) page &lt;UINT:page&gt; register &lt;UINT:register&gt;</code> | 查询PHY 寄存器（ports、page、register） |
| 34 | <code>port set phy-reg port ( &lt;PORT_LIST:ports&gt; &#124; all ) page &lt;UINT:page&gt; register &lt;UINT:register&gt; data &lt;UINT:data&gt;</code> | 设置PHY 寄存器（ports、page、register） |
| 35 | <code>port set phy-reg port ( &lt;PORT_LIST:ports&gt; &#124; all ) page &lt;UINT:page&gt; register &lt;UINT:register&gt; bits &lt;UINT:msb&gt; &lt;UINT:lsb&gt; &lt;UINT:data&gt;</code> | 设置PHY 寄存器（ports、page、register） |
| 36 | <code>port set auto-nego port ( &lt;PORT_LIST:ports&gt; &#124; all ) ability { 10h } { 10f } { 100h } { 100f } { 1000f } { 2500f } { 10000f } { flow-control } { asy-flow-control }</code> | 设置流控（ports） |
| 37 | <code>port set auto-nego port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置自协商（开关）（ports） |
| 38 | <code>port get mac-force port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询MAC 强制模式（ports） |
| 39 | <code>port set mac-force port ( &lt;PORT_LIST:ports&gt; &#124; all ) ability ( 10h &#124; 10f &#124; 100h &#124; 100f &#124; 1000f &#124; 10000f &#124; &#124; 500f &#124; 2g5 &#124; 2g5l &#124; 5g &#124; 5gl &#124; 10g ) flow-control ( disable &#124; enable )</code> | 设置流控（开关）（ports） |
| 40 | <code>port set mac-force port ( &lt;PORT_LIST:ports&gt; &#124; all ) ability ( speed &#124; duplex &#124; tx-pause &#124; rx-pause &#124; nway &#124; link-state &#124; lpi-100M &#124; lpi-giga ) state ( disable &#124; enable )</code> | 设置MAC 强制模式（开关）（ports） |
| 41 | <code>port get rtct ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 42 | <code>port set rtct ( &lt;PORT_LIST:ports&gt; &#124; all ) start</code> | 设置端口（ports） |
| 43 | <code>port set mac-force port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( lpi-100M &#124; lpi-giga ) state ( disable &#124; enable )</code> | 设置MAC 强制模式（开关）（ports） |
| 44 | <code>port set mac-force port ( &lt;PORT_LIST:ports&gt; &#124; all ) link-state ( link-down &#124; link-up )</code> | 设置MAC 强制模式（ports） |
| 45 | <code>port set mac-force port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置MAC 强制模式（开关）（ports） |
| 46 | <code>port set isolation leaky ip-mcast port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | 设置IP 组播表项（开关）（ports） |
| 47 | <code>port get isolation leaky ip-mcast port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询IP 组播表项（ports） |
| 48 | <code>port set isolation leaky rma &lt;UINT:rma_tail&gt; state ( enable &#124; disable )</code> | 设置端口隔离（开关）（rma_tail） |
| 49 | <code>port get isolation leaky rma &lt;UINT:rma_tail&gt; state</code> | 查询端口隔离（rma_tail） |
| 50 | <code>port get isolation leaky ( igmp &#124; cdp &#124; csstp ) state</code> | 查询端口隔离 |
| 51 | <code>port set isolation leaky ( igmp &#124; cdp &#124; csstp ) state ( disable &#124; enable )</code> | 设置端口隔离（开关） |
| 52 | <code>port get special-congest ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询特殊拥塞（ports） |
| 53 | <code>port set special-congest ( &lt;PORT_LIST:ports&gt; &#124; all ) sustain-timer &lt;UINT:second&gt;</code> | 设置特殊拥塞（ports、second） |
| 54 | <code>port get special-congest ( &lt;PORT_LIST:ports&gt; &#124; all ) indicator</code> | 查询特殊拥塞（ports） |
| 55 | <code>port clear special-congest ( &lt;PORT_LIST:ports&gt; &#124; all ) indicator</code> | 清空特殊拥塞（ports） |
| 56 | <code>port set port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置端口（开关）（ports） |
| 57 | <code>port get port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询端口（ports） |
| 58 | <code>port set phy-testmode port ( &lt;PORT_LIST:ports&gt; &#124; all ) test-mode ( normal &#124; 1 &#124; 2 &#124; 3 &#124; 4 )</code> | 设置PHY 测试模式（ports） |
| 59 | <code>port get phy-testmode port ( &lt;PORT_LIST:ports&gt; &#124; all ) test-mode</code> | 查询PHY 测试模式（ports） |
| 60 | <code>port set giga-lite port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置Giga-Lite（开关）（ports） |
| 61 | <code>port get giga-lite port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询Giga-Lite（ports） |
| 62 | <code>port get phy-force port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询PHY 强制模式（ports） |
| 63 | <code>port set phy-force port ( &lt;PORT_LIST:ports&gt; &#124; all ) ability ( 10h &#124; 10f &#124; 100h &#124; 100f &#124; 1000f &#124; 10000f ) flow-control ( disable &#124; enable )</code> | 设置流控（开关）（ports） |
| 64 | <code>port set mac-loopback port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置MAC 回环（开关）（ports） |
| 65 | <code>port get mac-loopback port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询MAC 回环（ports） |
| 66 | <code>port set phy-force-power-down port ( &lt;PORT_LIST:ports&gt; &#124; all ) state  ( disable &#124; enable )</code> | 设置PHY 强制模式（开关）（ports） |
| 67 | <code>port get phy-force-power-down port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询PHY 强制模式（ports） |
| 68 | <code>port set eee port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置端口（开关）（ports） |
| 69 | <code>port get eee port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询端口（ports） |
| 70 | <code>port set serdes port ( &lt;PORT_LIST:ports&gt; &#124; all )  ( fiber-1g &#124; sgmii-mac &#124; hsgmii-mac &#124; 2500basex &#124; xfi &#124; usxgmii &#124; rxaui &#124; qxgmii ) n-way ( force &#124; auto )</code> | 设置端口（ports） |
| 71 | <code>port get serdes port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 72 | <code>port set green port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置端口（开关）（ports） |
| 73 | <code>port get green port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询端口（ports） |

示例：

```
port get status port all                 # 看所有端口链路/速率/双工
port set mac-force port 1 ability 1000f flow-control enable   # 强制千兆全双工+流控
port get phy-reg port 1 page 0 register 0  # 读 PHY 寄存器 0
```

## switch（47 条）

交换机全局：MAC 地址、最大帧长、IPG 补偿、背压、全局复位、系统初始化（scfg 生效入口）。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>switch init</code> | 初始化配置 |
| 2 | <code>switch get 48-pass-1 state</code> | 查询48 端口透传 |
| 3 | <code>switch set 48-pass-1 state ( disable &#124; enable )</code> | 设置48 端口透传（开关） |
| 4 | <code>switch set ipg-compensation state ( disable &#124; enable )</code> | 设置IPG 补偿（开关） |
| 5 | <code>switch set ipg-compensation ( 65ppm &#124; 90ppm )</code> | 设置IPG 补偿 |
| 6 | <code>switch get ipg-compensation state</code> | 查询IPG 补偿 |
| 7 | <code>switch get ipg-compensation</code> | 查询IPG 补偿 |
| 8 | <code>switch set bypass-tx-crc state ( disable &#124; enable )</code> | 设置TX CRC 旁路（开关） |
| 9 | <code>switch get bypass-tx-crc state</code> | 查询TX CRC 旁路 |
| 10 | <code>switch set tx-crc ( pkt-changed &#124; disable &#124; always )</code> | 设置TX CRC |
| 11 | <code>switch get tx-crc</code> | 查询TX CRC |
| 12 | <code>switch set rx-check-crc port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置RX CRC 校验（开关）（ports） |
| 13 | <code>switch get rx-check-crc port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询RX CRC 校验（ports） |
| 14 | <code>switch set mac-address &lt;MACADDR:mac&gt;</code> | 设置MAC 地址（mac） |
| 15 | <code>switch get mac-address</code> | 查询MAC 地址 |
| 16 | <code>switch set max-pkt-len ( fe &#124; ge ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( rx &#124; tx ) length &lt;UINT:len&gt;</code> | 设置最大帧长（ports、len） |
| 17 | <code>switch set max-pkt-len port ( &lt;PORT_LIST:ports&gt; &#124; all ) length &lt;UINT:len&gt;</code> | 设置最大帧长（ports、len） |
| 18 | <code>switch get max-pkt-len port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询最大帧长（ports） |
| 19 | <code>switch set max-pkt-len rx-inc-tag port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | 设置最大帧长（开关）（ports） |
| 20 | <code>switch get max-pkt-len rx-inc-tag port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询最大帧长（ports） |
| 21 | <code>switch set max-pkt-len ( fe &#124; ge ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) index &lt;UINT:index&gt;</code> | 设置最大帧长（ports、index） |
| 22 | <code>switch get max-pkt-len ( fe &#124; ge ) port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询最大帧长（ports） |
| 23 | <code>switch set max-pkt-len index &lt;UINT:index&gt; length &lt;UINT:len&gt;</code> | 设置最大帧长（index、len） |
| 24 | <code>switch get max-pkt-len index &lt;UINT:index&gt;</code> | 查询最大帧长（index） |
| 25 | <code>switch set limit-pause state ( disable &#124; enable )</code> | 设置配置（开关） |
| 26 | <code>switch get limit-pause state</code> | 查询配置 |
| 27 | <code>switch set small-ipg-tag port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | 设置小 IPG 标签（开关）（ports） |
| 28 | <code>switch get small-ipg-tag port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询小 IPG 标签（ports） |
| 29 | <code>switch get back-pressure</code> | 查询背压 |
| 30 | <code>switch set back-pressure ( jam &#124; defer )</code> | 设置背压 |
| 31 | <code>switch set small-pkt port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | 设置小包（开关）（ports） |
| 32 | <code>switch get small-pkt port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询小包（ports） |
| 33 | <code>switch reset ( global &#124; chip &#124; config &#124; queue &#124; pon-mac &#124; serdes &#124; switch-core &#124; gphy )</code> | 重置交换机全局 |
| 34 | <code>switch set output-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置出方向丢包（开关）（ports） |
| 35 | <code>switch get output-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询出方向丢包（ports） |
| 36 | <code>switch set output-drop ( broadcast &#124; unknown-unicast &#124; multicast ) state ( disable &#124; enable )</code> | 设置出方向丢包（开关） |
| 37 | <code>switch get output-drop ( broadcast &#124; unknown-unicast &#124; multicast ) state</code> | 查询出方向丢包 |
| 38 | <code>switch set change-duplex state ( disable &#124; enable )</code> | 设置双工切换（开关） |
| 39 | <code>switch get change-duplex state</code> | 查询双工切换 |
| 40 | <code>switch set change-duplex threshold &lt;UINT:threshold&gt;</code> | 设置双工切换（threshold） |
| 41 | <code>switch get change-duplex threshold</code> | 查询双工切换 |
| 42 | <code>switch set change-duplex frccol ( include &#124; exclude )</code> | 设置双工切换 |
| 43 | <code>switch get change-duplex frccol</code> | 查询双工切换 |
| 44 | <code>switch set system-init ( default &#124; igmp &#124; storm &#124; 8696 )</code> | 设置风暴抑制 |
| 45 | <code>switch set system-init ( lan &#124; wan ) mac &lt;MACADDR:mac&gt; ip &lt;IPV4ADDR:ip&gt;</code> | 设置系统初始化（mac、ip） |
| 46 | <code>switch set system-init rldp mac &lt;MACADDR:mac&gt;</code> | 设置系统初始化（mac） |
| 47 | <code>switch get thermal</code> | 查询温度 |

示例：

```
switch get mac-address                    # 读交换机 MAC
switch set max-pkt-len port all length 1536  # 全局最大帧长
switch reset switch-core                 # 复位交换核心（会断网）
```

## vlan（81 条）

VLAN 表：添加/删除 VLAN、成员端口、 tagging 模式、VID 转换。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>vlan init</code> | 初始化配置 |
| 2 | <code>vlan create vlan-table vid &lt;UINT:vid&gt;</code> | 执行 vlan create vlan-table vid <UINT:vid> |
| 3 | <code>vlan destroy vlan-table all { restore-default-vlan }</code> | 执行 vlan destroy vlan-table all { restore-default-vlan } |
| 4 | <code>vlan destroy vlan-table vid &lt;UINT:vid&gt;</code> | 执行 vlan destroy vlan-table vid <UINT:vid> |
| 5 | <code>vlan destroy vlan-table all untag</code> | 执行 vlan destroy vlan-table all untag |
| 6 | <code>vlan destroy entry all</code> | 执行 vlan destroy entry all |
| 7 | <code>vlan destroy entry &lt;UINT:index&gt;</code> | 执行 vlan destroy entry <UINT:index> |
| 8 | <code>vlan get state</code> | 查询配置 |
| 9 | <code>vlan set state ( enable &#124; disable )</code> | 设置配置（开关） |
| 10 | <code>vlan get vlan-treat vid ( 0 &#124; 4095 ) type</code> | 查询VLAN |
| 11 | <code>vlan set vlan-treat vid ( 0 &#124; 4095 ) type ( tagging &#124; un-tagging )</code> | 设置VLAN |
| 12 | <code>vlan get accept-frame-type port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 13 | <code>vlan set accept-frame-type port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( all &#124; tag-only &#124; untag-only &#124; priority-tag-and-tag )</code> | 设置端口（ports） |
| 14 | <code>vlan get ingress-filter port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询入方向（ports） |
| 15 | <code>vlan set ingress-filter port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | 设置入方向（开关）（ports） |
| 16 | <code>vlan get egress port ( &lt;PORT_LIST:egr_ports&gt; &#124; all ) keep-tag ingress-port ( &lt;PORT_LIST:igr_ports&gt; &#124; all ) state</code> | 查询入方向（egr_ports、igr_ports） |
| 17 | <code>vlan set egress port ( &lt;PORT_LIST:egr_ports&gt; &#124; all ) keep-tag ingress-port ( &lt;PORT_LIST:igr_ports&gt; &#124; all ) state ( enable &#124; disable )</code> | 设置入方向（开关）（egr_ports、igr_ports） |
| 18 | <code>vlan get transparent state</code> | 查询配置 |
| 19 | <code>vlan set transparent state ( enable &#124; disable )</code> | 设置配置（开关） |
| 20 | <code>vlan get entry &lt;UINT:index&gt;</code> | 查询表项（index） |
| 21 | <code>vlan get entry all</code> | 查询表项 |
| 22 | <code>vlan set entry &lt;UINT:index&gt; enhanced-vid &lt;UINT:evid&gt;</code> | 设置表项（index、evid） |
| 23 | <code>vlan set entry &lt;UINT:index&gt; fid-msti &lt;UINT:fid_msti&gt;</code> | 设置表项（index、fid_msti） |
| 24 | <code>vlan set entry &lt;UINT:index&gt; member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置表项（index、ports） |
| 25 | <code>vlan set entry &lt;UINT:index&gt; ext-member ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | 设置表项（index、ext） |
| 26 | <code>vlan set entry &lt;UINT:index&gt; vlan-based-policing state ( disable &#124; enable )</code> | 设置表项（开关）（index） |
| 27 | <code>vlan set entry &lt;UINT:index&gt; meter &lt;UINT:meter&gt;</code> | 设置表项（index、meter） |
| 28 | <code>vlan set entry &lt;UINT:index&gt; vlan-based-priority state ( disable &#124; enable )</code> | 设置表项（开关）（index） |
| 29 | <code>vlan set entry &lt;UINT:index&gt; vlan-based-priority priority &lt;UINT:priority&gt;</code> | 设置表项（index、priority） |
| 30 | <code>vlan get protocol-vlan group &lt;UINT:index&gt;</code> | 查询VLAN（index） |
| 31 | <code>vlan set protocol-vlan group &lt;UINT:index&gt; frame-type ( ethernet &#124; snap &#124; llc-other ) &lt;UINT:frame_type&gt;</code> | 设置VLAN（index、frame_type） |
| 32 | <code>vlan get protocol-vlan port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 33 | <code>vlan set protocol-vlan port ( &lt;PORT_LIST:ports&gt; &#124; all ) group &lt;UINT:index&gt; state ( enable &#124; disable )</code> | 设置端口（开关）（ports、index） |
| 34 | <code>vlan set protocol-vlan port ( &lt;PORT_LIST:ports&gt; &#124; all ) group &lt;UINT:index&gt; vid &lt;UINT:vid&gt; priority &lt;UINT:priority&gt;</code> | 设置端口（ports、index、vid） |
| 35 | <code>vlan set protocol-vlan ext &lt;PORT_LIST:ext&gt; group &lt;UINT:index&gt; vid &lt;UINT:vid&gt;</code> | 设置VLAN（ext、index、vid） |
| 36 | <code>vlan set protocol-vlan ext &lt;PORT_LIST:ext&gt; group &lt;UINT:index&gt; state ( enable &#124; disable )</code> | 设置VLAN（开关）（ext、index） |
| 37 | <code>vlan get protocol-vlan ext ( &lt;PORT_LIST:ext&gt; &#124; all )</code> | 查询VLAN（ext） |
| 38 | <code>vlan get pvid port ( &lt;PORT_LIST:ports&gt; &#124; all ) vlan-index</code> | 查询端口（ports） |
| 39 | <code>vlan set pvid port ( &lt;PORT_LIST:ports&gt; &#124; all ) vlan-index &lt;UINT:index&gt;</code> | 设置端口（ports、index） |
| 40 | <code>vlan get ext-pvid port &lt;PORT_LIST:ports&gt; vlan-index</code> | 查询端口（ports） |
| 41 | <code>vlan set ext-pvid port &lt;PORT_LIST:ports&gt; vlan-index &lt;UINT:index&gt;</code> | 设置端口（ports、index） |
| 42 | <code>vlan get ext-pvid port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 43 | <code>vlan set ext-pvid port ( &lt;PORT_LIST:ports&gt; &#124; all ) &lt;UINT:vid&gt;</code> | 设置端口（ports、vid） |
| 44 | <code>vlan get pvid port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 45 | <code>vlan set pvid port ( &lt;PORT_LIST:ports&gt; &#124; all ) &lt;UINT:vid&gt;</code> | 设置端口（ports、vid） |
| 46 | <code>vlan get tag-mode port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询模式（ports） |
| 47 | <code>vlan set tag-mode port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( original &#124; keep-format &#124; priority-tag )</code> | 设置格式（ports） |
| 48 | <code>vlan get vlan-table vid &lt;UINT:vid&gt;</code> | 查询表（vid） |
| 49 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; hash-mode ( ivl &#124; svl )</code> | 设置表（vid） |
| 50 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置表（vid、ports） |
| 51 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; tag-member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置表（vid、ports） |
| 52 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; untag-member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置表（vid、ports） |
| 53 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; svlan-hash  state ( disable &#124; enable )</code> | 设置表（开关）（vid） |
| 54 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; fid-msti &lt;UINT:fid_msti&gt;</code> | 设置表（vid、fid_msti） |
| 55 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; ext-member ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | 设置表（vid、ext） |
| 56 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; vlan-based-policing state ( disable &#124; enable )</code> | 设置表（开关）（vid） |
| 57 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; meter &lt;UINT:meter&gt;</code> | 设置表（vid、meter） |
| 58 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; vlan-based-priority state ( disable &#124; enable )</code> | 设置表（开关）（vid） |
| 59 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; vlan-based-priority priority &lt;UINT:priority&gt;</code> | 设置表（vid、priority） |
| 60 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; ext-member-index &lt;UINT:index&gt;</code> | 设置表（vid、index） |
| 61 | <code>vlan set ext-member entry &lt;UINT:index&gt; member ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | 设置表项（index、ext） |
| 62 | <code>vlan get ext-member entry &lt;UINT:index&gt;</code> | 查询表项（index） |
| 63 | <code>vlan get cfi-keep</code> | 查询配置 |
| 64 | <code>vlan set cfi-keep ( cfi-to-0 &#124; keep-cfi )</code> | 设置配置 |
| 65 | <code>vlan set keep-format ( cdp &#124; csstp ) state ( enable &#124; disable )</code> | 设置格式（开关） |
| 66 | <code>vlan get keep-format ( cdp &#124; csstp ) state</code> | 查询格式 |
| 67 | <code>vlan set keep-format rma &lt;UINT:rma_tail&gt; state ( disable &#124; enable )</code> | 设置格式（开关）（rma_tail） |
| 68 | <code>vlan get keep-format rma &lt;UINT:rma_tail&gt; state</code> | 查询格式（rma_tail） |
| 69 | <code>vlan set port-based-fid port ( &lt;PORT_LIST:ports&gt; &#124; all ) filter-id &lt;UINT:fid&gt;</code> | 设置端口（ports、fid） |
| 70 | <code>vlan set port-based-fid port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置端口（开关）（ports） |
| 71 | <code>vlan get port-based-fid port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 72 | <code>vlan get port-based-pri port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 73 | <code>vlan set port-based-pri port ( &lt;PORT_LIST:ports&gt; &#124; all ) priority &lt;UINT:priority&gt;</code> | 设置端口（ports、priority） |
| 74 | <code>vlan set leaky ip-mcast port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | 设置IP 组播表项（开关）（ports） |
| 75 | <code>vlan get leaky ip-mcast port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询IP 组播表项（ports） |
| 76 | <code>vlan set leaky ( cdp &#124; csstp &#124; igmp-mld ) state ( enable &#124; disable )</code> | 设置隔离泄漏（开关） |
| 77 | <code>vlan get leaky ( cdp &#124; csstp &#124; igmp-mld ) state</code> | 查询隔离泄漏 |
| 78 | <code>vlan set leaky rma &lt;UINT:rma_tail&gt; state ( disable &#124; enable )</code> | 设置隔离泄漏（开关）（rma_tail） |
| 79 | <code>vlan get leaky rma &lt;UINT:rma_tail&gt; state</code> | 查询隔离泄漏（rma_tail） |
| 80 | <code>vlan get tag-mode ( ip4mc &#124; ip6mc ) port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询模式（ports） |
| 81 | <code>vlan set tag-mode ( ip4mc &#124; ip6mc ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( original &#124; keep-format &#124; priority-tag &#124; default )</code> | 设置格式（ports） |

示例：

```
vlan set vid 100 state enable             # 建 VLAN 100
vlan set member port 2 vid 100 state enable  # 端口 2 加入
```

## svlan（94 条）

SVLAN（外层 VLAN）表与 VLAN 转换规则，用于 PON/OLT 场景的 QinQ。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>svlan init</code> | 初始化配置 |
| 2 | <code>svlan create svlan-table svid &lt;UINT:svid&gt;</code> | 执行 svlan create svlan-table svid <UINT:svid> |
| 3 | <code>svlan destroy svlan-table all</code> | 执行 svlan destroy svlan-table all |
| 4 | <code>svlan destroy svlan-table svid &lt;UINT:svid&gt;</code> | 执行 svlan destroy svlan-table svid <UINT:svid> |
| 5 | <code>svlan get priority-source</code> | 查询配置 |
| 6 | <code>svlan set priority-source ( internal-priority &#124; dot1q-priority &#124; svlan-member-config &#124; port-based-priority &#124; outer-tag-priority )</code> | 设置端口 |
| 7 | <code>svlan get service-port</code> | 查询端口 |
| 8 | <code>svlan set service-port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置端口（ports） |
| 9 | <code>svlan get port ( &lt;PORT_LIST:ports&gt; &#124; all ) svid</code> | 查询端口（ports） |
| 10 | <code>svlan set port ( &lt;PORT_LIST:ports&gt; &#124; all ) svid &lt;UINT:svid&gt;</code> | 设置端口（ports、svid） |
| 11 | <code>svlan set port ( &lt;PORT_LIST:ports&gt; &#124; all ) svlan-index &lt;UINT:svidx&gt;</code> | 设置端口（ports、svidx） |
| 12 | <code>svlan get port ( &lt;PORT_LIST:ports&gt; &#124; all ) svlan-index</code> | 查询端口（ports） |
| 13 | <code>svlan set entry &lt;UINT:index&gt; svid &lt;UINT:svid&gt;</code> | 设置表项（index、svid） |
| 14 | <code>svlan set entry &lt;UINT:index&gt; member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置表项（index、ports） |
| 15 | <code>svlan set entry &lt;UINT:index&gt; ( tag-member &#124; untag-member ) ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置表项（index、ports） |
| 16 | <code>svlan set entry &lt;UINT:index&gt; priority &lt;UINT:priority&gt;</code> | 设置表项（index、priority） |
| 17 | <code>svlan set entry &lt;UINT:index&gt; fid-msti state ( disable &#124; enable )</code> | 设置表项（开关）（index） |
| 18 | <code>svlan set entry &lt;UINT:index&gt; fid-msti &lt;UINT:fid_msti&gt;</code> | 设置表项（index、fid_msti） |
| 19 | <code>svlan set entry &lt;UINT:index&gt; enhanced-fid state ( disable &#124; enable )</code> | 设置增强 FID（开关）（index） |
| 20 | <code>svlan set entry &lt;UINT:index&gt; enhanced-fid &lt;UINT:efid&gt;</code> | 设置增强 FID（index、efid） |
| 21 | <code>svlan get entry &lt;UINT:index&gt;</code> | 查询表项（index） |
| 22 | <code>svlan get entry all</code> | 查询表项 |
| 23 | <code>svlan get vlan-conversion c2s entry &lt;UINT:index&gt;</code> | 查询表项（index） |
| 24 | <code>svlan get vlan-conversion c2s entry all</code> | 查询表项 |
| 25 | <code>svlan set vlan-conversion c2s entry &lt;UINT:index&gt; enhanced-vid &lt;UINT:evid&gt;</code> | 设置表项（index、evid） |
| 26 | <code>svlan set vlan-conversion c2s entry &lt;UINT:index&gt; member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置表项（index、ports） |
| 27 | <code>svlan set vlan-conversion c2s entry &lt;UINT:index&gt; svlan-index &lt;UINT:svidx&gt;</code> | 设置表项（index、svidx） |
| 28 | <code>svlan del vlan-conversion c2s vid &lt;UINT:vid&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all ) svid &lt;UINT:svid&gt;</code> | 删除版本（vid、ports、svid） |
| 29 | <code>svlan add vlan-conversion c2s vid &lt;UINT:vid&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all ) svid &lt;UINT:svid&gt;</code> | 添加版本（vid、ports、svid） |
| 30 | <code>svlan get vlan-conversion c2s vid &lt;UINT:vid&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询版本（vid、ports） |
| 31 | <code>svlan get vlan-conversion mc2s entry &lt;UINT:index&gt;</code> | 查询表项（index） |
| 32 | <code>svlan get vlan-conversion mc2s entry all</code> | 查询表项 |
| 33 | <code>svlan set vlan-conversion mc2s entry &lt;UINT:index&gt; state ( invalid &#124; valid )</code> | 设置表项（index） |
| 34 | <code>svlan set vlan-conversion mc2s entry &lt;UINT:index&gt; format ( dip &#124; dmac )</code> | 设置表项（index） |
| 35 | <code>svlan set vlan-conversion mc2s entry &lt;UINT:index&gt; ip &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:ip_mask&gt;</code> | 设置表项（index、ip、ip_mask） |
| 36 | <code>svlan set vlan-conversion mc2s entry &lt;UINT:index&gt; mac-address &lt;MACADDR:mac&gt; mac-mask &lt;MACADDR:mac_mask&gt;</code> | 设置MAC 地址（index、mac、mac_mask） |
| 37 | <code>svlan set vlan-conversion mc2s entry &lt;UINT:index&gt; svlan-index &lt;UINT:svidx&gt;</code> | 设置表项（index、svidx） |
| 38 | <code>svlan add vlan-conversion mc2s ip &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:ip_mask&gt; svid &lt;UINT:svid&gt;</code> | 添加版本（ip、ip_mask、svid） |
| 39 | <code>svlan del vlan-conversion mc2s ip &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:ip_mask&gt;</code> | 删除版本（ip、ip_mask） |
| 40 | <code>svlan get vlan-conversion mc2s ip &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:ip_mask&gt;</code> | 查询版本（ip、ip_mask） |
| 41 | <code>svlan add vlan-conversion mc2s mac-address &lt;MACADDR:mac&gt; mac-mask &lt;MACADDR:mac_mask&gt; svid &lt;UINT:svid&gt;</code> | 添加MAC 地址（mac、mac_mask、svid） |
| 42 | <code>svlan del vlan-conversion mc2s mac-address &lt;MACADDR:mac&gt; mac-mask &lt;MACADDR:mac_mask&gt;</code> | 删除MAC 地址（mac、mac_mask） |
| 43 | <code>svlan get vlan-conversion mc2s mac-address &lt;MACADDR:mac&gt; mac-mask &lt;MACADDR:mac_mask&gt;</code> | 查询MAC 地址（mac、mac_mask） |
| 44 | <code>svlan get vlan-conversion sp2c entry &lt;UINT:index&gt;</code> | 查询表项（index） |
| 45 | <code>svlan get vlan-conversion sp2c entry all</code> | 查询表项 |
| 46 | <code>svlan set vlan-conversion sp2c entry &lt;UINT:index&gt; state ( invalid &#124; valid )</code> | 设置表项（index） |
| 47 | <code>svlan set vlan-conversion sp2c entry &lt;UINT:index&gt; svlan-index &lt;UINT:svidx&gt;</code> | 设置表项（index、svidx） |
| 48 | <code>svlan set vlan-conversion sp2c entry &lt;UINT:index&gt; port &lt;UINT:port&gt;</code> | 设置表项（index、port） |
| 49 | <code>svlan set vlan-conversion sp2c entry &lt;UINT:index&gt; vid &lt;UINT:vid&gt;</code> | 设置表项（index、vid） |
| 50 | <code>svlan add vlan-conversion sp2c svid &lt;UINT:svid&gt; port &lt;UINT:port&gt; vid &lt;UINT:vid&gt;</code> | 添加版本（svid、port、vid） |
| 51 | <code>svlan del vlan-conversion sp2c svid &lt;UINT:svid&gt; port &lt;UINT:port&gt;</code> | 删除版本（svid、port） |
| 52 | <code>svlan get vlan-conversion sp2c svid &lt;UINT:svid&gt; port &lt;UINT:port&gt;</code> | 查询版本（svid、port） |
| 53 | <code>svlan add vlan-conversion sp2c svid &lt;UINT:svid&gt; port &lt;UINT:port&gt; priority &lt;UINT:priority&gt;</code> | 添加版本（svid、port、priority） |
| 54 | <code>svlan get svlan-table svid &lt;UINT:svid&gt;</code> | 查询表（svid） |
| 55 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置表（svid、ports） |
| 56 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; tag-member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置表（svid、ports） |
| 57 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; untag-member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置表（svid、ports） |
| 58 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; priority &lt;UINT:priority&gt;</code> | 设置表（svid、priority） |
| 59 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; fid-msti state ( disable &#124; enable )</code> | 设置表（开关）（svid） |
| 60 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; fid-msti &lt;UINT:fid_msti&gt;</code> | 设置表（svid、fid_msti） |
| 61 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; enhanced-fid state ( disable &#124; enable )</code> | 设置增强 FID（开关）（svid） |
| 62 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; enhanced-fid &lt;UINT:efid&gt;</code> | 设置增强 FID（svid、efid） |
| 63 | <code>svlan get tpid</code> | 查询配置 |
| 64 | <code>svlan get tpid entry &lt;UINT:index&gt; tpid</code> | 查询表项（index） |
| 65 | <code>svlan get tpid entry &lt;UINT:index&gt; state</code> | 查询表项（index） |
| 66 | <code>svlan set tpid &lt;UINT:tpid&gt;</code> | 设置配置（tpid） |
| 67 | <code>svlan set tpid entry &lt;UINT:index&gt; tpid &lt;UINT:tpid&gt;</code> | 设置表项（index、tpid） |
| 68 | <code>svlan set tpid entry &lt;UINT:index&gt; state ( disable &#124; enable )</code> | 设置表项（开关）（index） |
| 69 | <code>svlan get trap-priority</code> | 查询上送优先级 |
| 70 | <code>svlan set trap-priority &lt;UINT:priority&gt;</code> | 设置上送优先级（priority） |
| 71 | <code>svlan get state</code> | 查询配置 |
| 72 | <code>svlan set state ( enable &#124; disable )</code> | 设置配置（开关） |
| 73 | <code>svlan set dei-keep state ( disable &#124; enable )</code> | 设置配置（开关） |
| 74 | <code>svlan get dei-keep state</code> | 查询配置 |
| 75 | <code>svlan get untag</code> | 查询配置 |
| 76 | <code>svlan set untag ( drop &#124; trap-to-cpu &#124; port-based-svid )</code> | 设置端口 |
| 77 | <code>svlan set untag assign-svlan svid &lt;UINT:svid&gt;</code> | 设置SVLAN（svid） |
| 78 | <code>svlan get unmatch</code> | 查询配置 |
| 79 | <code>svlan set unmatch ( drop &#124; trap-to-cpu )</code> | 设置上送 |
| 80 | <code>svlan set unmatch assign-svlan svid &lt;UINT:svid&gt;</code> | 设置SVLAN（svid） |
| 81 | <code>svlan get vlan-aggregation port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询端口（ports） |
| 82 | <code>svlan set vlan-aggregation port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置端口（开关）（ports） |
| 83 | <code>svlan set lookup-type ( svlan-table &#124; vlan-4k-table )</code> | 设置表 |
| 84 | <code>svlan get lookup-type</code> | 查询配置 |
| 85 | <code>svlan get vlan-conversion sp2c unmatch-action</code> | 查询动作 |
| 86 | <code>svlan set vlan-conversion sp2c unmatch-action ( untag &#124; ctag )</code> | 设置动作 |
| 87 | <code>svlan get vlan-aggregation forced-state</code> | 查询VLAN |
| 88 | <code>svlan set vlan-aggregation forced-state ( disable &#124; enable )</code> | 设置VLAN（开关） |
| 89 | <code>svlan get vlan-aggregation vlan-type</code> | 查询VLAN |
| 90 | <code>svlan set vlan-aggregation vlan-type ( svl-only &#124; ivl-and-svl )</code> | 设置VLAN |
| 91 | <code>svlan get ds-unctag-cvid</code> | 查询配置 |
| 92 | <code>svlan set ds-unctag-cvid ( no-cvlan &#124; ingress-cvid )</code> | 设置入方向 |
| 93 | <code>svlan get ext-pvid port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 94 | <code>svlan set ext-pvid port ( &lt;PORT_LIST:ports&gt; &#124; all ) svid &lt;UINT:svid&gt;</code> | 设置端口（ports、svid） |

示例：

```
svlan set vid 200 state enable
svlan get vid 200
```

## l2（217 条）

L2 转发表：单播/组播/IP 组播表项、学习与老化、洪泛与未命中动作、hash 调试。这是交换机数据面的核心。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>l2-table init</code> | 初始化配置 |
| 2 | <code>l2-table del all { include-static }</code> | 删除配置 |
| 3 | <code>l2-table del ip-mcast dip &lt;IPV4ADDR:dip&gt;</code> | 删除IP 组播表项（dip） |
| 4 | <code>l2-table get ip-mcast dip &lt;IPV4ADDR:dip&gt;</code> | 查询IP 组播表项（dip） |
| 5 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 添加IP 组播表项（dip、ports） |
| 6 | <code>l2-table del mac-mcast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt;</code> | 删除组播 MAC 表项（fid、mac） |
| 7 | <code>l2-table add mac-mcast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 添加组播 MAC 表项（fid、mac、ports） |
| 8 | <code>l2-table get mac-mcast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt;</code> | 查询组播 MAC 表项（fid、mac） |
| 9 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none ) l3-interface &lt;UINT:index&gt;</code> | 添加IP 组播表项（dip、ports、index） |
| 10 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; priority &lt;UINT:priority&gt;</code> | 添加IP 组播表项（dip、priority） |
| 11 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; priority state ( disable &#124; enable )</code> | 添加IP 组播表项（开关）（dip） |
| 12 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | 添加IP 组播表项（dip、ext） |
| 13 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; l3routing state ( disable &#124; enable )</code> | 添加IP 组播表项（开关）（dip） |
| 14 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; forcedl3routing state ( disable &#124; enable )</code> | 添加IP 组播表项（开关）（dip） |
| 15 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; ext-port-idx &lt;UINT:index&gt;</code> | 添加IP 组播表项（dip、index） |
| 16 | <code>l2-table del ip-mcast sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt;</code> | 删除IP 组播表项（sip、dip） |
| 17 | <code>l2-table add ip-mcast sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 添加IP 组播表项（sip、dip、ports） |
| 18 | <code>l2-table add ip-mcast sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt; priority &lt;UINT:priority&gt;</code> | 添加IP 组播表项（sip、dip、priority） |
| 19 | <code>l2-table add ip-mcast sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt; priority state ( disable &#124; enable )</code> | 添加IP 组播表项（开关）（sip、dip） |
| 20 | <code>l2-table add ip-mcast sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | 添加IP 组播表项（sip、dip、ext） |
| 21 | <code>l2-table add ip-mcast sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt; ext-port-idx &lt;UINT:index&gt;</code> | 添加IP 组播表项（sip、dip、index） |
| 22 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 添加IP 组播表项（fid、dip、index） |
| 23 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | 添加IP 组播表项（fid、dip、index） |
| 24 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; l3routing state ( disable &#124; enable )</code> | 添加IP 组播表项（开关）（fid、dip、index） |
| 25 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none ) l3-interface &lt;UINT:l3index&gt;</code> | 添加IP 组播表项（fid、dip、index） |
| 26 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 添加IP 组播表项（fid、dip、ports） |
| 27 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | 添加IP 组播表项（fid、dip、ext） |
| 28 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; ext-port-idx &lt;UINT:index&gt;</code> | 添加IP 组播表项（fid、dip、index） |
| 29 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; l3routing state ( disable &#124; enable )</code> | 添加IP 组播表项（开关）（fid、dip） |
| 30 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none ) l3-interface &lt;UINT:l3index&gt;</code> | 添加IP 组播表项（fid、dip、ports） |
| 31 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | 添加IP 组播表项（vid、dip、index） |
| 32 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 添加IP 组播表项（vid、dip、index） |
| 33 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; l3routing state ( disable &#124; enable )</code> | 添加IP 组播表项（开关）（vid、dip、index） |
| 34 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none ) l3-interface &lt;UINT:l3index&gt;</code> | 添加IP 组播表项（vid、dip、index） |
| 35 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; l3routing state ( disable &#124; enable )</code> | 添加IP 组播表项（开关）（vid、dip） |
| 36 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none ) l3-interface &lt;UINT:l3index&gt;</code> | 添加IP 组播表项（vid、dip、ports） |
| 37 | <code>l2-table get ip-mcast sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt;</code> | 查询IP 组播表项（sip、dip） |
| 38 | <code>l2-table get ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt;</code> | 查询IP 组播表项（fid、dip、index） |
| 39 | <code>l2-table get ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt;</code> | 查询IP 组播表项（fid、dip） |
| 40 | <code>l2-table get ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt;</code> | 查询IP 组播表项（vid、dip、index） |
| 41 | <code>l2-table del ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt;</code> | 删除IP 组播表项（fid、dip、index） |
| 42 | <code>l2-table del ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt;</code> | 删除IP 组播表项（fid、dip） |
| 43 | <code>l2-table del ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt;</code> | 删除IP 组播表项（vid、dip、index） |
| 44 | <code>l2-table add ip-mcast dip6 &lt;IPV6ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 添加IP 组播表项（dip、ports） |
| 45 | <code>l2-table add ip-mcast dip6 &lt;IPV6ADDR:dip&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | 添加IP 组播表项（dip、ext） |
| 46 | <code>l2-table add ip-mcast dip6 &lt;IPV6ADDR:dip&gt; l3routing state ( disable &#124; enable )</code> | 添加IP 组播表项（开关）（dip） |
| 47 | <code>l2-table add ip-mcast dip6 &lt;IPV6ADDR:dip&gt; l3table &lt;UINT:index&gt;</code> | 添加IP 组播表项（dip、index） |
| 48 | <code>l2-table get ip-mcast dip6 &lt;IPV6ADDR:dip&gt;</code> | 查询IP 组播表项（dip） |
| 49 | <code>l2-table del ip-mcast dip6 &lt;IPV6ADDR:dip&gt;</code> | 删除IP 组播表项（dip） |
| 50 | <code>l2-table del ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt;</code> | 删除IP 组播表项（vid、dip） |
| 51 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 添加IP 组播表项（vid、dip、ports） |
| 52 | <code>l2-table get ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt;</code> | 查询IP 组播表项（vid、dip） |
| 53 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; priority &lt;UINT:priority&gt;</code> | 添加IP 组播表项（vid、dip、priority） |
| 54 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; priority state ( disable &#124; enable )</code> | 添加IP 组播表项（开关）（vid、dip） |
| 55 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | 添加IP 组播表项（vid、dip、ext） |
| 56 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; ext-port-idx &lt;UINT:index&gt;</code> | 添加IP 组播表项（vid、dip、index） |
| 57 | <code>l2-table add mac-mcast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; priority state ( disable &#124; enable )</code> | 添加组播 MAC 表项（开关）（fid、mac） |
| 58 | <code>l2-table add mac-mcast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; priority &lt;UINT:priority&gt;</code> | 添加组播 MAC 表项（fid、mac、priority） |
| 59 | <code>l2-table add mac-mcast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | 添加组播 MAC 表项（fid、mac、ext） |
| 60 | <code>l2-table add mac-mcast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; ext-port-idx &lt;UINT:index&gt;</code> | 添加组播 MAC 表项（fid、mac、index） |
| 61 | <code>l2-table del mac-mcast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt;</code> | 删除组播 MAC 表项（vid、mac） |
| 62 | <code>l2-table add mac-mcast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 添加组播 MAC 表项（vid、mac、ports） |
| 63 | <code>l2-table add mac-mcast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; priority state ( disable &#124; enable )</code> | 添加组播 MAC 表项（开关）（vid、mac） |
| 64 | <code>l2-table add mac-mcast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; priority &lt;UINT:priority&gt;</code> | 添加组播 MAC 表项（vid、mac、priority） |
| 65 | <code>l2-table add mac-mcast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | 添加组播 MAC 表项（vid、mac、ext） |
| 66 | <code>l2-table add mac-mcast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; ext-port-idx &lt;UINT:index&gt;</code> | 添加组播 MAC 表项（vid、mac、index） |
| 67 | <code>l2-table add mac-mcast mac-address &lt;MACADDR:mac&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 添加组播 MAC 表项（mac、ports） |
| 68 | <code>l2-table add mac-mcast mac-address &lt;MACADDR:mac&gt; ext-port-idx &lt;UINT:index&gt;</code> | 添加组播 MAC 表项（mac、index） |
| 69 | <code>l2-table get mac-mcast mac-address &lt;MACADDR:mac&gt;</code> | 查询组播 MAC 表项（mac） |
| 70 | <code>l2-table del mac-mcast mac-address &lt;MACADDR:mac&gt;</code> | 删除组播 MAC 表项（mac） |
| 71 | <code>l2-table get mac-mcast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt;</code> | 查询组播 MAC 表项（vid、mac） |
| 72 | <code>l2-table del mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt;</code> | 删除单播 MAC 表项（vid、mac） |
| 73 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; spn &lt;UINT:port&gt;</code> | 添加单播 MAC 表项（vid、mac、port） |
| 74 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; age &lt;UINT:age&gt;</code> | 添加单播 MAC 表项（vid、mac、age） |
| 75 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; static state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（vid、mac） |
| 76 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; filter-id &lt;UINT:fid&gt;</code> | 添加单播 MAC 表项（vid、mac、fid） |
| 77 | <code>l2-table set mac-ucast enhanced-filter-id &lt;UINT:efid&gt;</code> | 设置单播 MAC 表项（efid） |
| 78 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; priority state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（vid、mac） |
| 79 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; sa-priority state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（vid、mac） |
| 80 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; priority &lt;UINT:priority&gt;</code> | 添加单播 MAC 表项（vid、mac、priority） |
| 81 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; arp-usage state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（vid、mac） |
| 82 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; auth state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（vid、mac） |
| 83 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; da-block state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（vid、mac） |
| 84 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; sa-block state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（vid、mac） |
| 85 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; ext-spn &lt;UINT:port&gt;</code> | 添加单播 MAC 表项（vid、mac、port） |
| 86 | <code>l2-table del mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt;</code> | 删除单播 MAC 表项（fid、mac） |
| 87 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; spn &lt;UINT:port&gt;</code> | 添加单播 MAC 表项（fid、mac、port） |
| 88 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; vid &lt;UINT:vid&gt;</code> | 添加单播 MAC 表项（fid、mac、vid） |
| 89 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; age &lt;UINT:age&gt;</code> | 添加单播 MAC 表项（fid、mac、age） |
| 90 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; static state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（fid、mac） |
| 91 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; priority state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（fid、mac） |
| 92 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; sa-priority state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（fid、mac） |
| 93 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; priority &lt;UINT:priority&gt;</code> | 添加单播 MAC 表项（fid、mac、priority） |
| 94 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; arp-usage state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（fid、mac） |
| 95 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; auth state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（fid、mac） |
| 96 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; da-block state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（fid、mac） |
| 97 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; sa-block state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（fid、mac） |
| 98 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; ext-spn &lt;UINT:port&gt;</code> | 添加单播 MAC 表项（fid、mac、port） |
| 99 | <code>l2-table get mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; enhanced-filter-id &lt;UINT:efid&gt;</code> | 查询单播 MAC 表项（fid、mac、efid） |
| 100 | <code>l2-table get mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; enhanced-filter-id &lt;UINT:efid&gt;</code> | 查询单播 MAC 表项（vid、mac、efid） |
| 101 | <code>l2-table get mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt;</code> | 查询单播 MAC 表项（fid、mac） |
| 102 | <code>l2-table get mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt;</code> | 查询单播 MAC 表项（vid、mac） |
| 103 | <code>l2-table get aging-out port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询老化（ports） |
| 104 | <code>l2-table set aging-out port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置老化（开关）（ports） |
| 105 | <code>l2-table get aging-time</code> | 查询老化时间 |
| 106 | <code>l2-table set aging-time &lt;UINT:time&gt;</code> | 设置老化时间（time） |
| 107 | <code>l2-table get cam state</code> | 查询配置 |
| 108 | <code>l2-table set cam state ( disable &#124; enable )</code> | 设置配置（开关） |
| 109 | <code>l2-table get cam full-act</code> | 查询配置 |
| 110 | <code>l2-table set cam full-act ( forward &#124; trap-to-cpu )</code> | 设置上送 |
| 111 | <code>l2-table get limit-learning action</code> | 查询学习上限 |
| 112 | <code>l2-table set limit-learning action ( copy-to-cpu &#124; drop &#124; forward &#124; trap-to-cpu )</code> | 设置学习上限 |
| 113 | <code>l2-table get limit-learning count</code> | 查询学习上限 |
| 114 | <code>l2-table set limit-learning count &lt;UINT:count&gt;</code> | 设置学习上限（count） |
| 115 | <code>l2-table set limit-learning count unlimited</code> | 设置学习上限 |
| 116 | <code>l2-table get limit-learning entry action</code> | 查询学习上限 |
| 117 | <code>l2-table set limit-learning entry action ( forward &#124; trap-to-cpu )</code> | 设置学习上限 |
| 118 | <code>l2-table get limit-learning include</code> | 查询学习上限 |
| 119 | <code>l2-table set limit-learning include ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置学习上限（ports） |
| 120 | <code>l2-table get limit-learning port ( &lt;PORT_LIST:ports&gt; &#124; all ) action</code> | 查询学习上限（ports） |
| 121 | <code>l2-table get learning-count</code> | 查询配置 |
| 122 | <code>l2-table get learning-count port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 123 | <code>l2-table set limit-learning port ( &lt;PORT_LIST:ports&gt; &#124; all ) action ( copy-to-cpu &#124; drop &#124; forward &#124; trap-to-cpu )</code> | 设置学习上限（ports） |
| 124 | <code>l2-table get limit-learning port ( &lt;PORT_LIST:ports&gt; &#124; all ) count</code> | 查询学习上限（ports） |
| 125 | <code>l2-table set limit-learning port ( &lt;PORT_LIST:ports&gt; &#124; all ) count &lt;UINT:count&gt;</code> | 设置学习上限（ports、count） |
| 126 | <code>l2-table set limit-learning port ( &lt;PORT_LIST:ports&gt; &#124; all ) count unlimited</code> | 设置学习上限（ports） |
| 127 | <code>l2-table get link-down-flush state</code> | 查询链路 Down 刷新 |
| 128 | <code>l2-table set link-down-flush state ( disable &#124; enable )</code> | 设置链路 Down 刷新（开关） |
| 129 | <code>l2-table get lookup-miss multicast trap-priority</code> | 查询查表未命中 |
| 130 | <code>l2-table set lookup-miss multicast trap-priority &lt;UINT:priority&gt;</code> | 设置查表未命中（priority） |
| 131 | <code>l2-table get lookup-miss multicast reserved-flooding</code> | 查询查表未命中 |
| 132 | <code>l2-table set lookup-miss multicast reserved-flooding ( disable &#124; enable )</code> | 设置查表未命中（开关） |
| 133 | <code>l2-table get lookup-miss multicast reserved-action ( ipv4 &#124; ipv6 ) action</code> | 查询查表未命中 |
| 134 | <code>l2-table set lookup-miss multicast reserved-action ( ipv4 &#124; ipv6 ) action ( normal-uknown-mc &#124; flood-in-vlan &#124; trap-to-cpu )</code> | 设置查表未命中 |
| 135 | <code>l2-table get lookup-miss multicast reserved-addr ipv6</code> | 查询查表未命中 |
| 136 | <code>l2-table set lookup-miss multicast reserved-addr ipv6 ( 1 &#124; 2 &#124; 5 &#124; 8 &#124; e &#124; solicited-node ) state ( enable &#124; disable )</code> | 设置查表未命中（开关） |
| 137 | <code>l2-table get lookup-miss multicast trap ( icmpv6 &#124; dhcpv6 ) state</code> | 查询查表未命中 |
| 138 | <code>l2-table set lookup-miss multicast trap ( icmpv6 &#124; dhcpv6 ) state ( enable &#124; disable )</code> | 设置查表未命中（开关） |
| 139 | <code>l2-table get lookup-miss ( broadcast &#124; unicast &#124; multicast ) flood-ports</code> | 查询查表未命中 |
| 140 | <code>l2-table set lookup-miss ( broadcast &#124; unicast &#124; multicast ) flood-ports ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置查表未命中（ports） |
| 141 | <code>l2-table get lookup-miss port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( multicast &#124; ip-mcast &#124; ip6-mcast &#124; unicast &#124; broadcast ) action</code> | 查询IP 组播表项（ports） |
| 142 | <code>l2-table set lookup-miss port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( ip-mcast &#124; ip6-mcast ) action ( drop &#124; flood-in-vlan &#124; trap-to-cpu )</code> | 设置IP 组播表项（ports） |
| 143 | <code>l2-table set lookup-miss port ( &lt;PORT_LIST:ports&gt; &#124; all ) multicast action ( drop &#124; drop-exclude-rma &#124; flood-in-vlan &#124; trap-to-cpu )</code> | 设置查表未命中（ports） |
| 144 | <code>l2-table set lookup-miss port ( &lt;PORT_LIST:ports&gt; &#124; all ) unicast action ( drop &#124; flood-in-vlan &#124; trap-to-cpu )</code> | 设置查表未命中（ports） |
| 145 | <code>l2-table set lookup-miss port ( &lt;PORT_LIST:ports&gt; &#124; all ) broadcast action ( flood-in-vlan &#124; trap-to-cpu &#124; follow-fb )</code> | 设置查表未命中（ports） |
| 146 | <code>l2-table get lookup-hit unicast forwarding</code> | 查询查表命中 |
| 147 | <code>l2-table set lookup-hit unicast forwarding ( lut &#124; fb &#124; fb-lut )</code> | 设置查表命中 |
| 148 | <code>l2-table get lookup-hit wan-ports</code> | 查询查表命中 |
| 149 | <code>l2-table set lookup-hit wan-port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置查表命中（ports） |
| 150 | <code>l2-table set ip-mcast-mode ( dip &#124; dip-and-sip &#124; dip-and-vid &#124; vid-and-mac &#124; dip-and-cvid &#124; dip-and-fid-vid )</code> | 设置IP 组播表项 |
| 151 | <code>l2-table get ip-mcast-mode</code> | 查询IP 组播表项 |
| 152 | <code>l2-table set ip-mcast-vlan-mode ( ivl-svl &#124; no-vlan &#124; always-vlan )</code> | 设置IP 组播表项 |
| 153 | <code>l2-table get ip-mcast-vlan-mode</code> | 查询IP 组播表项 |
| 154 | <code>l2-table set ipv6-mcast-mode ( mac-and-fid-vid &#124; dip )</code> | 设置IPv6 组播表项 |
| 155 | <code>l2-table get ipv6-mcast-mode</code> | 查询IPv6 组播表项 |
| 156 | <code>l2-table set ext-mbr-cfg ext-port-idx &lt;UINT:index&gt; ext ( &lt;PORT_LIST:exts&gt; &#124; all &#124; none )</code> | 设置扩展成员配置（index、exts） |
| 157 | <code>l2-table get ext-mbr-cfg ext-port-idx &lt;UINT:index&gt;</code> | 查询扩展成员配置（index） |
| 158 | <code>l2-table get vid-unmatch port ( &lt;PORT_LIST:ports&gt; &#124; all ) action</code> | 查询VID 不匹配（ports） |
| 159 | <code>l2-table set vid-unmatch port ( &lt;PORT_LIST:ports&gt; &#124; all ) action ( forward &#124; trap-to-cpu )</code> | 设置VID 不匹配（ports） |
| 160 | <code>l2-table get ( port-move &#124; unknown-sa ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) action</code> | 查询未知源 MAC（ports） |
| 161 | <code>l2-table set port-move port ( &lt;PORT_LIST:ports&gt; &#124; all ) action forward-disable-learn</code> | 设置端口迁移（ports） |
| 162 | <code>l2-table set ( port-move &#124; unknown-sa ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) action ( copy-to-cpu &#124; drop &#124; forward &#124; trap-to-cpu )</code> | 设置未知源 MAC（ports） |
| 163 | <code>l2-table set flush mac-ucast</code> | 设置单播 MAC 表项 |
| 164 | <code>l2-table set flush mac-ucast include-static</code> | 设置单播 MAC 表项 |
| 165 | <code>l2-table set flush mac-ucast static-only</code> | 设置单播 MAC 表项 |
| 166 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) filter-id &lt;UINT:fid&gt;</code> | 设置单播 MAC 表项（ports、fid） |
| 167 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) filter-id &lt;UINT:fid&gt; include-static</code> | 设置单播 MAC 表项（ports、fid） |
| 168 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) filter-id &lt;UINT:fid&gt; static-only</code> | 设置单播 MAC 表项（ports、fid） |
| 169 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) vid &lt;UINT:vid&gt;</code> | 设置单播 MAC 表项（ports、vid） |
| 170 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) vid &lt;UINT:vid&gt; include-static</code> | 设置单播 MAC 表项（ports、vid） |
| 171 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) vid &lt;UINT:vid&gt; static-only</code> | 设置单播 MAC 表项（ports、vid） |
| 172 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 设置单播 MAC 表项（ports） |
| 173 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) include-static</code> | 设置单播 MAC 表项（ports） |
| 174 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) static-only</code> | 设置单播 MAC 表项（ports） |
| 175 | <code>l2-table set ip-mcast-data port ( &lt;PORT_LIST:ports&gt; &#124; all ) action ( forward &#124; drop )</code> | 设置IP 组播表项（ports） |
| 176 | <code>l2-table get ip-mcast-data port ( &lt;PORT_LIST:ports&gt; &#124; all ) action</code> | 查询IP 组播表项（ports） |
| 177 | <code>l2-table get entry address &lt;UINT:address&gt;</code> | 查询表项（address） |
| 178 | <code>l2-table get next-entry address &lt;UINT:address&gt;</code> | 查询表项（address） |
| 179 | <code>l2-table get next-entry mac-ucast address &lt;UINT:address&gt;</code> | 查询单播 MAC 表项（address） |
| 180 | <code>l2-table get next-entry mac-ucast address &lt;UINT:address&gt; spn &lt;UINT:port&gt;</code> | 查询单播 MAC 表项（address、port） |
| 181 | <code>l2-table get next-entry l2-mcast address &lt;UINT:address&gt;</code> | 查询表项（address） |
| 182 | <code>l2-table get next-entry ip-mcast address &lt;UINT:address&gt;</code> | 查询IP 组播表项（address） |
| 183 | <code>l2-table get next-entry l2-ip-mcast address &lt;UINT:address&gt;</code> | 查询IP 组播表项（address） |
| 184 | <code>l2-table get src-port-egress-filter port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询源端口出过滤（ports） |
| 185 | <code>l2-table set src-port-egress-filter port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置源端口出过滤（开关）（ports） |
| 186 | <code>l2-table get src-port-egress-filter ext &lt;PORT_LIST:exts&gt; state</code> | 查询源端口出过滤（exts） |
| 187 | <code>l2-table set src-port-egress-filter ext &lt;PORT_LIST:exts&gt; state ( disable &#124; enable )</code> | 设置源端口出过滤（开关）（exts） |
| 188 | <code>l2-table get learning-exceed</code> | 查询配置 |
| 189 | <code>l2-table get learning-exceed port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 190 | <code>l2-table clear learning-exceed</code> | 清空配置 |
| 191 | <code>l2-table clear l2-table</code> | 清空表 |
| 192 | <code>l2-table clear learning-exceed port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 清空端口（ports） |
| 193 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; ctag-if state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（vid、mac） |
| 194 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; ctag-if vid &lt;UINT:cvid&gt;</code> | 添加单播 MAC 表项（vid、mac、cvid） |
| 195 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; ctag-if state ( disable &#124; enable )</code> | 添加单播 MAC 表项（开关）（fid、mac） |
| 196 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; ctag-if vid &lt;UINT:cvid&gt;</code> | 添加单播 MAC 表项（fid、mac、cvid） |
| 197 | <code>l2-table get nolearn-aging state</code> | 查询不学习老化 |
| 198 | <code>l2-table set nolearn-aging state ( disable &#124; enable )</code> | 设置不学习老化（开关） |
| 199 | <code>l2-table get svl-untag-vid-learn</code> | 查询SVL 无标签 VID 学习 |
| 200 | <code>l2-table set svl-untag-vid-learn ( ingress-vid &#124; vid0 )</code> | 设置SVL 无标签 VID 学习 |
| 201 | <code>l2-table get entry address valid</code> | 查询表项 |
| 202 | <code>l2-table set arp-usage-as-known ( follow-age &#124; always-known )</code> | 设置ARP 用途 |
| 203 | <code>l2-table get arp-usage-as-known</code> | 查询ARP 用途 |
| 204 | <code>l2-table set trap-priority &lt;UINT:priority&gt;</code> | 设置上送优先级（priority） |
| 205 | <code>l2-table get trap-priority</code> | 查询上送优先级 |
| 206 | <code>l2-table clear hash</code> | 清空配置 |
| 207 | <code>l2-table set hash dmac-address &lt;MACADDR:dmac&gt;</code> | 设置MAC 地址（dmac） |
| 208 | <code>l2-table set hash filter-id &lt;UINT:fid&gt;</code> | 设置配置（fid） |
| 209 | <code>l2-table set hash enhanced-filter-id &lt;UINT:efid&gt;</code> | 设置配置（efid） |
| 210 | <code>l2-table set hash vid &lt;UINT:vid&gt;</code> | 设置配置（vid） |
| 211 | <code>l2-table set hash gip &lt;IPV4ADDR:gip&gt;</code> | 设置配置（gip） |
| 212 | <code>l2-table set hash sip &lt;IPV4ADDR:sip&gt;</code> | 设置配置（sip） |
| 213 | <code>l2-table set hash dip6 &lt;IPV6ADDR:dip&gt;</code> | 设置配置（dip） |
| 214 | <code>l2-table set hash sip-filter ( enable &#124; disable )</code> | 设置配置（开关） |
| 215 | <code>l2-table set hash sip-index &lt;UINT:index&gt;</code> | 设置配置（index） |
| 216 | <code>l2-table get hash ( uc-svl &#124; uc-ivl &#124; mc-svl &#124; mc-ivl &#124; mc-only &#124; sip-gip &#124; gip-fid &#124; gip-vid &#124; gip-only &#124; gip-fid-sipfilter &#124; gip-vid-sipfilter &#124; dip6 )</code> | 查询配置 |
| 217 | <code>l2-table show hash</code> | 显示配置 |

示例：

```
l2-table get mac-ucast vid 100 mac-address 00:11:22:33:44:55  # 查表项
l2-table set flush mac-ucast             # 清空动态表
l2-table set aging-time 300              # 老化 300 秒
l2-table get lookup-miss port 1 unicast action  # 未命中单播动作
```

## acl（151 条）

ACL：规则字段、动作（放行/丢弃/上送/镜像/重定向/计量）、模板与范围表。规则号与动作分离设置。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>acl init</code> | 初始化配置 |
| 2 | <code>acl show</code> | 显示配置 |
| 3 | <code>acl clear</code> | 清空配置 |
| 4 | <code>acl show rule</code> | 显示规则 |
| 5 | <code>acl add entry &lt;UINT:index&gt;</code> | 添加表项（index） |
| 6 | <code>acl del entry &lt;UINT:index&gt;</code> | 删除表项（index） |
| 7 | <code>acl del entry all</code> | 删除表项 |
| 8 | <code>acl get entry &lt;UINT:index&gt;</code> | 查询表项（index） |
| 9 | <code>acl set rule ( dmac &#124; smac ) data &lt;MACADDR:mac&gt; mask &lt;MACADDR:mac_mask&gt;</code> | 设置规则（mac、mac_mask） |
| 10 | <code>acl set rule ( dmac &#124; smac ) data &lt;MACADDR:mac&gt;</code> | 设置规则（mac） |
| 11 | <code>acl set rule ( sip &#124; dip ) data &lt;IPV4ADDR:ip&gt; mask &lt;IPV4ADDR:ip_mask&gt;</code> | 设置规则（ip、ip_mask） |
| 12 | <code>acl set rule ( sip &#124; dip ) data &lt;IPV4ADDR:ip&gt;</code> | 设置规则（ip） |
| 13 | <code>acl set rule ( sip6 &#124; dip6 ) data &lt;IPV6ADDR:ip6&gt;</code> | 设置规则（ip6） |
| 14 | <code>acl set rule ( sip6 &#124; dip6 ) data &lt;IPV6ADDR:ip6&gt; mask &lt;IPV6ADDR:ip6_mask&gt;</code> | 设置规则（ip6、ip6_mask） |
| 15 | <code>acl set rule ( ethertype &#124; gemport-llid &#124; next-header &#124; ip-proto ) data &lt;UINT:data&gt;</code> | 设置规则（data） |
| 16 | <code>acl set rule ( ethertype &#124; gemport-llid &#124; next-header &#124; ip-proto ) data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 17 | <code>acl set rule ( tcp-sport &#124; tcp-dport &#124; udp-sport &#124; udp-dport ) data &lt;UINT:data&gt;</code> | 设置规则（data） |
| 18 | <code>acl set rule ( tcp-sport &#124; tcp-dport &#124; udp-sport &#124; udp-dport ) data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 19 | <code>acl set rule ( sip-inner &#124; dip-inner ) data &lt;IPV4ADDR:ip&gt; mask &lt;IPV4ADDR:ip_mask&gt;</code> | 设置规则（ip、ip_mask） |
| 20 | <code>acl set rule ( sip-inner &#124; dip-inner ) data &lt;IPV4ADDR:ip&gt;</code> | 设置规则（ip） |
| 21 | <code>acl set rule ( ip-proto-inner &#124; frame-type-tags ) data &lt;UINT:data&gt;</code> | 设置规则（data） |
| 22 | <code>acl set rule ( ip-proto-inner &#124; frame-type-tags ) data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 23 | <code>acl set rule ( range-l4port-0 &#124; range-l4port-1 &#124; range-ip-0 &#124; range-ip-1 ) data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置L4 端口范围（data、mask） |
| 24 | <code>acl set rule range-l4port care-range &lt;MASK_LIST:list&gt;</code> | 设置L4 端口范围（list） |
| 25 | <code>acl set rule ( range-vid &#124; range-ip &#124; range-length ) care-range &lt;MASK_LIST:list&gt;</code> | 设置VID 范围（list） |
| 26 | <code>acl set rule range-l4port care-range ( &lt;MASK_LIST:list&gt; &#124; none ) mask-range &lt;MASK_LIST:mask&gt;</code> | 设置L4 端口范围（list、mask） |
| 27 | <code>acl set rule ( range-vid &#124; range-ip &#124; range-length ) care-range ( &lt;MASK_LIST:list&gt; &#124; none ) mask-range &lt;MASK_LIST:mask&gt;</code> | 设置VID 范围（list、mask） |
| 28 | <code>acl set rule ctag data vid &lt;UINT:vid&gt; priority &lt;UINT:priority&gt; cfi &lt;UINT:cfi&gt;</code> | 设置规则（vid、priority、cfi） |
| 29 | <code>acl set rule ctag data vid &lt;UINT:vid&gt; priority &lt;UINT:priority&gt; cfi &lt;UINT:cfi&gt; mask vid &lt;UINT:vid_mask&gt; priority &lt;UINT:priority_mask&gt; cfi &lt;UINT:cfi_mask&gt;</code> | 设置规则（vid、priority、cfi） |
| 30 | <code>acl set rule stag data vid &lt;UINT:vid&gt; priority &lt;UINT:priority&gt; dei &lt;UINT:dei&gt;</code> | 设置规则（vid、priority、dei） |
| 31 | <code>acl set rule stag data vid &lt;UINT:vid&gt; priority &lt;UINT:priority&gt; dei &lt;UINT:dei&gt; mask vid &lt;UINT:vid_mask&gt; priority &lt;UINT:priority_mask&gt; dei &lt;UINT:dei_mask&gt;</code> | 设置规则（vid、priority、dei） |
| 32 | <code>acl set rule user-field &lt;UINT:index&gt; data &lt;UINT:data&gt;</code> | 设置规则（index、data） |
| 33 | <code>acl set rule user-field &lt;UINT:index&gt; data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（index、data、mask） |
| 34 | <code>acl set rule pattern field-index &lt;UINT:index&gt; data &lt;UINT:data&gt;</code> | 设置规则（index、data） |
| 35 | <code>acl set rule pattern field-index &lt;UINT:index&gt; data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（index、data、mask） |
| 36 | <code>acl set rule field-valid care-field &lt;MASK_LIST:list&gt;</code> | 设置规则（list） |
| 37 | <code>acl set rule field-valid care-field &lt;MASK_LIST:list&gt; mask-field &lt;MASK_LIST:mask&gt;</code> | 设置规则（list、mask） |
| 38 | <code>acl set rule ext data &lt;UINT:data&gt;</code> | 设置规则（data） |
| 39 | <code>acl set rule ext data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 40 | <code>acl set rule care-tags { ctag } { ip } { ipv6 } { pppoe } { stag } { tcp } { udp } { no-ctag } { no-stag }</code> | 设置规则 |
| 41 | <code>acl set rule port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置规则（ports） |
| 42 | <code>acl set rule template entry &lt;UINT:index&gt;</code> | 设置模板（index） |
| 43 | <code>acl set rule operation reverse-state ( disable &#124; enable )</code> | 设置规则（开关） |
| 44 | <code>acl set rule state ( valid &#124; invalid )</code> | 设置规则 |
| 45 | <code>acl get entry &lt;UINT:index&gt; action</code> | 查询动作（index） |
| 46 | <code>acl get range-vid entry &lt;UINT:index&gt;</code> | 查询VID 范围（index） |
| 47 | <code>acl set range-vid entry &lt;UINT:index&gt; state ( invalid &#124; valid )</code> | 设置VID 范围（index） |
| 48 | <code>acl set range-vid entry &lt;UINT:index&gt; type ( svid &#124; cvid )</code> | 设置VID 范围（index） |
| 49 | <code>acl set range-vid entry &lt;UINT:index&gt; low-bound &lt;UINT:vid&gt;</code> | 设置VID 范围（index、vid） |
| 50 | <code>acl set range-vid entry &lt;UINT:index&gt; up-bound &lt;UINT:vid&gt;</code> | 设置VID 范围（index、vid） |
| 51 | <code>acl get range-ip entry &lt;UINT:index&gt;</code> | 查询IP 范围（index） |
| 52 | <code>acl set range-ip entry &lt;UINT:index&gt; state ( invalid &#124; valid )</code> | 设置IP 范围（index） |
| 53 | <code>acl set range-ip entry &lt;UINT:index&gt; type ( sip &#124; dip &#124; sip6 &#124; dip6 &#124; sip-inner &#124; dip-inner )</code> | 设置IP 范围（index） |
| 54 | <code>acl set range-ip entry &lt;UINT:index&gt; low-bound &lt;IPV4ADDR:low_bound_ip&gt; up-bound &lt;IPV4ADDR:up_bound_ip&gt;</code> | 设置IP 范围（index、low_bound_ip、up_bound_ip） |
| 55 | <code>acl set range-ip entry &lt;UINT:index&gt; low-bound-ip6 &lt;IPV6ADDR:low_ip&gt; up-bound-ip6 &lt;IPV6ADDR:up_ip&gt;</code> | 设置IP 范围（index、low_ip、up_ip） |
| 56 | <code>acl get range-l4port entry &lt;UINT:index&gt;</code> | 查询L4 端口范围（index） |
| 57 | <code>acl set range-l4port entry &lt;UINT:index&gt; state ( invalid &#124; valid )</code> | 设置L4 端口范围（index） |
| 58 | <code>acl set range-l4port entry &lt;UINT:index&gt; type ( src-port &#124; dst-port )</code> | 设置L4 端口范围（index） |
| 59 | <code>acl set range-l4port entry &lt;UINT:index&gt; low-bound &lt;UINT:l4port&gt;</code> | 设置L4 端口范围（index、l4port） |
| 60 | <code>acl set range-l4port entry &lt;UINT:index&gt; up-bound &lt;UINT:l4port&gt;</code> | 设置L4 端口范围（index、l4port） |
| 61 | <code>acl get range-length entry &lt;UINT:index&gt;</code> | 查询帧长范围（index） |
| 62 | <code>acl set range-length entry &lt;UINT:index&gt; low-bound &lt;UINT:length&gt;</code> | 设置帧长范围（index、length） |
| 63 | <code>acl set range-length entry &lt;UINT:index&gt; up-bound &lt;UINT:length&gt;</code> | 设置帧长范围（index、length） |
| 64 | <code>acl set range-length entry &lt;UINT:index&gt; reverse-state ( disable &#124; enable )</code> | 设置帧长范围（开关）（index） |
| 65 | <code>acl get port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询端口（ports） |
| 66 | <code>acl set port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | 设置端口（开关）（ports） |
| 67 | <code>acl get port ( &lt;PORT_LIST:ports&gt; &#124; all ) permit</code> | 查询端口（ports） |
| 68 | <code>acl set port ( &lt;PORT_LIST:ports&gt; &#124; all ) permit ( enable &#124; disable )</code> | 设置端口（开关）（ports） |
| 69 | <code>acl set action cvlan ingress vid &lt;UINT:vid&gt;</code> | 设置动作（vid） |
| 70 | <code>acl set action cvlan egress vid &lt;UINT:vid&gt;</code> | 设置动作（vid） |
| 71 | <code>acl set action cvlan using-svid</code> | 设置动作 |
| 72 | <code>acl set action cvlan meter &lt;UINT:index&gt;</code> | 设置动作（index） |
| 73 | <code>acl set action cvlan statistic &lt;UINT:index&gt;</code> | 设置动作（index） |
| 74 | <code>acl set action cvlan remarking dot1p &lt;UINT:priority&gt;</code> | 设置重标记（priority） |
| 75 | <code>acl set action cvlan bandwidth-metering &lt;UINT:index&gt;</code> | 设置动作（index） |
| 76 | <code>acl set action svlan ingress svid &lt;UINT:svid&gt;</code> | 设置动作（svid） |
| 77 | <code>acl set action svlan egress svid &lt;UINT:svid&gt;</code> | 设置动作（svid） |
| 78 | <code>acl set action svlan using-cvid</code> | 设置动作 |
| 79 | <code>acl set action svlan meter &lt;UINT:index&gt;</code> | 设置动作（index） |
| 80 | <code>acl set action svlan statistic &lt;UINT:index&gt;</code> | 设置动作（index） |
| 81 | <code>acl set action svlan remarking dscp &lt;UINT:dscp&gt;</code> | 设置重标记（dscp） |
| 82 | <code>acl set action svlan remarking dot1p &lt;UINT:priority&gt;</code> | 设置重标记（priority） |
| 83 | <code>acl set action svlan route nexthop &lt;UINT:index&gt;</code> | 设置动作（index） |
| 84 | <code>acl set action svlan bandwidth-metering &lt;UINT:index&gt;</code> | 设置动作（index） |
| 85 | <code>acl set action priority assign-priority &lt;UINT:priority&gt;</code> | 设置动作（priority） |
| 86 | <code>acl set action priority remarking dscp &lt;UINT:dscp&gt;</code> | 设置重标记（dscp） |
| 87 | <code>acl set action priority remarking dot1p &lt;UINT:priority&gt;</code> | 设置重标记（priority） |
| 88 | <code>acl set action priority remarking tos-tc &lt;UINT:tos&gt; mask &lt;UINT:mask&gt;</code> | 设置重标记（tos、mask） |
| 89 | <code>acl set action priority meter &lt;UINT:index&gt;</code> | 设置动作（index） |
| 90 | <code>acl set action priority statistic &lt;UINT:index&gt;</code> | 设置动作（index） |
| 91 | <code>acl set action priority route nexthop &lt;UINT:index&gt;</code> | 设置动作（index） |
| 92 | <code>acl set action priority bandwidth-metering &lt;UINT:index&gt;</code> | 设置动作（index） |
| 93 | <code>acl set action remarking dscp &lt;UINT:dscp&gt;</code> | 设置重标记（dscp） |
| 94 | <code>acl set action remarking dot1p &lt;UINT:priority&gt;</code> | 设置重标记（priority） |
| 95 | <code>acl set action meter &lt;UINT:index&gt;</code> | 设置动作（index） |
| 96 | <code>acl set action statistic &lt;UINT:index&gt;</code> | 设置动作（index） |
| 97 | <code>acl set action bandwidth-metering &lt;UINT:index&gt;</code> | 设置动作（index） |
| 98 | <code>acl set action police remarking dot1p &lt;UINT:priority&gt;</code> | 设置重标记（priority） |
| 99 | <code>acl set action trap-to-cpu</code> | 设置动作 |
| 100 | <code>acl set action drop</code> | 设置动作 |
| 101 | <code>acl set action copy-to-cpu</code> | 设置动作 |
| 102 | <code>acl set action forward-nop</code> | 设置动作 |
| 103 | <code>acl set action trap-to-slave-cpu</code> | 设置动作 |
| 104 | <code>acl set action copy port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置动作（ports） |
| 105 | <code>acl set action redirect port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置动作（ports） |
| 106 | <code>acl set action mirror port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 设置动作（ports） |
| 107 | <code>acl set action egressmember port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置动作（ports） |
| 108 | <code>acl set action interrupt</code> | 设置动作 |
| 109 | <code>acl set action latch-index</code> | 设置动作 |
| 110 | <code>acl set action classf none</code> | 设置动作 |
| 111 | <code>acl set action classf sid &lt;UINT:sid&gt;</code> | 设置动作（sid） |
| 112 | <code>acl set action classf llid &lt;UINT:llid&gt;</code> | 设置动作（llid） |
| 113 | <code>acl set action classf ext-member ( &lt;PORT_LIST:ext&gt; &#124; all )</code> | 设置动作（ext） |
| 114 | <code>acl set action classf remarking dot1p &lt;UINT:priority&gt;</code> | 设置重标记（priority） |
| 115 | <code>acl set action route nexthop &lt;UINT:index&gt;</code> | 设置动作（index） |
| 116 | <code>acl set action route remarking dot1p &lt;UINT:priority&gt;</code> | 设置重标记（priority） |
| 117 | <code>acl set action none</code> | 设置动作 |
| 118 | <code>acl show action</code> | 显示动作 |
| 119 | <code>acl clear action</code> | 清空动作 |
| 120 | <code>acl show template</code> | 显示模板 |
| 121 | <code>acl clear template</code> | 清空模板 |
| 122 | <code>acl set template ( stag &#124; ctag &#124; ethertype &#124; gem-llid &#124; ipv6-next-header &#124; unknown &#124; range-ip )</code> | 设置IP 范围 |
| 123 | <code>acl set template ( dip &#124; sip &#124; range-length )</code> | 设置帧长范围 |
| 124 | <code>acl set template ( smac &#124; dmac &#124; range-l4port )</code> | 设置L4 端口范围 |
| 125 | <code>acl set template ( sip6 &#124; dip6 &#124; range-vid )</code> | 设置VID 范围 |
| 126 | <code>acl set template ( sip-15-0 &#124; sip-31-16 &#124; dip-15-0 &#124; dip-31-16 &#124; ipv4-protocol )</code> | 设置模板 |
| 127 | <code>acl set template ( sip6-15-0 &#124; sip6-31-16 &#124; dip6-15-0 &#124; dip6-31-16 )</code> | 设置模板 |
| 128 | <code>acl set template ( sip-inner &#124; dip-inner &#124; ip-proto-inner &#124; frame-type-tags )</code> | 设置模板 |
| 129 | <code>acl set template ( tcp-sport &#124; tcp-dport )</code> | 设置模板 |
| 130 | <code>acl set template ( udp-sport &#124; udp-dport )</code> | 设置模板 |
| 131 | <code>acl set template ( sip6-47-32 &#124; sip6-63-48 &#124; dip6-47-32 &#124; dip6-63-48 )</code> | 设置模板 |
| 132 | <code>acl set template ( sip6-79-64 &#124; sip6-95-80 &#124; sip6-111-96 &#124; sip6-127-112 )</code> | 设置模板 |
| 133 | <code>acl set template ( dip6-79-64 &#124; dip6-95-80 &#124; dip6-111-96 &#124; dip6-127-112 )</code> | 设置模板 |
| 134 | <code>acl set template ( smac-15-0 &#124; smac-31-16 &#124; smac-47-32 &#124; dmac-15-0 &#124; dmac-31-16 &#124; dmac-47-32 )</code> | 设置模板 |
| 135 | <code>acl set template user-field &lt;UINT:index&gt;</code> | 设置模板（index） |
| 136 | <code>acl set template ( field-valid &#124; ext-pmask )</code> | 设置模板 |
| 137 | <code>acl add template entry &lt;UINT:index&gt;</code> | 添加模板（index） |
| 138 | <code>acl del template entry &lt;UINT:index&gt;</code> | 删除模板（index） |
| 139 | <code>acl get template entry &lt;UINT:index&gt;</code> | 查询模板（index） |
| 140 | <code>acl set mode ( 64-entries &#124; 128-entries )</code> | 设置模式 |
| 141 | <code>acl get mode</code> | 查询模式 |
| 142 | <code>field-selector set index &lt;UINT:index&gt; format ( inner-ipv4-header &#124; inner-ipv6-header &#124; inner-ip-payload ) offset &lt;UINT:offset&gt;</code> | 设置格式（index、offset） |
| 143 | <code>field-selector set index &lt;UINT:index&gt; format ( outer-ipv4-header &#124; outer-ipv6-header &#124; outer-ip-payload ) offset &lt;UINT:offset&gt;</code> | 设置格式（index、offset） |
| 144 | <code>field-selector set index &lt;UINT:index&gt; format ( default &#124; raw &#124; llc &#124; pppoe &#124; arp &#124; ipv4-header &#124; ipv6-header &#124; ip-payload &#124; l4-payload ) offset &lt;UINT:offset&gt;</code> | 设置格式（index、offset） |
| 145 | <code>field-selector get index &lt;UINT:index&gt;</code> | 查询配置（index） |
| 146 | <code>acl get reason</code> | 查询配置 |
| 147 | <code>acl get reason ( all &#124; cvlan &#124; svlan &#124; priority &#124; policing &#124; forward &#124; extend &#124; route )</code> | 查询SVLAN |
| 148 | <code>acl set meter-mode ( policing-only &#124; bandwidth-occupy )</code> | 设置模式 |
| 149 | <code>acl get meter-mode</code> | 查询模式 |
| 150 | <code>acl get entry valid</code> | 查询表项 |
| 151 | <code>acl dump debug counter</code> | 导出配置 |

示例：

```
acl init
acl set rule dmac data 00:11:22:33:44:55 mask ff:ff:ff:ff:ff:00
acl set action drop
acl set port 1 state enable
```

## classf（108 条）

分类器：按 VLAN/优先级/以太类型/协议位做流分类，并给出上行/下行动作（改 VID、改优先级、丢弃、上送）。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>classf show</code> | 显示配置 |
| 2 | <code>classf clear</code> | 清空配置 |
| 3 | <code>classf init</code> | 初始化配置 |
| 4 | <code>classf add entry &lt;UINT:index&gt;</code> | 添加表项（index） |
| 5 | <code>classf del entry &lt;UINT:index&gt;</code> | 删除表项（index） |
| 6 | <code>classf del entry all</code> | 删除表项 |
| 7 | <code>classf get entry &lt;UINT:index&gt;</code> | 查询表项（index） |
| 8 | <code>classf get entry valid</code> | 查询表项 |
| 9 | <code>classf set rule direction ( upstream &#124; downstream )</code> | 设置规则 |
| 10 | <code>classf set rule tos-sid data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 11 | <code>classf set rule tag-vid data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 12 | <code>classf set rule tag-priority data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 13 | <code>classf set rule internal-priority data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 14 | <code>classf set rule svlan-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 15 | <code>classf set rule cvlan-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 16 | <code>classf set rule uni data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 17 | <code>classf set rule ether-type data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 18 | <code>classf set rule hit-acl data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 19 | <code>classf set rule inner-vlan data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 20 | <code>classf set rule range-l4port data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置L4 端口范围（data、mask） |
| 21 | <code>classf set rule range-ip data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置IP 范围（data、mask） |
| 22 | <code>classf set rule wan-if data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 23 | <code>classf set rule ipmc-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 24 | <code>classf set rule ip6mc-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 25 | <code>classf set rule ipmc-ip6mc-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 26 | <code>classf set rule igmp-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 27 | <code>classf set rule mld-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 28 | <code>classf set rule igmp-mld-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 29 | <code>classf set rule dei-cfi data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 30 | <code>classf set rule pppoe-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 31 | <code>classf set rule ipv4-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 32 | <code>classf set rule ipv6-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 33 | <code>classf set rule intVidTagIf-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 34 | <code>classf set rule hit-cf-acl data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 35 | <code>classf set rule stpid-sel data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | 设置规则（data、mask） |
| 36 | <code>classf set rule template entry &lt;UINT:entry&gt;</code> | 设置模板（entry） |
| 37 | <code>classf set operation entry &lt;UINT:index&gt; ( upstream &#124; downstream ) ( hit &#124; not )</code> | 设置表项（index） |
| 38 | <code>classf set upstream-action svlan-act ( nop &#124; vs-tpid &#124; c-tpid &#124; del &#124; transparent &#124; stag-tpid &#124; act-disable &#124; vs-tpid2 )</code> | 设置动作 |
| 39 | <code>classf set upstream-action cvlan-act ( nop &#124; c-tag &#124; c2s &#124; del &#124; transparent &#124; act-disable )</code> | 设置动作 |
| 40 | <code>classf set upstream-action svlan-id-act assign &lt;UINT:vid&gt;</code> | 设置动作（vid） |
| 41 | <code>classf set upstream-action svlan-id-act ( copy-outer &#124; copy-inner ) { &lt;UINT:vid&gt; }</code> | 设置动作（vid） |
| 42 | <code>classf set upstream-action svlan-id-act nop</code> | 设置动作 |
| 43 | <code>classf set upstream-action svlan-priority-act assign &lt;UINT:priority&gt;</code> | 设置动作（priority） |
| 44 | <code>classf set upstream-action svlan-priority-act ( copy-outer &#124; copy-inner &#124; internal-priority &#124; dscp-priority ) { &lt;UINT:priority&gt; }</code> | 设置动作（priority） |
| 45 | <code>classf set upstream-action svlan-priority-act nop</code> | 设置动作 |
| 46 | <code>classf set upstream-action cvlan-id-act assign &lt;UINT:vid&gt;</code> | 设置动作（vid） |
| 47 | <code>classf set upstream-action cvlan-id-act ( copy-outer &#124; copy-inner &#124; internal-vid ) { &lt;UINT:vid&gt; }</code> | 设置动作（vid） |
| 48 | <code>classf set upstream-action cvlan-id-act nop</code> | 设置动作 |
| 49 | <code>classf set upstream-action cvlan-priority-act assign &lt;UINT:priority&gt;</code> | 设置动作（priority） |
| 50 | <code>classf set upstream-action cvlan-priority-act ( copy-outer &#124; copy-inner &#124; internal-priority &#124; dscp-priority ) { &lt;UINT:priority&gt; }</code> | 设置动作（priority） |
| 51 | <code>classf set upstream-action cvlan-priority-act nop</code> | 设置动作 |
| 52 | <code>classf set upstream-action sid-act ( sid &#124; qid ) &lt;UINT:id&gt;</code> | 设置动作（id） |
| 53 | <code>classf set upstream-action sid-act ( nop &#124; act-disable )</code> | 设置动作 |
| 54 | <code>classf set upstream-action priority-act ( follow-swcore &#124; act-disable )</code> | 设置动作 |
| 55 | <code>classf set upstream-action priority-act assign &lt;UINT:priority&gt;</code> | 设置动作（priority） |
| 56 | <code>classf set upstream-action remark-dscp ( enable &#124; disable &#124; act-disable )</code> | 设置动作 |
| 57 | <code>classf set upstream-action remark-dscp &lt;UINT:dscp&gt;</code> | 设置动作（dscp） |
| 58 | <code>classf set upstream-action drop  ( enable &#124; disable &#124; act-disable )</code> | 设置动作 |
| 59 | <code>classf set upstream-action ( trap &#124; drop-pon )</code> | 设置动作 |
| 60 | <code>classf set upstream-action statistic &lt;UINT:index&gt;</code> | 设置动作（index） |
| 61 | <code>classf set downstream-action svlan-act ( nop &#124; vs-tpid &#124; c-tpid &#124; del &#124; transparent &#124; sp2c &#124; stag-tpid &#124; act-disable &#124; vs-tpid2 )</code> | 设置动作 |
| 62 | <code>classf set downstream-action svlan-id-act assign &lt;UINT:vid&gt;</code> | 设置动作（vid） |
| 63 | <code>classf set downstream-action svlan-id-act ( copy-outer &#124; copy-inner ) { &lt;UINT:vid&gt; }</code> | 设置动作（vid） |
| 64 | <code>classf set downstream-action svlan-id-act ( sp2c &#124; nop )</code> | 设置动作 |
| 65 | <code>classf set downstream-action svlan-priority-act assign &lt;UINT:priority&gt;</code> | 设置动作（priority） |
| 66 | <code>classf set downstream-action svlan-priority-act ( copy-outer &#124; copy-inner &#124; internal-priority &#124; dscp-priority ) { &lt;UINT:priority&gt; }</code> | 设置动作（priority） |
| 67 | <code>classf set downstream-action svlan-priority-act ( sp2c &#124; nop )</code> | 设置动作 |
| 68 | <code>classf set downstream-action cvlan-act ( nop &#124; c-tag &#124; sp2c &#124; del &#124; transparent &#124; act-disable )</code> | 设置动作 |
| 69 | <code>classf set downstream-action cvlan-id-act ( copy-outer &#124; copy-inner &#124; lookup-table )  { &lt;UINT:vid&gt; }</code> | 设置动作（vid） |
| 70 | <code>classf set downstream-action cvlan-id-act ( nop &#124; sp2c )</code> | 设置动作 |
| 71 | <code>classf set downstream-action cvlan-id-act assign &lt;UINT:cvid&gt;</code> | 设置动作（cvid） |
| 72 | <code>classf set downstream-action cvlan-priority-act ( copy-outer &#124; copy-inner &#124; internal-priority &#124; dscp-priority ) { &lt;UINT:priority&gt; }</code> | 设置动作（priority） |
| 73 | <code>classf set downstream-action cvlan-priority-act ( nop &#124; sp2c )</code> | 设置动作 |
| 74 | <code>classf set downstream-action cvlan-priority-act assign &lt;UINT:priority&gt;</code> | 设置动作（priority） |
| 75 | <code>classf set downstream-action priority-act ( follow-swcore &#124; act-disable )</code> | 设置动作 |
| 76 | <code>classf set downstream-action priority-act assign &lt;UINT:priority&gt;</code> | 设置动作（priority） |
| 77 | <code>classf set downstream-action uni-forward-act ( flood &#124; forced ) port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置动作（ports） |
| 78 | <code>classf set downstream-action uni-forward-act ( nop &#124; trap &#124; act-disable )</code> | 设置动作 |
| 79 | <code>classf set downstream-action remark-dscp ( enable &#124; disable &#124; act-disable )</code> | 设置动作 |
| 80 | <code>classf set downstream-action remark-dscp &lt;UINT:dscp&gt;</code> | 设置动作（dscp） |
| 81 | <code>classf set upstream-unmatch-act ( drop &#124; permit &#124; permit-without-pon )</code> | 设置未匹配动作 |
| 82 | <code>classf get upstream-unmatch-act</code> | 查询未匹配动作 |
| 83 | <code>classf set downstream-unmatch-act ( drop &#124; permit )</code> | 设置未匹配动作 |
| 84 | <code>classf get downstream-unmatch-act</code> | 查询未匹配动作 |
| 85 | <code>classf set remarking dscp priority &lt;UINT:priority&gt; dscp &lt;UINT:dscp&gt;</code> | 设置重标记（priority、dscp） |
| 86 | <code>classf get remarking dscp</code> | 查询重标记 |
| 87 | <code>classf set cf-sel-port ( pon &#124; rg ) ( enable &#124; disable )</code> | 设置分类器选择端口（开关） |
| 88 | <code>classf set cf-sel-port port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( enable &#124; disable )</code> | 设置分类器选择端口（开关）（ports） |
| 89 | <code>classf get cf-sel-port</code> | 查询分类器选择端口 |
| 90 | <code>classf get range-ip entry &lt;UINT:index&gt;</code> | 查询IP 范围（index） |
| 91 | <code>classf set range-ip entry &lt;UINT:index&gt; type ( sip &#124; dip )</code> | 设置IP 范围（index） |
| 92 | <code>classf set range-ip entry &lt;UINT:index&gt; low-bound &lt;IPV4ADDR:low_bound_ip&gt; up-bound &lt;IPV4ADDR:up_bound_ip&gt;</code> | 设置IP 范围（index、low_bound_ip、up_bound_ip） |
| 93 | <code>classf get range-l4port entry &lt;UINT:index&gt;</code> | 查询L4 端口范围（index） |
| 94 | <code>classf set range-l4port entry &lt;UINT:index&gt; type ( src-port &#124; dst-port )</code> | 设置L4 端口范围（index） |
| 95 | <code>classf set range-l4port entry &lt;UINT:index&gt; low-bound &lt;UINT:l4lport&gt; up-bound &lt;UINT:l4uport&gt;</code> | 设置L4 端口范围（index、l4lport、l4uport） |
| 96 | <code>classf set permit-sel-range ( 0to511 &#124; 64to511 )</code> | 设置许可选择范围 |
| 97 | <code>classf get permit-sel-range</code> | 查询许可选择范围 |
| 98 | <code>classf set us-1p-remark-prior ( cf &#124; acl )</code> | 设置上行 1p 重标记优先级 |
| 99 | <code>classf get us-1p-remark-prior</code> | 查询上行 1p 重标记优先级 |
| 100 | <code>classf set template-pattern0 ( us &#124; ds ) &lt;UINT:index&gt; vid-cfg ( ingress-cvid &#124; ingress-outer-vid &#124; internal-cvid ) pri-cfg ( ingress-cpri &#124; internal-pri &#124; remark-cpri )</code> | 设置模板（index） |
| 101 | <code>classf get template-pattern0 ( us &#124; ds ) &lt;UINT:index&gt;</code> | 查询模板（index） |
| 102 | <code>classf set num-pattern1 &lt;UINT:num&gt;</code> | 设置模式 1 数量（num） |
| 103 | <code>classf get num-pattern1</code> | 查询模式 1 数量 |
| 104 | <code>classf set default-wan-if l2 &lt;UINT:l2wan&gt;</code> | 设置默认 WAN 接口（l2wan） |
| 105 | <code>classf set default-wan-if mcast &lt;UINT:mcastwan&gt;</code> | 设置默认 WAN 接口（mcastwan） |
| 106 | <code>classf get default-wan-if</code> | 查询默认 WAN 接口 |
| 107 | <code>classf set trap-pri &lt;UINT:pri&gt;</code> | 设置上送优先级（pri） |
| 108 | <code>classf get trap-pri</code> | 查询上送优先级 |

示例：

```
classf init
classf set rule tag-vid data 100 mask fff
classf set upstream-action drop enable
```

## qos（49 条）

QoS：优先级选择器、优先级到队列映射、调度算法（strict/wfq/wrr）、权重、DSCP/802.1p 重标记。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>qos init</code> | 初始化配置 |
| 2 | <code>qos get priority-selector group-id &lt;UINT:index&gt;</code> | 查询优先级选择器（index） |
| 3 | <code>qos set priority-selector group-id &lt;UINT:index&gt; port &lt;UINT:weight&gt;</code> | 设置优先级选择器（index、weight） |
| 4 | <code>qos set priority-selector group-id &lt;UINT:index&gt; dot1q &lt;UINT:weight&gt;</code> | 设置优先级选择器（index、weight） |
| 5 | <code>qos set priority-selector group-id &lt;UINT:index&gt; dscp &lt;UINT:weight&gt;</code> | 设置优先级选择器（index、weight） |
| 6 | <code>qos set priority-selector group-id &lt;UINT:index&gt; acl &lt;UINT:weight&gt;</code> | 设置优先级选择器（index、weight） |
| 7 | <code>qos set priority-selector group-id &lt;UINT:index&gt; lookup-table &lt;UINT:weight&gt;</code> | 设置优先级选择器（index、weight） |
| 8 | <code>qos set priority-selector group-id &lt;UINT:index&gt; smac &lt;UINT:weight&gt;</code> | 设置优先级选择器（index、weight） |
| 9 | <code>qos set priority-selector group-id &lt;UINT:index&gt; svlan &lt;UINT:weight&gt;</code> | 设置优先级选择器（index、weight） |
| 10 | <code>qos set priority-selector group-id &lt;UINT:index&gt; vlan &lt;UINT:weight&gt;</code> | 设置优先级选择器（index、weight） |
| 11 | <code>qos set priority-selector group-id &lt;UINT:index&gt; l4 &lt;UINT:weight&gt;</code> | 设置优先级选择器（index、weight） |
| 12 | <code>qos set priority-selector port ( &lt;PORT_LIST:ports&gt; &#124; all ) group-id &lt;UINT:index&gt;</code> | 设置优先级选择器（ports、index） |
| 13 | <code>qos get priority-selector port ( &lt;PORT_LIST:ports&gt; &#124; all ) group-id</code> | 查询优先级选择器（ports） |
| 14 | <code>qos get priority-to-queue port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询优先级到队列映射（ports） |
| 15 | <code>qos set priority-to-queue port ( &lt;PORT_LIST:ports&gt; &#124; all ) table &lt;UINT:index&gt;</code> | 设置优先级到队列映射（ports、index） |
| 16 | <code>qos get priority-to-queue</code> | 查询优先级到队列映射 |
| 17 | <code>qos get priority-to-queue table &lt;UINT:index&gt;</code> | 查询优先级到队列映射（index） |
| 18 | <code>qos set priority-to-queue table &lt;UINT:index&gt; priority &lt;MASK_LIST:priority&gt; queue-id &lt;UINT:qid&gt;</code> | 设置优先级到队列映射（index、priority、qid） |
| 19 | <code>qos get remarking port ( &lt;PORT_LIST:ports&gt; &#124; all ) dscp source</code> | 查询重标记（ports） |
| 20 | <code>qos set remarking port ( &lt;PORT_LIST:ports&gt; &#124; all ) dscp source ( internal-priority &#124; user-priority &#124; dscp )</code> | 设置重标记（ports） |
| 21 | <code>qos get remarking dscp ( inter-priority &#124; original-dscp )</code> | 查询重标记 |
| 22 | <code>qos set remarking dscp inter-priority &lt;UINT:priority&gt; remarking-dscp &lt;UINT:dscp&gt;</code> | 设置重标记（priority、dscp） |
| 23 | <code>qos set remarking dscp original-dscp &lt;MASK_LIST:original_dscp&gt; remarking-dscp &lt;UINT:remarking_dscp&gt;</code> | 设置重标记（original_dscp、remarking_dscp） |
| 24 | <code>qos get remapping dot1p</code> | 查询重映射 |
| 25 | <code>qos set remapping dot1p dot1p-priority &lt;UINT:dot1p_priority&gt; internal-priority &lt;UINT:internal_priority&gt;</code> | 设置重映射（dot1p_priority、internal_priority） |
| 26 | <code>qos get remapping dscp</code> | 查询重映射 |
| 27 | <code>qos set remapping dscp dscp &lt;MASK_LIST:dscp&gt; internal-priority &lt;UINT:priority&gt;</code> | 设置重映射（dscp、priority） |
| 28 | <code>qos get avb remapping</code> | 查询重映射 |
| 29 | <code>qos get avb remapping internal-priority &lt;UINT:priority&gt;</code> | 查询重映射（priority） |
| 30 | <code>qos set avb remapping internal-priority &lt;UINT:priority&gt; user-priority &lt;UINT:user_priority&gt;</code> | 设置重映射（priority、user_priority） |
| 31 | <code>qos get avb remapping port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询重映射（ports） |
| 32 | <code>qos set avb remapping port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | 设置重映射（开关）（ports） |
| 33 | <code>qos get remapping forward-to-cpu</code> | 查询重映射 |
| 34 | <code>qos get remapping forward-to-cpu internal-priority &lt;UINT:priority&gt;</code> | 查询重映射（priority） |
| 35 | <code>qos set remapping forward-to-cpu internal-priority &lt;UINT:priority&gt; remapping-priority &lt;UINT:remapping_priority&gt;</code> | 设置重映射（priority、remapping_priority） |
| 36 | <code>qos get remapping port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询重映射（ports） |
| 37 | <code>qos set remapping port ( &lt;PORT_LIST:ports&gt; &#124; all ) internal-priority &lt;UINT:priority&gt;</code> | 设置重映射（ports、priority） |
| 38 | <code>qos get remarking ( dot1p &#124; dscp ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询重标记（ports） |
| 39 | <code>qos set remarking ( dot1p &#124; dscp ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置重标记（开关）（ports） |
| 40 | <code>qos get remarking dot1p</code> | 查询重标记 |
| 41 | <code>qos set remarking dot1p user-priority &lt;UINT:priority&gt; dot1p-priority &lt;UINT:dot1p_priority&gt;</code> | 设置重标记（priority、dot1p_priority） |
| 42 | <code>qos get scheduling algorithm port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id &lt;UINT:qid&gt;</code> | 查询调度（ports、qid） |
| 43 | <code>qos set scheduling algorithm port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id &lt;UINT:qid&gt; ( strict &#124; wfq )</code> | 设置调度（ports、qid） |
| 44 | <code>qos get scheduling queue-weight port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id &lt;UINT:qid&gt;</code> | 查询调度（ports、qid） |
| 45 | <code>qos set scheduling queue-weight port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id &lt;UINT:qid&gt; weight &lt;UINT:weight&gt;</code> | 设置调度（ports、qid、weight） |
| 46 | <code>qos set scheduling type ( wrr &#124; wfq )</code> | 设置调度 |
| 47 | <code>qos get scheduling type</code> | 查询调度 |
| 48 | <code>qos get remarking port ( &lt;PORT_LIST:ports&gt; &#124; all ) dot1p source</code> | 查询重标记（ports） |
| 49 | <code>qos set remarking port ( &lt;PORT_LIST:ports&gt; &#124; all ) dot1p source ( original-ctag-priority &#124; user-priority )</code> | 设置重标记（ports） |

示例：

```
qos init
qos get priority-to-queue port 1
qos set scheduling algorithm port 1 queue-id 0 strict
```

## meter（16 条）

计量器：令牌桶参数（CIR/CBS/EBS）与着色动作，供 ACL/QoS 引用。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>meter init</code> | 初始化配置 |
| 2 | <code>meter get entry &lt;MASK_LIST:index&gt;</code> | 查询表项（index） |
| 3 | <code>meter get entry &lt;MASK_LIST:index&gt; burst-size</code> | 查询表项（index） |
| 4 | <code>meter set entry &lt;MASK_LIST:index&gt; burst-size &lt;UINT:size&gt;</code> | 设置表项（index、size） |
| 5 | <code>meter get entry &lt;MASK_LIST:index&gt; ifg</code> | 查询表项（index） |
| 6 | <code>meter set entry &lt;MASK_LIST:index&gt; ifg ( exclude &#124; include )</code> | 设置表项（index） |
| 7 | <code>meter get entry &lt;MASK_LIST:index&gt; meter-exceed</code> | 查询表项（index） |
| 8 | <code>meter reset entry &lt;MASK_LIST:index&gt; meter-exceed</code> | 重置表项（index） |
| 9 | <code>meter get tick-token</code> | 查询配置 |
| 10 | <code>meter set tick-token tick-period &lt;UINT:period&gt; token &lt;UINT:token&gt;</code> | 设置配置（period、token） |
| 11 | <code>meter get pon-tick-token</code> | 查询PON |
| 12 | <code>meter set pon-tick-token tick-period &lt;UINT:period&gt; token &lt;UINT:token&gt;</code> | 设置PON（period、token） |
| 13 | <code>meter get entry &lt;MASK_LIST:index&gt; rate</code> | 查询表项（index） |
| 14 | <code>meter set entry &lt;MASK_LIST:index&gt; rate &lt;UINT:rate&gt;</code> | 设置表项（index、rate） |
| 15 | <code>meter get entry &lt;MASK_LIST:index&gt; meter-mode</code> | 查询表项（index） |
| 16 | <code>meter set entry &lt;MASK_LIST:index&gt; meter-mode ( bit-rate &#124; packet-rate )</code> | 设置表项（index） |

示例：

```
meter init
meter get entry 0
```

## bandwidth（26 条）

带宽：端口/队列级限速、入向流控、IFG 计入方式、主机级带宽表。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>bandwidth init</code> | 初始化配置 |
| 2 | <code>bandwidth get egress ifg</code> | 查询出方向 |
| 3 | <code>bandwidth set egress ifg ( exclude &#124; include )</code> | 设置出方向 |
| 4 | <code>bandwidth get egress ifg port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询出方向（ports） |
| 5 | <code>bandwidth set egress ifg port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( exclude &#124; include )</code> | 设置出方向（ports） |
| 6 | <code>bandwidth get egress port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询出方向（ports） |
| 7 | <code>bandwidth get egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all )</code> | 查询出方向（ports、qid） |
| 8 | <code>bandwidth set egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id &lt;UINT:qid&gt; apr-index &lt;UINT:index&gt;</code> | 设置出方向（ports、qid、index） |
| 9 | <code>bandwidth set egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id &lt;UINT:qid&gt; share-bandwidth state ( disable &#124; enable )</code> | 设置出方向（开关）（ports、qid） |
| 10 | <code>bandwidth set egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) rate &lt;UINT:rate&gt;</code> | 设置出方向（ports、rate） |
| 11 | <code>bandwidth get ingress bypass-packet state</code> | 查询入方向 |
| 12 | <code>bandwidth set ingress bypass-packet state ( disable &#124; enable )</code> | 设置入方向（开关） |
| 13 | <code>bandwidth get ingress flow-control port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询流控（ports） |
| 14 | <code>bandwidth set ingress flow-control port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置流控（开关）（ports） |
| 15 | <code>bandwidth get ingress ifg port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询入方向（ports） |
| 16 | <code>bandwidth set ingress ifg port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( exclude &#124; include )</code> | 设置入方向（ports） |
| 17 | <code>bandwidth get ingress port ( &lt;PORT_LIST:ports&gt; &#124; all ) rate</code> | 查询入方向（ports） |
| 18 | <code>bandwidth set ingress port ( &lt;PORT_LIST:ports&gt; &#124; all ) rate &lt;UINT:rate&gt;</code> | 设置入方向（ports、rate） |
| 19 | <code>bandwidth get host entry &lt;UINT:index&gt; ( ingress &#124; egress ) state</code> | 查询表项（index） |
| 20 | <code>bandwidth set host entry &lt;UINT:index&gt; ( ingress &#124; egress ) state ( disable &#124; enable )</code> | 设置表项（开关）（index） |
| 21 | <code>bandwidth get host entry &lt;UINT:index&gt; mac-address</code> | 查询MAC 地址（index） |
| 22 | <code>bandwidth set host entry &lt;UINT:index&gt; mac-address &lt;MACADDR:mac&gt;</code> | 设置MAC 地址（index、mac） |
| 23 | <code>bandwidth get host entry &lt;UINT:index&gt; meter-index</code> | 查询表项（index） |
| 24 | <code>bandwidth set host entry &lt;UINT:index&gt; meter-index &lt;UINT:meter_index&gt;</code> | 设置表项（index、meter_index） |
| 25 | <code>bandwidth get host entry &lt;UINT:index&gt; ( ingress &#124; egress ) meter-index</code> | 查询表项（index） |
| 26 | <code>bandwidth set host entry &lt;UINT:index&gt; ( ingress &#124; egress ) meter-index &lt;UINT:meter_index&gt;</code> | 设置表项（index、meter_index） |

示例：

```
bandwidth set ingress port 1 rate 100000   # 入向 100Mbps（单位见正文）
bandwidth get egress port all
```

## flowctrl（94 条）

流控：端口 pause 帧、水线、丢包策略与拥塞管理。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>flowctrl dump threshold ( switch &#124; pon &#124; swpbo )</code> | 导出交换机全局 |
| 2 | <code>flowctrl dump used-page ( switch &#124; pon )</code> | 导出交换机全局 |
| 3 | <code>flowctrl dump used-page</code> | 导出配置 |
| 4 | <code>flowctrl set type ( ingress &#124; egress )</code> | 设置入方向 |
| 5 | <code>flowctrl get type</code> | 查询配置 |
| 6 | <code>flowctrl set drop-all threshold &lt;UINT:threshold&gt;</code> | 设置配置（threshold） |
| 7 | <code>flowctrl get drop-all threshold</code> | 查询配置 |
| 8 | <code>flowctrl set pause-all threshold &lt;UINT:threshold&gt;</code> | 设置配置（threshold） |
| 9 | <code>flowctrl get pause-all threshold</code> | 查询配置 |
| 10 | <code>flowctrl set ingress system ( flowctrl-threshold &#124; drop-threshold ) ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold &lt;UINT:threshold&gt;</code> | 设置流控（threshold） |
| 11 | <code>flowctrl get ingress system (  flowctrl-threshold &#124; drop-threshold ) ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold</code> | 查询流控 |
| 12 | <code>flowctrl set ingress port ( flowctrl-threshold &#124; drop-threshold ) ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold &lt;UINT:threshold&gt;</code> | 设置流控（threshold） |
| 13 | <code>flowctrl get ingress port ( flowctrl-threshold &#124; drop-threshold ) ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold</code> | 查询流控 |
| 14 | <code>flowctrl set ingress egress-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) threshold &lt;UINT:threshold&gt;</code> | 设置入方向（ports、threshold） |
| 15 | <code>flowctrl get ingress egress-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) threshold</code> | 查询入方向（ports） |
| 16 | <code>flowctrl set ingress egress-drop queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) threshold &lt;UINT:threshold&gt;</code> | 设置入方向（qid、threshold） |
| 17 | <code>flowctrl get ingress egress-drop queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) threshold</code> | 查询入方向（qid） |
| 18 | <code>flowctrl set ingress egress-drop ( port-gap &#124; queue-gap ) threshold &lt;UINT:threshold&gt;</code> | 设置入方向（threshold） |
| 19 | <code>flowctrl get ingress egress-drop ( port-gap &#124; queue-gap ) threshold</code> | 查询入方向 |
| 20 | <code>flowctrl set ingress egress-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) drop ( enable &#124; disable )</code> | 设置入方向（开关）（ports、qid） |
| 21 | <code>flowctrl get ingress egress-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) drop</code> | 查询入方向（ports、qid） |
| 22 | <code>flowctrl set ingress pon system ( high-off &#124; high-on &#124; low-off &#124; low-on &#124; drop-high-off &#124; drop-high-on &#124; drop-low-off &#124; drop-low-on ) threshold &lt;UINT:threshold&gt;</code> | 设置入方向（threshold） |
| 23 | <code>flowctrl get ingress pon system ( high-off &#124; high-on &#124; low-off &#124; low-on &#124; drop-high-off &#124; drop-high-on &#124; drop-low-off &#124; drop-low-on ) threshold</code> | 查询入方向 |
| 24 | <code>flowctrl set ingress pon port ( high-off &#124; high-on &#124; low-off &#124; low-on &#124; drop-high-off &#124; drop-high-on &#124; drop-low-off &#124; drop-low-on ) threshold &lt;UINT:threshold&gt;</code> | 设置入方向（threshold） |
| 25 | <code>flowctrl get ingress pon port ( high-off &#124; high-on &#124; low-off &#124; low-on &#124; drop-high-off &#124; drop-high-on &#124; drop-low-off &#124; drop-low-on ) threshold</code> | 查询入方向 |
| 26 | <code>flowctrl set ingress pon sid &lt;UINT:sid&gt; state ( enable &#124; disable )</code> | 设置入方向（开关）（sid） |
| 27 | <code>flowctrl get ingress pon sid &lt;UINT:sid&gt; state</code> | 查询入方向（sid） |
| 28 | <code>flowctrl set max-page-clear</code> | 设置配置 |
| 29 | <code>flowctrl set max-page-clear switch</code> | 设置交换机全局 |
| 30 | <code>flowctrl set max-page-clear egress-port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 设置出方向（ports） |
| 31 | <code>flowctrl set total-pktcnt-clear</code> | 设置配置 |
| 32 | <code>flowctrl set max-page-clear used-page</code> | 设置配置 |
| 33 | <code>flowctrl set max-page-clear egress-queue port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all )</code> | 设置出方向（ports、qid） |
| 34 | <code>flowctrl get used-page-cnt ( ingress &#124; egress ) port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo )</code> | 查询入方向（ports） |
| 35 | <code>flowctrl get used-page-cnt egress-queue port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all )</code> | 查询出方向（ports、qid） |
| 36 | <code>flowctrl get total-page-cnt</code> | 查询配置 |
| 37 | <code>flowctrl get used-page-cnt ( total &#124; public &#124; public-off &#124; public-jumbo )</code> | 查询配置 |
| 38 | <code>flowctrl get used-page-cnt packet ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 39 | <code>flowctrl get used-page-cnt pon queue-id ( &lt;MASK_LIST:qid&gt; &#124; all )</code> | 查询队列（qid） |
| 40 | <code>flowctrl set max-page-clear pon queue-id &lt;UINT:qid&gt;</code> | 设置队列（qid） |
| 41 | <code>flowctrl set prefetch threshold &lt;UINT:threshold&gt;</code> | 设置配置（threshold） |
| 42 | <code>flowctrl get prefetch threshold</code> | 查询配置 |
| 43 | <code>flowctrl set jumbo state ( enable &#124; disable )</code> | 设置配置（开关） |
| 44 | <code>flowctrl get jumbo state</code> | 查询配置 |
| 45 | <code>flowctrl set jumbo size ( 3k &#124; 4k &#124; 6k &#124; max )</code> | 设置配置 |
| 46 | <code>flowctrl get jumbo size</code> | 查询配置 |
| 47 | <code>flowctrl set ingress jumbo-global ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold &lt;UINT:threshold&gt;</code> | 设置入方向（threshold） |
| 48 | <code>flowctrl get ingress jumbo-global ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold</code> | 查询入方向 |
| 49 | <code>flowctrl set ingress jumbo-port ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold &lt;UINT:threshold&gt;</code> | 设置入方向（threshold） |
| 50 | <code>flowctrl get ingress jumbo-port ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold</code> | 查询入方向 |
| 51 | <code>flowctrl set low-queue threshold &lt;UINT:threshold&gt;</code> | 设置配置（threshold） |
| 52 | <code>flowctrl get low-queue threshold</code> | 查询配置 |
| 53 | <code>flowctrl set egress system ( flowctrl-threshold &#124; drop-threshold ) ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold &lt;UINT:threshold&gt;</code> | 设置流控（threshold） |
| 54 | <code>flowctrl get egress system ( flowctrl-threshold &#124; drop-threshold ) ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold</code> | 查询流控 |
| 55 | <code>flowctrl set egress queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) threshold &lt;UINT:threshold&gt;</code> | 设置出方向（qid、threshold） |
| 56 | <code>flowctrl get egress queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) threshold</code> | 查询出方向（qid） |
| 57 | <code>flowctrl set egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) threshold &lt;UINT:threshold&gt;</code> | 设置出方向（ports、threshold） |
| 58 | <code>flowctrl get egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) threshold</code> | 查询出方向（ports） |
| 59 | <code>flowctrl set egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) queue-drop state ( enable &#124; disable )</code> | 设置出方向（开关）（ports、qid） |
| 60 | <code>flowctrl get egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) queue-drop state</code> | 查询出方向（ports、qid） |
| 61 | <code>flowctrl set egress port-gap-threshold &lt;UINT:threshold&gt;</code> | 设置出方向（threshold） |
| 62 | <code>flowctrl get egress port-gap-threshold</code> | 查询出方向 |
| 63 | <code>flowctrl set egress queue-gap-threshold &lt;UINT:threshold&gt;</code> | 设置出方向（threshold） |
| 64 | <code>flowctrl get egress queue-gap-threshold</code> | 查询出方向 |
| 65 | <code>flowctrl set high-queue port ( &lt;PORT_LIST:port&gt; &#124; all ) queue-mask ( &lt;PORT_LIST:queue&gt; &#124; all )</code> | 设置端口（port、queue） |
| 66 | <code>flowctrl get high-queue port ( &lt;PORT_LIST:port&gt; &#124; all )</code> | 查询端口（port） |
| 67 | <code>flowctrl set patch ( gpon-35m &#124; fiber-35m &#124; 20m )</code> | 设置PON |
| 68 | <code>flowctrl set pon max-page-cnt latch ( enable &#124; disable )</code> | 设置PON（开关） |
| 69 | <code>flowctrl get pon max-page-cnt latch</code> | 查询PON |
| 70 | <code>flowctrl set ingress pon egress-drop queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) threshold-index &lt;UINT:index&gt;</code> | 设置入方向（qid、index） |
| 71 | <code>flowctrl get ingress pon egress-drop queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) threshold-index</code> | 查询入方向（qid） |
| 72 | <code>flowctrl set ingress pon egress-drop queue-threshold-index ( &lt;MASK_LIST:index&gt; &#124; all ) threshold &lt;UINT:threshold&gt;</code> | 设置入方向（index、threshold） |
| 73 | <code>flowctrl get ingress pon egress-drop queue-threshold-index ( &lt;MASK_LIST:idx&gt; &#124; all ) threshold</code> | 查询入方向（idx） |
| 74 | <code>flowctrl set ingress pon egress-drop queue-gap threshold &lt;UINT:threshold&gt;</code> | 设置入方向（threshold） |
| 75 | <code>flowctrl get ingress pon egress-drop queue-gap threshold</code> | 查询入方向 |
| 76 | <code>flowctrl set ingress pon egress-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) drop ( enable &#124; disable )</code> | 设置入方向（开关）（ports、qid） |
| 77 | <code>flowctrl get ingress pon egress-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) drop</code> | 查询入方向（ports、qid） |
| 78 | <code>flowctrl set egress-drop port ( &lt;PORT_LIST:port&gt; &#124; all ) state ( enable &#124; disable )</code> | 设置出方向（开关）（port） |
| 79 | <code>flowctrl set egress-drop ( broadcast &#124; multicast &#124; unknown-unicast ) ( select &#124; not )</code> | 设置出方向 |
| 80 | <code>flowctrl dump egress-drop</code> | 导出出方向 |
| 81 | <code>flowctrl set ingress port ( &lt;PORT_LIST:port&gt; &#124; all ) back-pressure state ( enable &#124; disable )</code> | 设置背压（开关）（port） |
| 82 | <code>flowctrl get ingress port ( &lt;PORT_LIST:port&gt; &#124; all ) back-pressure state</code> | 查询背压（port） |
| 83 | <code>flowctrl set ingress extra-reserve threshold &lt;UINT:threshold&gt;</code> | 设置入方向（threshold） |
| 84 | <code>flowctrl get ingress extra-reserve threshold</code> | 查询入方向 |
| 85 | <code>flowctrl set change-duplex-ctrl state ( enable &#124; disable )</code> | 设置双工切换（开关） |
| 86 | <code>flowctrl get change-duplex-ctrl state</code> | 查询双工切换 |
| 87 | <code>flowctrl set ingress swpbo system ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold &lt;UINT:threshold&gt;</code> | 设置入方向（threshold） |
| 88 | <code>flowctrl get ingress swpbo system ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold</code> | 查询入方向 |
| 89 | <code>flowctrl set ingress swpbo port ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold &lt;UINT:threshold&gt;</code> | 设置入方向（threshold） |
| 90 | <code>flowctrl get ingress swpbo port ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold</code> | 查询入方向 |
| 91 | <code>flowctrl set ingress egress-drop swpbo threshold &lt;UINT:threshold&gt;</code> | 设置入方向（threshold） |
| 92 | <code>flowctrl get ingress egress-drop swpbo threshold</code> | 查询入方向 |
| 93 | <code>flowctrl set ingress port ( &lt;PORT_LIST:port&gt; &#124; all ) fc-drop-ctrl state ( enable &#124; disable )</code> | 设置入方向（开关）（port） |
| 94 | <code>flowctrl get ingress port ( &lt;PORT_LIST:port&gt; &#124; all ) fc-drop-ctrl state</code> | 查询入方向（port） |

## storm_control（11 条）

风暴抑制：广播/组播/未知单播的速率上限与动作。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>storm-control get ( broadcast &#124; multicast &#124; unknown-multicast &#124; unknown-unicast ) alternated</code> | 执行 storm-control get ( broadcast | multicast | unknown-multicast | unknown-unicast ) alternated |
| 2 | <code>storm-control set ( broadcast &#124; multicast &#124; unknown-multicast &#124; unknown-unicast ) alternated ( disabled &#124; arp-storm &#124; dhcp-storm &#124; igmp-mld-storm )</code> | 执行 storm-control set ( broadcast | multicast | unknown-multicast | unknown-unicast ) alternated ( disabled | arp-storm | dhcp-storm | igmp-mld-storm ) |
| 3 | <code>storm-control get ( broadcast &#124; multicast &#124; unknown-multicast &#124; unknown-unicast &#124; arp-storm &#124; dhcp-storm &#124; igmp-mld-storm )</code> | 执行 storm-control get ( broadcast | multicast | unknown-multicast | unknown-unicast | arp-storm | dhcp-storm | igmp-mld-storm ) |
| 4 | <code>storm-control set ( broadcast &#124; multicast &#124; unknown-multicast &#124; unknown-unicast &#124; arp-storm &#124; dhcp-storm &#124; igmp-mld-storm ) state ( disable &#124; enable )</code> | 执行 storm-control set ( broadcast | multicast | unknown-multicast | unknown-unicast | arp-storm | dhcp-storm | igmp-mld-storm ) state ( disable | enable ) |
| 5 | <code>storm-control get ( broadcast &#124; multicast &#124; unknown-multicast &#124; unknown-unicast &#124; arp-storm &#124; dhcp-storm &#124; igmp-mld-storm ) port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 执行 storm-control get ( broadcast | multicast | unknown-multicast | unknown-unicast | arp-storm | dhcp-storm | igmp-mld-storm ) port ( <PORT_LIST:ports> | all ) |
| 6 | <code>storm-control set ( broadcast &#124; multicast &#124; unknown-multicast &#124; unknown-unicast &#124; arp-storm &#124; dhcp-storm &#124; igmp-mld-storm ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 执行 storm-control set ( broadcast | multicast | unknown-multicast | unknown-unicast | arp-storm | dhcp-storm | igmp-mld-storm ) port ( <PORT_LIST:ports> | all ) state ( disable | enable ) |
| 7 | <code>storm-control set ( broadcast &#124; multicast &#124; unknown-multicast &#124; unknown-unicast &#124; arp-storm &#124; dhcp-storm &#124; igmp-mld-storm ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) meter &lt;UINT:index&gt;</code> | 执行 storm-control set ( broadcast | multicast | unknown-multicast | unknown-unicast | arp-storm | dhcp-storm | igmp-mld-storm ) port ( <PORT_LIST:ports> | all ) meter <UINT:index> |
| 8 | <code>storm-control get bypass-packet ( igmp &#124; cdp &#124; csstp ) state</code> | 执行 storm-control get bypass-packet ( igmp | cdp | csstp ) state |
| 9 | <code>storm-control set bypass-packet ( igmp &#124; cdp &#124; csstp ) state ( disable &#124; enable )</code> | 执行 storm-control set bypass-packet ( igmp | cdp | csstp ) state ( disable | enable ) |
| 10 | <code>storm-control get bypass-packet rma &lt;UINT:rma_tail&gt; state</code> | 执行 storm-control get bypass-packet rma <UINT:rma_tail> state |
| 11 | <code>storm-control set bypass-packet rma &lt;UINT:rma_tail&gt; state  ( disable &#124; enable )</code> | 执行 storm-control set bypass-packet rma <UINT:rma_tail> state  ( disable | enable ) |

## mirror（5 条）

端口镜像：把指定端口的进出流量复制到监控口。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>mirror init</code> | 初始化配置 |
| 2 | <code>mirror dump</code> | 导出配置 |
| 3 | <code>mirror set egress-mode ( all-pkt &#124; mirrored-only )</code> | 设置出方向 |
| 4 | <code>mirror get egress-mode</code> | 查询出方向 |
| 5 | <code>mirror set mirroring-port &lt;UINT:port&gt; mirrored-port ( &lt;PORT_LIST:ports&gt; &#124; none ) { rx-mirror } { tx-mirror }</code> | 设置镜像（port、ports） |

示例：

```
mirror set state enable
mirror set source port 1 direction ingress
```

## stp（3 条）

生成树：端口 STP 状态设置（转发/阻塞）。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>stp init</code> | 初始化配置 |
| 2 | <code>stp get stp-table instance &lt;UINT:instance&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询表（instance、ports） |
| 3 | <code>stp set stp-table instance &lt;UINT:instance&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( blocking &#124; disable &#124; forwarding &#124; learning )</code> | 设置表（instance、ports） |

示例：

```
stp set port 1 state forwarding
```

## trunk（15 条）

链路聚合：成员端口与负载均衡方式。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>trunk init</code> | 初始化配置 |
| 2 | <code>trunk dump</code> | 导出配置 |
| 3 | <code>trunk get distribute-algorithm</code> | 查询配置 |
| 4 | <code>trunk set distribute-algorithm { dst-ip } { dst-l4-port } { dst-mac } { src-ip } { src-l4-port } { src-mac } { src-port }</code> | 设置端口 |
| 5 | <code>trunk get queue-empty</code> | 查询配置 |
| 6 | <code>trunk get flow-control state</code> | 查询流控 |
| 7 | <code>trunk set flow-control state ( disable &#124; enable )</code> | 设置流控（开关） |
| 8 | <code>trunk get hash-mapping hash-value all</code> | 查询配置 |
| 9 | <code>trunk set hash-mapping hash-value &lt;UINT:value&gt; port &lt;UINT:port&gt;</code> | 设置端口（value、port） |
| 10 | <code>trunk set member-port ( &lt;PORT_LIST:ports&gt; &#124; none )</code> | 设置端口（ports） |
| 11 | <code>trunk get member-port</code> | 查询端口 |
| 12 | <code>trunk set mode ( dumb &#124; normal )</code> | 设置模式 |
| 13 | <code>trunk get mode</code> | 查询模式 |
| 14 | <code>trunk get traffic-separation flooding state</code> | 查询配置 |
| 15 | <code>trunk set traffic-separation flooding state ( disable &#124; enable )</code> | 设置配置（开关） |

示例：

```
trunk set port 2,3,4 state enable
```

## igmp（18 条）

IGMP/MLD 侦听：组播组成员、快速离开、查询参数。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>igmp get ip-mcast-lookup-mode</code> | 查询IP 组播表项 |
| 2 | <code>igmp set ip-mcast-lookup-mode ( dip-and-sip &#124; dip-only )</code> | 设置IP 组播表项 |
| 3 | <code>igmp set ( igmpv1 &#124; igmpv2 &#124; igmpv3 &#124; mldv1 &#124; mldv2 ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) action ( drop &#124; forward &#124; trap-to-cpu )</code> | 设置动作（ports） |
| 4 | <code>igmp get ( igmpv1 &#124; igmpv2 &#124; igmpv3 &#124; mldv1 &#124; mldv2 ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) action</code> | 查询动作（ports） |
| 5 | <code>igmp set ip-mcast-table index &lt;UINT:index&gt; group-ip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置IP 组播表项（index、dip、ports） |
| 6 | <code>igmp get ip-mcast-table index &lt;UINT:index&gt;</code> | 查询IP 组播表项（index） |
| 7 | <code>igmp set ip-mcast-table group-ip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置IP 组播表项（dip、ports） |
| 8 | <code>igmp set ip-mcast-table group-ip &lt;IPV4ADDR:dip&gt; ext-port-idx &lt;UINT:index&gt;</code> | 设置IP 组播表项（dip、index） |
| 9 | <code>igmp get ip-mcast-table group-ip &lt;IPV4ADDR:dip&gt;</code> | 查询IP 组播表项（dip） |
| 10 | <code>igmp del ip-mcast-table group-ip &lt;IPV4ADDR:dip&gt;</code> | 删除IP 组播表项（dip） |
| 11 | <code>igmp set ip-mcast-sip-table index &lt;UINT:index&gt; sip &lt;IPV4ADDR:dip&gt;</code> | 设置IP 组播表项（index、dip） |
| 12 | <code>igmp get ip-mcast-sip-table index &lt;UINT:index&gt;</code> | 查询IP 组播表项（index） |
| 13 | <code>igmp set igmp-mld ( vlan-leaky &#124; isolation-leaky ) state ( disable &#124; enable )</code> | 设置端口隔离（开关） |
| 14 | <code>igmp get igmp-mld ( vlan-leaky &#124; isolation-leaky ) state</code> | 查询端口隔离 |
| 15 | <code>igmp set igmp-mld checksum-error action ( drop &#124; trap-to-cpu &#124; forward )</code> | 设置动作 |
| 16 | <code>igmp get igmp-mld checksum-error action</code> | 查询动作 |
| 17 | <code>igmp set igmp-mld priority &lt;UINT:priority&gt;</code> | 设置IGMP（priority） |
| 18 | <code>igmp get igmp-mld priority</code> | 查询IGMP |

## dot1x（16 条）

802.1X：端口认证状态与 Guest VLAN。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>dot1x init</code> | 初始化配置 |
| 2 | <code>dot1x get guest-vlan</code> | 查询VLAN |
| 3 | <code>dot1x set guest-vlan to-auth-da ( allow &#124; disallow )</code> | 设置认证 |
| 4 | <code>dot1x set guest-vlan vid &lt;UINT:vid&gt;</code> | 设置VLAN（vid） |
| 5 | <code>dot1x get mac-based direction</code> | 查询配置 |
| 6 | <code>dot1x set mac-based direction ( both &#124; in )</code> | 设置配置 |
| 7 | <code>dot1x get mac-based port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询端口（ports） |
| 8 | <code>dot1x set mac-based port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置端口（开关）（ports） |
| 9 | <code>dot1x get port-based port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 10 | <code>dot1x set port-based port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置端口（开关）（ports） |
| 11 | <code>dot1x set port-based port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( auth &#124; unauth )</code> | 设置认证（ports） |
| 12 | <code>dot1x set port-based port ( &lt;PORT_LIST:ports&gt; &#124; all ) direction ( both &#124; in )</code> | 设置端口（ports） |
| 13 | <code>dot1x get trap-priority</code> | 查询上送优先级 |
| 14 | <code>dot1x set trap-priority &lt;UINT:priority&gt;</code> | 设置上送优先级（priority） |
| 15 | <code>dot1x set unauth-packet port ( &lt;PORT_LIST:ports&gt; &#124; all ) action ( drop &#124; guest-vlan &#124; trap-to-cpu )</code> | 设置动作（ports） |
| 16 | <code>dot1x get unauth-packet port ( &lt;PORT_LIST:ports&gt; &#124; all ) action</code> | 查询动作（ports） |

## sec（13 条）

安全：MAC 限制、端口安全、非法帧处理。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>security init</code> | 执行 security init |
| 2 | <code>security set attack-prevent port ( &lt;PORT_LIST:port&gt; &#124; all ) state ( disable &#124; enable )</code> | 执行 security set attack-prevent port ( <PORT_LIST:port> | all ) state ( disable | enable ) |
| 3 | <code>security get attack-prevent port ( &lt;PORT_LIST:port&gt; &#124; all ) state</code> | 执行 security get attack-prevent port ( <PORT_LIST:port> | all ) state |
| 4 | <code>security get attack-prevent ( daeqsa-deny &#124; land-deny &#124; blat-deny &#124; synfin-deny &#124; xma-deny &#124; nullscan-deny &#124; tcphdr-min-check &#124; syn-sportl1024-deny ) action</code> | 执行 security get attack-prevent ( daeqsa-deny | land-deny | blat-deny | synfin-deny | xma-deny | nullscan-deny | tcphdr-min-check | syn-sportl1024-deny ) action |
| 5 | <code>security set attack-prevent ( daeqsa-deny &#124; land-deny &#124; blat-deny &#124; synfin-deny &#124; xma-deny &#124; nullscan-deny &#124; tcphdr-min-check &#124; syn-sportl1024-deny ) action ( forward &#124; drop &#124; trap-to-cpu )</code> | 执行 security set attack-prevent ( daeqsa-deny | land-deny | blat-deny | synfin-deny | xma-deny | nullscan-deny | tcphdr-min-check | syn-sportl1024-deny ) action ( forward | drop | trap-to-cpu ) |
| 6 | <code>security get attack-prevent ( syn-flood &#124; fin-flood &#124; icmp-flood ) action</code> | 执行 security get attack-prevent ( syn-flood | fin-flood | icmp-flood ) action |
| 7 | <code>security set attack-prevent ( syn-flood &#124; fin-flood &#124; icmp-flood ) action ( forward &#124; drop &#124; trap-to-cpu )</code> | 执行 security set attack-prevent ( syn-flood | fin-flood | icmp-flood ) action ( forward | drop | trap-to-cpu ) |
| 8 | <code>security get attack-prevent ( syn-flood &#124; fin-flood &#124; icmp-flood ) threshold</code> | 执行 security get attack-prevent ( syn-flood | fin-flood | icmp-flood ) threshold |
| 9 | <code>security set attack-prevent ( syn-flood &#124; fin-flood &#124; icmp-flood ) threshold &lt;UINT:threshold&gt;</code> | 执行 security set attack-prevent ( syn-flood | fin-flood | icmp-flood ) threshold <UINT:threshold> |
| 10 | <code>security get attack-prevent ( syn-flood &#124; fin-flood &#124; icmp-flood ) unit</code> | 执行 security get attack-prevent ( syn-flood | fin-flood | icmp-flood ) unit |
| 11 | <code>security set attack-prevent ( syn-flood &#124; fin-flood &#124; icmp-flood ) unit &lt;UINT:unit&gt;</code> | 执行 security set attack-prevent ( syn-flood | fin-flood | icmp-flood ) unit <UINT:unit> |
| 12 | <code>security get attack-prevent ( tcp-frag-off-min-check &#124; icmp-frag-pkts-deny &#124; pod-deny &#124; udp-bomb &#124; syn-with-data ) action</code> | 执行 security get attack-prevent ( tcp-frag-off-min-check | icmp-frag-pkts-deny | pod-deny | udp-bomb | syn-with-data ) action |
| 13 | <code>security set attack-prevent ( tcp-frag-off-min-check &#124; icmp-frag-pkts-deny &#124; pod-deny &#124; udp-bomb &#124; syn-with-data ) action ( forward &#124; drop &#124; trap-to-cpu )</code> | 执行 security set attack-prevent ( tcp-frag-off-min-check | icmp-frag-pkts-deny | pod-deny | udp-bomb | syn-with-data ) action ( forward | drop | trap-to-cpu ) |

## rldp（28 条）

RLDP：环路检测协议，检测端口侧自环并处置。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>rldp init</code> | 初始化配置 |
| 2 | <code>rldp set state ( disable &#124; enable )</code> | 设置配置（开关） |
| 3 | <code>rldp get state</code> | 查询配置 |
| 4 | <code>rldp set bypass-flow-control state ( disable &#124; enable )</code> | 设置流控（开关） |
| 5 | <code>rldp get bypass-flow-control state</code> | 查询流控 |
| 6 | <code>rldp set mode ( sa-moving &#124; periodic )</code> | 设置模式 |
| 7 | <code>rldp get mode</code> | 查询模式 |
| 8 | <code>rldp set magic &lt;MACADDR:mac&gt;</code> | 设置配置（mac） |
| 9 | <code>rldp get magic</code> | 查询配置 |
| 10 | <code>rldp get identifier</code> | 查询配置 |
| 11 | <code>rldp set compare-type ( magic-and-identifier &#124; magic-only )</code> | 设置配置 |
| 12 | <code>rldp get compare-type</code> | 查询配置 |
| 13 | <code>rldp set handle ( hardware &#124; software )</code> | 设置配置 |
| 14 | <code>rldp get handle</code> | 查询配置 |
| 15 | <code>rldp set re-generate-identifier</code> | 设置配置 |
| 16 | <code>rldp set ( check &#124; loop ) period &lt;UINT:time&gt;</code> | 设置时间（time） |
| 17 | <code>rldp get ( check &#124; loop ) period</code> | 查询配置 |
| 18 | <code>rldp set ( check &#124; loop ) number &lt;UINT:count&gt;</code> | 设置配置（count） |
| 19 | <code>rldp get ( check &#124; loop ) number</code> | 查询配置 |
| 20 | <code>rldp set port ( &lt;PORT_LIST:port&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置端口（开关）（port） |
| 21 | <code>rldp get port ( &lt;PORT_LIST:port&gt; &#124; all ) state</code> | 查询端口（port） |
| 22 | <code>rldp clear port ( &lt;PORT_LIST:port&gt; &#124; all ) status ( entering &#124; leaving &#124; all )</code> | 清空端口（port） |
| 23 | <code>rldp get port ( &lt;PORT_LIST:port&gt; &#124; all ) status</code> | 查询端口（port） |
| 24 | <code>rldp set port ( &lt;PORT_LIST:port&gt; &#124; all ) control-state ( none-looping &#124; looping )</code> | 设置端口（port） |
| 25 | <code>rldp get port ( &lt;PORT_LIST:port&gt; &#124; all ) control-state</code> | 查询端口（port） |
| 26 | <code>rldp get port ( &lt;PORT_LIST:port&gt; &#124; all ) looped-port-id</code> | 查询端口（port） |
| 27 | <code>rlpp set trap state ( disable &#124; enable )</code> | 执行 rlpp set trap state ( disable | enable ) |
| 28 | <code>rlpp get trap state</code> | 执行 rlpp get trap state |

## auto_fallback（19 条）

链路自愈：误码/丢包超阈值时降速或复位端口。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>auto-fallback get ignore-timeout state</code> | 查询时间 |
| 2 | <code>auto-fallback set ignore-timeout state ( disable &#124; enable )</code> | 设置时间（开关） |
| 3 | <code>auto-fallback set error-count ( 1 &#124; 2 &#124; 4 &#124; 8 &#124; 16 &#124; 32 &#124; 64 &#124; 128 )</code> | 设置错误计数 |
| 4 | <code>auto-fallback get error-count</code> | 查询错误计数 |
| 5 | <code>auto-fallback get monitor-count</code> | 查询监控计数 |
| 6 | <code>auto-fallback set monitor-count ( 8K &#124; 16K &#124; 32K &#124; 64K &#124; 128K &#124; 256K &#124; 512K &#124; 1M )</code> | 设置监控计数 |
| 7 | <code>auto-fallback get port &lt;PORT_LIST:ports&gt; error-counter</code> | 查询错误计数（ports） |
| 8 | <code>auto-fallback get port &lt;PORT_LIST:ports&gt; monitor-counter</code> | 查询监控计数（ports） |
| 9 | <code>auto-fallback get port &lt;PORT_LIST:ports&gt; restore</code> | 查询端口（ports） |
| 10 | <code>auto-fallback get port &lt;PORT_LIST:ports&gt; valid-flow</code> | 查询有效流（ports） |
| 11 | <code>auto-fallback get port &lt;PORT_LIST:ports&gt; state</code> | 查询端口（ports） |
| 12 | <code>auto-fallback get port &lt;PORT_LIST:ports&gt; current-power-level</code> | 查询当前功率档位（ports） |
| 13 | <code>auto-fallback set port &lt;PORT_LIST:ports&gt; state ( disable &#124; enable )</code> | 设置端口（开关）（ports） |
| 14 | <code>auto-fallback set reduce-power-level state ( disable &#124; enable )</code> | 设置降功率（开关） |
| 15 | <code>auto-fallback get reduce-power-level state</code> | 查询降功率 |
| 16 | <code>auto-fallback set timer state ( disable &#124; enable )</code> | 设置时间（开关） |
| 17 | <code>auto-fallback get timer state</code> | 查询时间 |
| 18 | <code>auto-fallback set timer &lt;UINT:timer&gt;</code> | 设置时间（timer） |
| 19 | <code>auto-fallback get timer</code> | 查询时间 |

## counter（33 条）

MIB 计数器：按端口读取 RMON/IF-MIB 计数，支持清零与计数模式。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>mib init</code> | 初始化配置 |
| 2 | <code>mib dump counter dot1dTpLearnedEntryDiscards</code> | 导出配置 |
| 3 | <code>mib dump counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo )</code> | 导出端口（ports） |
| 4 | <code>mib dump counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo ) ( dot1dTpPortInDiscards &#124; dot3ControlInUnknownOpcodes &#124; dot3InPauseFrames &#124; dot3OutPauseFrames &#124; dot3StatsDeferredTransmissions &#124; dot3StatsExcessiveCollisions &#124; dot3StatsLateCollisions &#124; dot3StatsMultipleCollisionFrames &#124; dot3StatsSingleCollisionFrames &#124; dot3StatsSymbolErrors )</code> | 导出端口（ports） |
| 5 | <code>mib dump counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo ) ( etherStatsCRCAlignErrors &#124; etherStatsCollisions &#124; etherStatsDropEvents &#124; etherStatsFragments &#124; etherStatsJabbers )</code> | 导出端口（ports） |
| 6 | <code>mib dump counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo ) ( etherStatsPkts64Octets &#124; etherStatsPkts65to127Octets &#124; etherStatsPkts128to255Octets &#124; etherStatsPkts256to511Octets &#124; etherStatsPkts512to1023Octets &#124; etherStatsPkts1024to1518Octets &#124; etherStatsPkts1519toMaxOctets &#124; etherStatsOversizePkts &#124; etherStatsUndersizePkts &#124; etherStatsUndersizeDropPkts ) ( rx &#124; tx )</code> | 导出端口（ports） |
| 7 | <code>mib dump counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo ) ( etherStatsTxBroadcastPkts &#124; etherStatsTxMulticastPkts &#124; inOamPduPkts &#124; outOamPduPkts )</code> | 导出端口（ports） |
| 8 | <code>mib dump counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo ) ( ifInOctets &#124; ifInUcastPkts &#124; ifInMulticastPkts &#124; ifInBroadcastPkts &#124; ifOutOctets &#124; ifOutUcastPkts &#124; ifOutMulticastPkts &#124; ifOutBroadcastPkts &#124; ifOutDiscards )</code> | 导出端口（ports） |
| 9 | <code>mib dump counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo ) nonZero</code> | 导出端口（ports） |
| 10 | <code>mib get count-mode</code> | 查询计数模式 |
| 11 | <code>mib set count-mode by-timer latch-time &lt;UINT:timer&gt;</code> | 设置计数模式（timer） |
| 12 | <code>mib set count-mode freerun</code> | 设置计数模式 |
| 13 | <code>mib get ctag-length ( rx-counter &#124; tx-counter )</code> | 查询C-Tag 长度 |
| 14 | <code>mib set ctag-length ( rx-counter &#124; tx-counter ) ( exclude &#124; include )</code> | 设置C-Tag 长度 |
| 15 | <code>mib get reset-value</code> | 查询复位值 |
| 16 | <code>mib set reset-value ( 0 &#124; 1 )</code> | 设置复位值 |
| 17 | <code>mib get sync-mode</code> | 查询同步模式 |
| 18 | <code>mib set sync-mode ( freerun &#124; stop )</code> | 设置同步模式 |
| 19 | <code>mib get packet-debug-reason port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询报文调试原因（ports） |
| 20 | <code>mib reset counter global</code> | 重置配置 |
| 21 | <code>mib reset counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo )</code> | 重置端口（ports） |
| 22 | <code>mib dump statistic index &lt;UINT:index&gt;</code> | 导出统计（index） |
| 23 | <code>mib reset statistic index &lt;UINT:index&gt;</code> | 重置统计（index） |
| 24 | <code>mib set statistic mode index &lt;UINT:index&gt; ( bits-32 &#124; bits-64 )</code> | 设置统计（index） |
| 25 | <code>mib get statistic mode index &lt;UINT:index&gt;</code> | 查询统计（index） |
| 26 | <code>mib get statistic type index &lt;UINT:index&gt;</code> | 查询统计（index） |
| 27 | <code>mib set statistic type index &lt;UINT:index&gt; ( byte-count &#124; packet-count )</code> | 设置统计（index） |
| 28 | <code>mib dump host index &lt;UINT:index&gt;</code> | 导出配置（index） |
| 29 | <code>mib reset host index &lt;UINT:index&gt;</code> | 重置配置（index） |
| 30 | <code>mib get host entry &lt;UINT:index&gt; state</code> | 查询表项（index） |
| 31 | <code>mib set host entry &lt;UINT:index&gt; state ( disable &#124; enable )</code> | 设置表项（开关）（index） |
| 32 | <code>mib get host entry &lt;UINT:index&gt; mac-address</code> | 查询MAC 地址（index） |
| 33 | <code>mib set host entry &lt;UINT:index&gt; mac-address &lt;MACADDR:mac&gt;</code> | 设置MAC 地址（index、mac） |

示例：

```
mib dump counter port 1
mib reset counter port 1
```

## cpu（13 条）

CPU 端口：哪些端口被视为 CPU aware、CPU tag 格式、上送是否插标签。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>cpu init</code> | 初始化配置 |
| 2 | <code>cpu set aware-port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置感知端口（ports） |
| 3 | <code>cpu get aware-port</code> | 查询感知端口 |
| 4 | <code>cpu set tag-format ( apollo &#124; normal )</code> | 设置标签格式 |
| 5 | <code>cpu get tag-format</code> | 查询标签格式 |
| 6 | <code>cpu set trap-insert-tag state ( disable &#124; enable )</code> | 设置上送插标签（开关） |
| 7 | <code>cpu get trap-insert-tag state</code> | 查询上送插标签 |
| 8 | <code>cpu set tag-aware state ( disable &#124; enable )</code> | 设置标签感知（开关） |
| 9 | <code>cpu get tag-aware state</code> | 查询标签感知 |
| 10 | <code>cpu set trap-insert-tag port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置上送插标签（开关）（ports） |
| 11 | <code>cpu get trap-insert-tag port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询上送插标签（ports） |
| 12 | <code>cpu set tag-aware port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置标签感知（开关）（ports） |
| 13 | <code>cpu get tag-aware port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询标签感知（ports） |

示例：

```
cpu get aware-port
cpu set tag-format apollo
```

## trap（19 条）

上送 CPU：各类协议报文的上送开关与优先级。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>trap init</code> | 初始化配置 |
| 2 | <code>trap set ( cdp &#124; csstp ) action ( drop &#124; forward &#124; forward-exclude-cpu &#124; trap-to-cpu )</code> | 设置动作 |
| 3 | <code>trap get ( cdp &#124; csstp ) action</code> | 查询动作 |
| 4 | <code>trap set uni-trap-priority state ( disable &#124; enable )</code> | 设置上送优先级（开关） |
| 5 | <code>trap get uni-trap-priority state</code> | 查询上送优先级 |
| 6 | <code>trap set uni-trap-priority priority &lt;UINT:priority&gt;</code> | 设置上送优先级（priority） |
| 7 | <code>trap get uni-trap-priority priority</code> | 查询上送优先级 |
| 8 | <code>trap set hash select ( spa &#124; smac &#124; dmac &#124; sip &#124; dip &#124; sport &#124; dport ) state ( disable &#124; enable )</code> | 设置端口（开关） |
| 9 | <code>trap get hash select ( spa &#124; smac &#124; dmac &#124; sip &#124; dip &#124; sport &#124; dport ) state</code> | 查询端口 |
| 10 | <code>trap dump hash select</code> | 导出配置 |
| 11 | <code>trap set hash result &lt;UINT:value&gt; port &lt;UINT:port&gt;</code> | 设置端口（value、port） |
| 12 | <code>trap get hash result &lt;UINT:value&gt; port</code> | 查询端口（value） |
| 13 | <code>trap dump hash result</code> | 导出配置 |
| 14 | <code>trap set hash state ( disable &#124; enable )</code> | 设置配置（开关） |
| 15 | <code>trap get hash state</code> | 查询配置 |
| 16 | <code>trap set hash inic state ( disable &#124; enable )</code> | 设置配置（开关） |
| 17 | <code>trap get hash inic state</code> | 查询配置 |
| 18 | <code>trap set hash inic select &lt;UINT:value&gt;</code> | 设置配置（value） |
| 19 | <code>trap get hash inic select</code> | 查询配置 |

## led（20 条）

LED：端口灯的定义与闪烁模式。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>led init</code> | 初始化配置 |
| 2 | <code>led set mode ( serial &#124; parallel )</code> | 设置模式 |
| 3 | <code>led get mode</code> | 查询模式 |
| 4 | <code>led set group &lt;UINT:index&gt; type utp-port &lt;UINT:port&gt;</code> | 设置端口（index、port） |
| 5 | <code>led set group &lt;UINT:index&gt; type ( fiber &#124; pon &#124; usb0 &#124; usb1 &#124; sata &#124; fiber-0 &#124; fiber-1 &#124; none )</code> | 设置PON（index） |
| 6 | <code>led set group &lt;UINT:index&gt; source ( collision &#124; duplex &#124; tx-act &#124; rx-act &#124; force &#124; pon-link &#124; soc-link-act &#124; pon-alarm &#124; pon-warning ) state ( enable &#124; disable )</code> | 设置PON（开关）（index） |
| 7 | <code>led set group &lt;UINT:index&gt; source speed ( 10M &#124; 100M &#124; 500M &#124; 1000M ) mode ( link &#124; act ) state ( enable &#124; disable )</code> | 设置模式（开关）（index） |
| 8 | <code>led get group &lt;UINT:index&gt; config</code> | 查询配置（index） |
| 9 | <code>led set group &lt;UINT:index&gt; force ( on &#124; off &#124; blinking &#124; blinking-g2 )</code> | 设置配置（index） |
| 10 | <code>led get group &lt;UINT:index&gt; force</code> | 查询配置（index） |
| 11 | <code>led set group &lt;UINT:index&gt; parallel-state ( enable &#124; disable )</code> | 设置配置（开关）（index） |
| 12 | <code>led get group &lt;UINT:index&gt; parallel-state</code> | 查询配置（index） |
| 13 | <code>led get blinking</code> | 查询配置 |
| 14 | <code>led set blinking ( port &#124; force &#124; usb &#124; sata &#124; force-g2 ) rate ( blink-32 &#124; blink-48 &#124; blink-64 &#124; blink-96 &#124; blink-128 &#124; blink-256 &#124; blink-512 &#124; blink-1024 )</code> | 设置端口 |
| 15 | <code>led set serial ( active-high &#124; active-low )</code> | 设置配置 |
| 16 | <code>led get serial</code> | 查询配置 |
| 17 | <code>led set pon ( alarm &#124; warning ) state ( enable &#124; disable )</code> | 设置PON（开关） |
| 18 | <code>led get pon ( alarm &#124; warning ) state</code> | 查询PON |
| 19 | <code>led set group &lt;UINT:index&gt; parallel ( active-high &#124; active-low )</code> | 设置配置（index） |
| 20 | <code>led get group &lt;UINT:index&gt; parallel</code> | 查询配置（index） |

## intr（12 条）

中断：查看/使能交换机中断源。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>interrupt init</code> | 执行 interrupt init |
| 2 | <code>interrupt get status ( speed-change &#124; link-up &#124; link-down &#124; gphy ) detail</code> | 执行 interrupt get status ( speed-change | link-up | link-down | gphy ) detail |
| 3 | <code>interrupt clear status ( speed-change &#124; link-up &#124; link-down &#124; gphy ) detail</code> | 执行 interrupt clear status ( speed-change | link-up | link-down | gphy ) detail |
| 4 | <code>interrupt set mask ( all &#124; link-change &#124; meter-exceed &#124; learn-over &#124; speed-change &#124; special-congestion &#124; loop-detection &#124; cable-diag &#124; acl &#124; gphy &#124; serdes &#124; gpon &#124; epon &#124; ptp &#124; dying-gasp &#124; thermal &#124; adc &#124; eeprom110to118 &#124; eeprom128to247 &#124; pktbuffer-error &#124; debug &#124; smart-card &#124; switch-error &#124; sfp &#124; fb-event &#124; tod &#124; tod-update ) state ( disable &#124; enable )</code> | 执行 interrupt set mask ( all | link-change | meter-exceed | learn-over | speed-change | special-congestion | loop-detection | cable-diag | acl | gphy | serdes | gpon | epon | ptp | dying-gasp | thermal | adc | eeprom110to118 | eeprom128to247 | pktbuffer-error | debug | smart-card | switch-error | sfp | fb-event | tod | tod-update ) state ( disable | enable ) |
| 5 | <code>interrupt get mask ( all &#124; link-change &#124; meter-exceed &#124; learn-over &#124; speed-change &#124; special-congestion &#124; loop-detection &#124; cable-diag &#124; acl &#124; gphy &#124; serdes &#124; gpon &#124; epon &#124; ptp &#124; dying-gasp &#124; thermal &#124; adc &#124; eeprom110to118 &#124; eeprom128to247 &#124; pktbuffer-error &#124; debug &#124; smart-card &#124; switch-error &#124; sfp &#124; fb-event &#124; tod &#124; tod-update ) state</code> | 执行 interrupt get mask ( all | link-change | meter-exceed | learn-over | speed-change | special-congestion | loop-detection | cable-diag | acl | gphy | serdes | gpon | epon | ptp | dying-gasp | thermal | adc | eeprom110to118 | eeprom128to247 | pktbuffer-error | debug | smart-card | switch-error | sfp | fb-event | tod | tod-update ) state |
| 6 | <code>interrupt get status ( all &#124; link-change &#124; meter-exceed &#124; learn-over &#124; speed-change &#124; special-congestion &#124; loop-detection &#124; cable-diag &#124; acl &#124; gphy &#124; serdes &#124; gpon &#124; epon &#124; ptp &#124; dying-gasp &#124; thermal &#124; adc &#124; eeprom110to118 &#124; eeprom128to247 &#124; pktbuffer-error &#124; debug &#124; smart-card &#124; switch-error &#124; sfp &#124; fb-event &#124; tod &#124; tod-update )</code> | 执行 interrupt get status ( all | link-change | meter-exceed | learn-over | speed-change | special-congestion | loop-detection | cable-diag | acl | gphy | serdes | gpon | epon | ptp | dying-gasp | thermal | adc | eeprom110to118 | eeprom128to247 | pktbuffer-error | debug | smart-card | switch-error | sfp | fb-event | tod | tod-update ) |
| 7 | <code>interrupt clear status ( all &#124; link-change &#124; meter-exceed &#124; learn-over &#124; speed-change &#124; special-congestion &#124; loop-detection &#124; cable-diag &#124; acl &#124; gphy &#124; serdes &#124; gpon &#124; epon &#124; ptp &#124; dying-gasp &#124; thermal &#124; adc &#124; eeprom110to118 &#124; eeprom128to247 &#124; pktbuffer-error &#124; debug &#124; smart-card &#124; switch-error &#124; sfp &#124; fb-event &#124; tod &#124; tod-update )</code> | 执行 interrupt clear status ( all | link-change | meter-exceed | learn-over | speed-change | special-congestion | loop-detection | cable-diag | acl | gphy | serdes | gpon | epon | ptp | dying-gasp | thermal | adc | eeprom110to118 | eeprom128to247 | pktbuffer-error | debug | smart-card | switch-error | sfp | fb-event | tod | tod-update ) |
| 8 | <code>interrupt set polarity ( high &#124; low )</code> | 执行 interrupt set polarity ( high | low ) |
| 9 | <code>interrupt get polarity</code> | 执行 interrupt get polarity |
| 10 | <code>interrupt set isr ( meter-exceed &#124; learn-over &#124; speed-change &#124; special-congestion &#124; thermal &#124; debug &#124; ptp &#124; switch-error &#124; tod &#124; gphy &#124; tod-update ) state ( disable &#124; enable )</code> | 执行 interrupt set isr ( meter-exceed | learn-over | speed-change | special-congestion | thermal | debug | ptp | switch-error | tod | gphy | tod-update ) state ( disable | enable ) |
| 11 | <code>interrupt get isr ( meter-exceed &#124; learn-over &#124; speed-change &#124; special-congestion &#124; thermal &#124; debug &#124; ptp &#124; switch-error &#124; tod &#124; gphy &#124; tod-update &#124; all ) state</code> | 执行 interrupt get isr ( meter-exceed | learn-over | speed-change | special-congestion | thermal | debug | ptp | switch-error | tod | gphy | tod-update | all ) state |
| 12 | <code>interrupt dump isr ( link-change &#124; meter-exceed &#124; learn-over  &#124; speed-change &#124; special-congestion &#124; dying-gasp &#124; thermal &#124; debug &#124; ptp &#124; switch-error &#124; tod &#124; gphy &#124; tod-update &#124; all ) counter</code> | 执行 interrupt dump isr ( link-change | meter-exceed | learn-over  | speed-change | special-congestion | dying-gasp | thermal | debug | ptp | switch-error | tod | gphy | tod-update | all ) counter |

## i2c（24 条）

I2C：读写外部器件（EEPROM、光模块）。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>i2c init port &lt;UINT:port&gt;</code> | 初始化端口（port） |
| 2 | <code>i2c set state port &lt;UINT:port&gt; ( enable &#124; disable )</code> | 设置端口（开关）（port） |
| 3 | <code>i2c get state port &lt;UINT:port&gt;</code> | 查询端口（port） |
| 4 | <code>i2c set width port &lt;UINT:port&gt; ( 8-bit &#124; 16-bit &#124; 24-bit &#124; 32-bit )</code> | 设置端口（port） |
| 5 | <code>i2c get width port &lt;UINT:port&gt;</code> | 查询端口（port） |
| 6 | <code>i2c set port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt; reg &lt;UINT:register&gt; data &lt;UINT:data&gt;</code> | 设置端口（port、dev_id、register） |
| 7 | <code>i2c set port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt; reg &lt;UINT:register&gt; write-buffer count &lt;UINT:count&gt;</code> | 设置端口（port、dev_id、register） |
| 8 | <code>i2c set write-buffer pos &lt;UINT:pos&gt; data &lt;STRING:data&gt;</code> | 设置配置（pos、data） |
| 9 | <code>i2c clear write-buffer</code> | 清空配置 |
| 10 | <code>i2c show write-buffer</code> | 显示配置 |
| 11 | <code>i2c get port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt; reg &lt;UINT:register&gt;</code> | 查询端口（port、dev_id、register） |
| 12 | <code>i2c get port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt; reg &lt;UINT:register&gt; count &lt;UINT:count&gt;</code> | 查询端口（port、dev_id、register） |
| 13 | <code>i2c get port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt;</code> | 查询端口（port、dev_id） |
| 14 | <code>i2c get port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt; count &lt;UINT:count&gt;</code> | 查询端口（port、dev_id、count） |
| 15 | <code>i2c set clock port &lt;UINT:port&gt; &lt;UINT:khz&gt;</code> | 设置端口（port、khz） |
| 16 | <code>i2c get clock port &lt;UINT:port&gt;</code> | 查询端口（port） |
| 17 | <code>i2c set eeprom-mirror dev &lt;UINT:dev_id&gt; addr-width ( 8-bit &#124; 16-bit &#124; 24-bit &#124; 32-bit ) addr-ext-mode ( mode0 &#124; mode1 &#124; mode2 &#124; mode3 )</code> | 设置模式（dev_id） |
| 18 | <code>i2c get eeprom-mirror</code> | 查询镜像 |
| 19 | <code>i2c set eeprom-mirror-reg &lt;UINT:register&gt; data &lt;UINT:data&gt;</code> | 设置镜像（register、data） |
| 20 | <code>i2c get eeprom-mirror-reg &lt;UINT:register&gt;</code> | 查询镜像（register） |
| 21 | <code>i2c set data-width port &lt;UINT:port&gt; ( 8-bit &#124; 16-bit &#124; 24-bit &#124; 32-bit )</code> | 设置端口（port） |
| 22 | <code>i2c get data-width port &lt;UINT:port&gt;</code> | 查询端口（port） |
| 23 | <code>i2c set addr-width port &lt;UINT:port&gt; ( 8-bit &#124; 16-bit &#124; 24-bit &#124; 32-bit )</code> | 设置端口（port） |
| 24 | <code>i2c get addr-width port &lt;UINT:port&gt;</code> | 查询端口（port） |

## time（27 条）

时间：芯片时钟/时戳相关读写。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>time init</code> | 初始化配置 |
| 2 | <code>time get ptp ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询端口（ports） |
| 3 | <code>time set ptp ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | 设置端口（开关）（ports） |
| 4 | <code>time get cur-time</code> | 查询时间 |
| 5 | <code>time latch cur-time</code> | 执行 time latch cur-time |
| 6 | <code>time get ref-time</code> | 查询时间 |
| 7 | <code>time set ref-time ( increase &#124; decrease ) &lt;UINT64:second&gt; &lt;UINT:nanosecond&gt;</code> | 设置安全（second、nanosecond） |
| 8 | <code>time get frequency</code> | 查询配置 |
| 9 | <code>time set frequency &lt;UINT:frequency&gt;</code> | 设置配置（frequency） |
| 10 | <code>time get ptp ( &lt;PORT_LIST:ports&gt; &#124; all ) transparent state</code> | 查询端口（ports） |
| 11 | <code>time set ptp ( &lt;PORT_LIST:ports&gt; &#124; all ) transparent state ( enable &#124; disable )</code> | 设置端口（开关）（ports） |
| 12 | <code>time set ingress type ( sync &#124; delay-req &#124; pdelay-req &#124; pdelay-resp &#124; follow-up &#124; delay-resp &#124; pdelay-resp-follow-up &#124; announce-signaling &#124; sync-one-step &#124; pdelay-req-one-step ) action ( nop &#124; trap-to-cpu &#124; forward-to-trans &#124; forward-to-trans-and-mirror-to-cpu )</code> | 设置动作 |
| 13 | <code>time get ingress type ( sync &#124; delay-req &#124; pdelay-req &#124; pdelay-resp &#124; follow-up &#124; delay-resp &#124; pdelay-resp-follow-up &#124; announce-signaling &#124; sync-one-step &#124; pdelay-req-one-step ) action</code> | 查询动作 |
| 14 | <code>time set egress type ( sync &#124; delay-req &#124; pdelay-req &#124; pdelay-resp &#124; follow-up &#124; delay-resp &#124; pdelay-resp-follow-up &#124; announce-signaling &#124; sync-one-step &#124; pdelay-req-one-step ) action ( nop &#124; latch-time &#124; latch-time-and-mirror-to-cpu &#124; modify-correction )</code> | 设置动作 |
| 15 | <code>time get egress type ( sync &#124; delay-req &#124; pdelay-req &#124; pdelay-resp &#124; follow-up &#124; delay-resp &#124; pdelay-resp-follow-up &#124; announce-signaling &#124; sync-one-step &#124; pdelay-req-one-step ) action</code> | 查询动作 |
| 16 | <code>time get mean-path-delay</code> | 查询配置 |
| 17 | <code>time set mean-path-delay &lt;UINT:nanosecond&gt;</code> | 设置安全（nanosecond） |
| 18 | <code>time get rxtime</code> | 查询时间 |
| 19 | <code>time set rxtime &lt;UINT64:second&gt; &lt;UINT:nanosecond&gt;</code> | 设置安全（second、nanosecond） |
| 20 | <code>time get ptp ( &lt;PORT_LIST:ports&gt; &#124; all ) tx-indicator</code> | 查询端口（ports） |
| 21 | <code>time get tod state</code> | 查询配置 |
| 22 | <code>time set pps state ( disable &#124; enable )</code> | 设置配置（开关） |
| 23 | <code>time get pps state</code> | 查询配置 |
| 24 | <code>time set pps mode ( pon &#124; ptp )</code> | 设置模式 |
| 25 | <code>time get pps mode</code> | 查询模式 |
| 26 | <code>time set ponmode ( gpon &#124; epon ) startpoint &lt;UINT:cnt&gt; pon-tod-time &lt;UINT64:second&gt; &lt;UINT:nanosecond&gt; state ( disable &#124; enable )</code> | 设置模式（开关）（cnt、second、nanosecond） |
| 27 | <code>time get free-time</code> | 查询时间 |

## debug（275 条）

调试面：日志、寄存器/内存/PHY 直接读写、HSB/HSD/FB 头、收发包、GPIO、Europa 光模块。这是 diagshell 里最危险也最有用的部分。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>debug batch a &lt;UINT:loop&gt;</code> | 批量配置（loop） |
| 2 | <code>debug batch A &lt;UINT:loop&gt;</code> | 批量配置（loop） |
| 3 | <code>debug batch w &lt;UINT:reg&gt; &lt;UINT:msb&gt; &lt;UINT:lsb&gt; &lt;HEX:data&gt;</code> | 批量配置（reg、msb、lsb） |
| 4 | <code>debug batch W &lt;UINT:reg&gt; &lt;UINT:msb&gt; &lt;UINT:lsb&gt; &lt;HEX:data&gt;</code> | 批量配置（reg、msb、lsb） |
| 5 | <code>debug batch r &lt;UINT:reg&gt; &lt;UINT:msb&gt; &lt;UINT:lsb&gt;</code> | 批量配置（reg、msb、lsb） |
| 6 | <code>debug batch R &lt;UINT:reg&gt; &lt;UINT:msb&gt; &lt;UINT:lsb&gt;</code> | 批量配置（reg、msb、lsb） |
| 7 | <code>debug batch phy &lt;UINT:phyid&gt;</code> | 批量配置（phyid） |
| 8 | <code>debug batch list</code> | 批量配置 |
| 9 | <code>debug batch execute { debug }</code> | 批量配置 |
| 10 | <code>debug dump ( hsa &#124; hsb ) snapshot</code> | 导出HSB 头 |
| 11 | <code>debug dump ( fb &#124; hsa &#124; hsb &#124; hsd )</code> | 导出HSB 头 |
| 12 | <code>debug dump hsd port &lt;UINT:port&gt;</code> | 导出HSD 头（port） |
| 13 | <code>debug dump hsd latest</code> | 导出HSD 头 |
| 14 | <code>debug get log</code> | 查询日志 |
| 15 | <code>debug set log state ( disable &#124; enable )</code> | 设置日志（开关） |
| 16 | <code>debug set log level &lt;UINT:value&gt;</code> | 设置日志（value） |
| 17 | <code>debug set log level-mask &lt;UINT:bitmask&gt;</code> | 设置日志（bitmask） |
| 18 | <code>debug set log level-type ( level &#124; level-mask )</code> | 设置日志 |
| 19 | <code>debug set log format ( normal &#124; detail )</code> | 设置日志 |
| 20 | <code>debug set log module &lt;UINT64:bitmask&gt;</code> | 设置日志（bitmask） |
| 21 | <code>debug set memory &lt;UINT:address&gt; &lt;UINT:value&gt;</code> | 设置内存（address、value） |
| 22 | <code>debug get memory &lt;UINT:address&gt; { &lt;UINT:words&gt; }</code> | 查询内存（address、words） |
| 23 | <code>debug set soc-memory &lt;UINT:address&gt; &lt;UINT:value&gt;</code> | 设置内存（address、value） |
| 24 | <code>debug get soc-memory &lt;UINT:address&gt; { &lt;UINT:words&gt; }</code> | 查询内存（address、words） |
| 25 | <code>debug set pon-nic &lt;UINT:address&gt; &lt;UINT:value&gt;</code> | 设置PON NIC（address、value） |
| 26 | <code>debug get pon-nic &lt;UINT:address&gt; { &lt;UINT:words&gt; }</code> | 查询PON NIC（address、words） |
| 27 | <code>debug get table &lt;UINT:table_idx&gt; &lt;UINT:address&gt;</code> | 查询表（table_idx、address） |
| 28 | <code>debug rtk-init</code> | 执行 debug rtk-init |
| 29 | <code>debug fpga-init</code> | 执行 debug fpga-init |
| 30 | <code>debug set phy &lt;UINT:phy_id&gt; &lt;UINT:reg_address&gt; &lt;UINT:value&gt;</code> | 设置配置（phy_id、reg_address、value） |
| 31 | <code>debug get phy &lt;UINT:phy_id&gt; &lt;UINT:reg_address&gt;</code> | 查询配置（phy_id、reg_address） |
| 32 | <code>debug set register dump ( enable &#124; disable )</code> | 设置寄存器（开关） |
| 33 | <code>debug get version { detail }</code> | 查询版本 |
| 34 | <code>debug register-rw-test register &lt;UINT:address&gt; data &lt;UINT:value&gt; count &lt;UINT:count&gt;</code> | 执行 debug register-rw-test register <UINT:address> data <UINT:value> count <UINT:count> |
| 35 | <code>debug set ( dbgo_wrap_gphy &#124; dbgo_sys_gen &#124; dbgo_ctrlckt &#124; dbgo_misc &#124; dbg_rrcp_o &#124; dbg_rldp_o )</code> | 设置调试输出 |
| 36 | <code>debug set ( dbg_led_o &#124; dbg_rtct_o &#124; dbg_mib_o &#124; dbg_phy_sts_o &#124; dbg_intrpt_o &#124; dbg_afbk_o &#124; dbg_diag_o &#124; dbgo_hwpkt &#124; dbgo_efuse )</code> | 设置调试输出 |
| 37 | <code>debug set ( dbgo_wrap_sds &#124; dbgo_chip_clk_gen_0 &#124; dbgo_chip_clk_gen_1 &#124; dbgo_chip_clk_gen_2 &#124; dbgo_chip_rst_gen )</code> | 设置调试输出 |
| 38 | <code>debug set ( dbgo_chip_misc &#124; dbgo_cfgif &#124; dbgo_soc &#124; dbgo_ssc &#124; dbgo_pll_root &#124; dbgo_ponctrl &#124; dbgo_clkctrl )</code> | 设置调试输出 |
| 39 | <code>debug set ( dbgo_rstgen &#124; dbgo_clkgen &#124; dbgo_sw_lxslv &#124; PLLTOUT )</code> | 设置调试输出 |
| 40 | <code>debug set dbgo_regctrl</code> | 设置调试输出 |
| 41 | <code>debug set dbgo_regctrl ( dbgo_swarb &#124; dbgo_gphyarb &#124; dbgo_smimst &#124; dbgo_iicmst &#124; dbgo_iicmst_1 ) bits-3-0 &lt;UINT:bits_3_0&gt;</code> | 设置调试输出（bits_3_0） |
| 42 | <code>debug set dbgo_fctrl</code> | 设置调试输出 |
| 43 | <code>debug set dbgo_fctrl ( dbgo_ingress &#124; dbgo_egress ) bits-3-0 &lt;UINT:bits_3_0&gt;</code> | 设置入方向（bits_3_0） |
| 44 | <code>debug set dbgo_swcore_cen</code> | 设置调试输出 |
| 45 | <code>debug set dbgo_swcore_cen ( dbgo_sel_sch &#124; dbgo_sel_outq &#124; dbgo_sel_mtr &#124; dbgo_sel_hsactrl &#124; dbgo_sel_inq &#124; dbgo_sel_out_drp ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | 设置调试输出（bits_7_0） |
| 46 | <code>debug set dbgo_swcore_cen ( dbgo_sel_sch_pon &#124; dbg_dpm_o &#124; dbg_l2_o &#124; dbg_acl_o &#124; dbg_misc_o ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | 设置调试输出（bits_7_0） |
| 47 | <code>debug set dbgo_mac</code> | 设置调试输出 |
| 48 | <code>debug set dbgo_mac ( p0_dbgo_tx &#124; p0_dbgo_rx &#124; p0_dbgo_eee ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | 设置调试输出（bits_7_0） |
| 49 | <code>debug set dbgo_mac ( p1_dbgo_tx &#124; p1_dbgo_rx &#124; p1_dbgo_eee ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | 设置调试输出（bits_7_0） |
| 50 | <code>debug set dbgo_mac ( p2_dbgo_tx &#124; p2_dbgo_rx &#124; p2_dbgo_eee ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | 设置调试输出（bits_7_0） |
| 51 | <code>debug set dbgo_mac ( p3_dbgo_tx &#124; p3_dbgo_rx &#124; p3_dbgo_eee ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | 设置调试输出（bits_7_0） |
| 52 | <code>debug set dbgo_mac ( p4_dbgo_tx &#124; p4_dbgo_rx &#124; p4_dbgo_eee ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | 设置调试输出（bits_7_0） |
| 53 | <code>debug set dbgo_mac ( p5_dbgo_tx &#124; p5_dbgo_rx &#124; p5_dbgo_eee ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | 设置调试输出（bits_7_0） |
| 54 | <code>debug set dbgo_mac ( p6_dbgo_tx &#124; p6_dbgo_rx &#124; p6_dbgo_eee ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | 设置调试输出（bits_7_0） |
| 55 | <code>debug set ( dbgo_m1_0 &#124; dbgo_m1_1 &#124; dbgo_m1_2 &#124; dbgo_m1_3 &#124; dbgo_m1_4 )</code> | 设置调试输出 |
| 56 | <code>debug set hsb latch-mode ( all &#124; none &#124; first-drop &#124; first-pass &#124; first-trap &#124; drop &#124; trap &#124; acl &#124; reason )</code> | 设置HSB 头 |
| 57 | <code>debug set hsb source ( user-data &#124; mac-parser )</code> | 设置HSB 头 |
| 58 | <code>debug get hsb valid</code> | 查询HSB 头 |
| 59 | <code>debug set hsb user-data send-to-ale</code> | 设置HSB 头 |
| 60 | <code>debug show hsb user-data</code> | 显示HSB 头 |
| 61 | <code>debug clear hsb user-data</code> | 清空HSB 头 |
| 62 | <code>debug set hsb user-data ( spa &#124; user-valid &#124; tos &#124; ip-type &#124; ether-type &#124; pkt-len &#124; l4-type ) &lt;UINT:data&gt;</code> | 设置HSB 头（data） |
| 63 | <code>debug set hsb user-data ( stag &#124; ctag &#124; pon-idx &#124; len-of-nhs &#124; ip-pro-nh &#124; tc ) &lt;UINT:data&gt;</code> | 设置HSB 头（data） |
| 64 | <code>debug set hsb user-data ( stag-if &#124; ctag-if &#124; igmp &#124; udp &#124; tcp &#124; llc &#124; pppoe )</code> | 设置C-Tag 接口 |
| 65 | <code>debug set hsb user-data ( snap &#124; oam &#124; ip-rsv-mc-addr &#124; cpu-tag &#124; nh-rg &#124; l3-chk-ok &#124; ttl-gt5 &#124; rlpp &#124; ip6 )</code> | 设置HSB 头 |
| 66 | <code>debug set hsb user-data ( l4-chk-ok &#124; ttl-gt1 &#124; rldp &#124; ptp &#124; ip4 )</code> | 设置HSB 头 |
| 67 | <code>debug set hsb cpu-tag ( txportmask &#124; priority &#124; sb &#124; extspa &#124; pppoeact &#124; pppoeidx &#124; pon-sid &#124; efid ) &lt;UINT:data&gt;</code> | 设置HSB 头（data） |
| 68 | <code>debug set hsb cpu-tag ( psel &#124; dislrn &#124; prisel &#124; keep &#124; l3c &#124; l4c &#124; l2br &#124; l34keep &#124; vsel &#124; efiden )</code> | 设置HSB 头 |
| 69 | <code>debug set hsb user-data user-field &lt;UINT:index&gt; &lt;UINT:data&gt;</code> | 设置HSB 头（index、data） |
| 70 | <code>debug set hsb user-data ( dmac &#124; smac ) &lt;MACADDR:mac&gt;</code> | 设置HSB 头（mac） |
| 71 | <code>debug set hsb user-data ( sip &#124; dip ) &lt;IPV4ADDR:ip&gt;</code> | 设置HSB 头（ip） |
| 72 | <code>debug set config</code> | 设置配置 |
| 73 | <code>debug get config</code> | 查询配置 |
| 74 | <code>debug set hsb user-data ( pppoe-session &#124; tpid ) &lt;UINT:data&gt;</code> | 设置HSB 头（data） |
| 75 | <code>debug set hsb user-data ( sip6 &#124; dip6 ) &lt;IPV6ADDR:ip6&gt;</code> | 设置HSB 头（ip6） |
| 76 | <code>debug set hsb egress port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 设置出方向（ports） |
| 77 | <code>debug set hsb ingress port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 设置入方向（ports） |
| 78 | <code>debug set hsb ingress port pbo ( exclude &#124; include )</code> | 设置入方向 |
| 79 | <code>debug set hsb reason &lt;UINT:reason&gt;</code> | 设置HSB 头（reason） |
| 80 | <code>debug set fb egress port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 设置出方向（ports） |
| 81 | <code>debug set fb ingress port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 设置入方向（ports） |
| 82 | <code>debug set fb reason &lt;UINT:reason&gt;</code> | 设置FB 头（reason） |
| 83 | <code>debug set fb latch-mode ( all &#124; none &#124; first-drop &#124; first-pass &#124; first-trap &#124; reason )</code> | 设置FB 头 |
| 84 | <code>debug set hsd latch-mode ( all &#124; none &#124; first-pass &#124; reason )</code> | 设置HSD 头 |
| 85 | <code>debug set hsd egress port &lt;UINT:port&gt;</code> | 设置出方向（port） |
| 86 | <code>debug set hsd ingress port &lt;UINT:port&gt;</code> | 设置入方向（port） |
| 87 | <code>debug set hsd reason &lt;UINT:reason&gt;</code> | 设置HSD 头（reason） |
| 88 | <code>debug get hsd valid</code> | 查询HSD 头 |
| 89 | <code>debug set hsb invalid-ip-type ( forward &#124; trap-to-cpu )</code> | 设置HSB 头 |
| 90 | <code>debug get hsb invalid-ip-type</code> | 查询HSB 头 |
| 91 | <code>debug set hsb l2tp-udp-sport &lt;UINT:sport&gt;</code> | 设置HSB 头（sport） |
| 92 | <code>debug get hsb l2tp-udp-sport</code> | 查询HSB 头 |
| 93 | <code>debug test &lt;UINT:index&gt;</code> | 自测配置（index） |
| 94 | <code>debug packet rx dump { &lt;UINT:byte&gt; }</code> | 执行 debug packet rx dump { <UINT:byte> } |
| 95 | <code>debug packet rx dump-length &lt;UINT:start&gt; { &lt;UINT:length&gt; }</code> | 执行 debug packet rx dump-length <UINT:start> { <UINT:length> } |
| 96 | <code>debug packet rx dump-fifo { &lt;UINT:index&gt; }</code> | 执行 debug packet rx dump-fifo { <UINT:index> } |
| 97 | <code>debug packet rx mode ( chip &#124; fpga )</code> | 执行 debug packet rx mode ( chip | fpga ) |
| 98 | <code>debug packet rx clear</code> | 执行 debug packet rx clear |
| 99 | <code>debug packet rx ( enable &#124; disable )</code> | 执行 debug packet rx ( enable | disable ) |
| 100 | <code>debug packet rx gmac { &lt;UINT:num&gt; }</code> | 执行 debug packet rx gmac { <UINT:num> } |
| 101 | <code>debug packet tx set pkt &lt;UINT:pos&gt; &lt;STRING:data&gt;</code> | 执行 debug packet tx set pkt <UINT:pos> <STRING:data> |
| 102 | <code>debug packet tx set addr &lt;MACADDR:da&gt; &lt;MACADDR:sa&gt;</code> | 执行 debug packet tx set addr <MACADDR:da> <MACADDR:sa> |
| 103 | <code>debug packet tx set l2payload &lt;UINT:pos&gt; &lt;STRING:payload&gt;</code> | 执行 debug packet tx set l2payload <UINT:pos> <STRING:payload> |
| 104 | <code>debug packet tx set padding &lt;UINT:start&gt; &lt;UINT:end&gt; &lt;UINT:pkt_len&gt;</code> | 执行 debug packet tx set padding <UINT:start> <UINT:end> <UINT:pkt_len> |
| 105 | <code>debug packet tx get preview { &lt;UINT:length&gt; }</code> | 执行 debug packet tx get preview { <UINT:length> } |
| 106 | <code>debug packet tx clear</code> | 执行 debug packet tx clear |
| 107 | <code>debug packet tx send { &lt;UINT:count&gt; }</code> | 执行 debug packet tx send { <UINT:count> } |
| 108 | <code>debug packet tx send-continuously ( enable &#124; disable ) { &lt;UINT:count&gt; }</code> | 执行 debug packet tx send-continuously ( enable | disable ) { <UINT:count> } |
| 109 | <code>debug packet tx set cputag l3cs ( enable &#124; disable )</code> | 执行 debug packet tx set cputag l3cs ( enable | disable ) |
| 110 | <code>debug packet tx set cputag l4cs ( enable &#124; disable )</code> | 执行 debug packet tx set cputag l4cs ( enable | disable ) |
| 111 | <code>debug packet tx set cputag keep ( enable &#124; disable )</code> | 执行 debug packet tx set cputag keep ( enable | disable ) |
| 112 | <code>debug packet tx set cputag learning ( enable &#124; disable )</code> | 执行 debug packet tx set cputag learning ( enable | disable ) |
| 113 | <code>debug packet tx set cputag l2br ( enable &#124; disable )</code> | 执行 debug packet tx set cputag l2br ( enable | disable ) |
| 114 | <code>debug packet tx set cputag sendback ( enable &#124; disable )</code> | 执行 debug packet tx set cputag sendback ( enable | disable ) |
| 115 | <code>debug packet tx set cputag l34keep ( enable &#124; disable )</code> | 执行 debug packet tx set cputag l34keep ( enable | disable ) |
| 116 | <code>debug packet tx set cputag efid ( enable &#124; disable ) &lt;UINT:efid&gt;</code> | 执行 debug packet tx set cputag efid ( enable | disable ) <UINT:efid> |
| 117 | <code>debug packet tx set cputag prisel ( enable &#124; disable ) &lt;UINT:priority&gt;</code> | 执行 debug packet tx set cputag prisel ( enable | disable ) <UINT:priority> |
| 118 | <code>debug packet tx set cputag vsel ( enable &#124; disable )</code> | 执行 debug packet tx set cputag vsel ( enable | disable ) |
| 119 | <code>debug packet tx set cputag txmask_vidx &lt;UINT:value&gt;</code> | 执行 debug packet tx set cputag txmask_vidx <UINT:value> |
| 120 | <code>debug packet tx set cputag psel ( enable &#124; disable ) &lt;UINT:streamid&gt;</code> | 执行 debug packet tx set cputag psel ( enable | disable ) <UINT:streamid> |
| 121 | <code>debug packet tx set cputag pppoeact ( intact &#124; addhdr &#124; removehdr &#124; remarking ) &lt;UINT:index&gt;</code> | 执行 debug packet tx set cputag pppoeact ( intact | addhdr | removehdr | remarking ) <UINT:index> |
| 122 | <code>debug packet tx set cputag extspa &lt;UINT:port&gt;</code> | 执行 debug packet tx set cputag extspa <UINT:port> |
| 123 | <code>debug packet tx set cputag gmac &lt;UINT:num&gt;</code> | 执行 debug packet tx set cputag gmac <UINT:num> |
| 124 | <code>debug packet tx set cputag clear</code> | 执行 debug packet tx set cputag clear |
| 125 | <code>debug packet tx get cputag</code> | 执行 debug packet tx get cputag |
| 126 | <code>debug packet tx set tx-cmd ipcs ( enable &#124; disable )</code> | 执行 debug packet tx set tx-cmd ipcs ( enable | disable ) |
| 127 | <code>debug packet tx set tx-cmd l4cs ( enable &#124; disable )</code> | 执行 debug packet tx set tx-cmd l4cs ( enable | disable ) |
| 128 | <code>debug packet tx set tx-cmd vlan &lt;UINT:vid&gt; &lt;UINT:priority&gt; &lt;UINT:cfi&gt;</code> | 执行 debug packet tx set tx-cmd vlan <UINT:vid> <UINT:priority> <UINT:cfi> |
| 129 | <code>debug packet tx set tx-cmd clear</code> | 执行 debug packet tx set tx-cmd clear |
| 130 | <code>debug packet tx get tx-cmd</code> | 执行 debug packet tx get tx-cmd |
| 131 | <code>debug packet tx set lso-param lenfix-en ( enable &#124; disable )</code> | 执行 debug packet tx set lso-param lenfix-en ( enable | disable ) |
| 132 | <code>debug packet tx set lso-param bypass-en ( enable &#124; disable )</code> | 执行 debug packet tx set lso-param bypass-en ( enable | disable ) |
| 133 | <code>debug packet tx set lso-param udp-en ( enable &#124; disable )</code> | 执行 debug packet tx set lso-param udp-en ( enable | disable ) |
| 134 | <code>debug packet tx set lso-param tcp-en ( enable &#124; disable )</code> | 执行 debug packet tx set lso-param tcp-en ( enable | disable ) |
| 135 | <code>debug packet tx set lso-param ipv6-en ( enable &#124; disable )</code> | 执行 debug packet tx set lso-param ipv6-en ( enable | disable ) |
| 136 | <code>debug packet tx set lso-param ipv4-en ( enable &#124; disable )</code> | 执行 debug packet tx set lso-param ipv4-en ( enable | disable ) |
| 137 | <code>debug packet tx set lso-param segment-en ( enable &#124; disable )</code> | 执行 debug packet tx set lso-param segment-en ( enable | disable ) |
| 138 | <code>debug packet tx set lso-param unknow-tag-en ( enable &#124; disable )</code> | 执行 debug packet tx set lso-param unknow-tag-en ( enable | disable ) |
| 139 | <code>debug packet tx set lso-param segment-size &lt;UINT:segment_size&gt;</code> | 执行 debug packet tx set lso-param segment-size <UINT:segment_size> |
| 140 | <code>debug packet tx set lso-param packet_size &lt;UINT:packet_size&gt;</code> | 执行 debug packet tx set lso-param packet_size <UINT:packet_size> |
| 141 | <code>debug packet tx clear lso-param</code> | 执行 debug packet tx clear lso-param |
| 142 | <code>debug packet tx get lso-param</code> | 执行 debug packet tx get lso-param |
| 143 | <code>debug packet tx set header-a cmd-asel &lt;UINT:cmd_asel&gt;</code> | 执行 debug packet tx set header-a cmd-asel <UINT:cmd_asel> |
| 144 | <code>debug packet tx set header-a cmd-op &lt;UINT:cmd_op&gt;</code> | 执行 debug packet tx set header-a cmd-op <UINT:cmd_op> |
| 145 | <code>debug packet tx set header-a cmd-mode &lt;UINT:cmd_mode&gt;</code> | 执行 debug packet tx set header-a cmd-mode <UINT:cmd_mode> |
| 146 | <code>debug packet tx set header-a ptp-type &lt;UINT:ptp_type&gt;</code> | 执行 debug packet tx set header-a ptp-type <UINT:ptp_type> |
| 147 | <code>debug packet tx set header-a cmd-offset &lt;UINT:cmd_offset&gt;</code> | 执行 debug packet tx set header-a cmd-offset <UINT:cmd_offset> |
| 148 | <code>debug packet tx set header-a udp_cksum_offset &lt;UINT:udp_cksum_offset&gt;</code> | 执行 debug packet tx set header-a udp_cksum_offset <UINT:udp_cksum_offset> |
| 149 | <code>debug packet tx set header-a cpu-flag &lt;UINT:cpu_flag&gt;</code> | 执行 debug packet tx set header-a cpu-flag <UINT:cpu_flag> |
| 150 | <code>debug packet tx set header-a deep-q &lt;UINT:deep_q&gt;</code> | 执行 debug packet tx set header-a deep-q <UINT:deep_q> |
| 151 | <code>debug packet tx set header-a pol-grp-id &lt;UINT:pol_grp_id&gt;</code> | 执行 debug packet tx set header-a pol-grp-id <UINT:pol_grp_id> |
| 152 | <code>debug packet tx set header-a pol-id &lt;UINT:pol_id&gt;</code> | 执行 debug packet tx set header-a pol-id <UINT:pol_id> |
| 153 | <code>debug packet tx set header-a pol-en ( enable &#124; disable )</code> | 执行 debug packet tx set header-a pol-en ( enable | disable ) |
| 154 | <code>debug packet tx set header-a mark &lt;UINT:mark&gt;</code> | 执行 debug packet tx set header-a mark <UINT:mark> |
| 155 | <code>debug packet tx set header-a mirror &lt;UINT:mirror&gt;</code> | 执行 debug packet tx set header-a mirror <UINT:mirror> |
| 156 | <code>debug packet tx set header-a no-drop ( enable &#124; disable )</code> | 执行 debug packet tx set header-a no-drop ( enable | disable ) |
| 157 | <code>debug packet tx set header-a rx-pkt-type &lt;UINT:rx_pkt_type&gt;</code> | 执行 debug packet tx set header-a rx-pkt-type <UINT:rx_pkt_type> |
| 158 | <code>debug packet tx set header-a drop-code &lt;UINT:drop_code&gt;</code> | 执行 debug packet tx set header-a drop-code <UINT:drop_code> |
| 159 | <code>debug packet tx set header-a mcgid &lt;UINT:mcgid&gt;</code> | 执行 debug packet tx set header-a mcgid <UINT:mcgid> |
| 160 | <code>debug packet tx set header-a hdr-type &lt;UINT:hdr_type&gt;</code> | 执行 debug packet tx set header-a hdr-type <UINT:hdr_type> |
| 161 | <code>debug packet tx set header-a fe-bypass &lt;UINT:fe_bypass&gt;</code> | 执行 debug packet tx set header-a fe-bypass <UINT:fe_bypass> |
| 162 | <code>debug packet tx set header-a pkt_size &lt;UINT:pkt_size&gt;</code> | 执行 debug packet tx set header-a pkt_size <UINT:pkt_size> |
| 163 | <code>debug packet tx set header-a ldpid &lt;UINT:ldpid&gt;</code> | 执行 debug packet tx set header-a ldpid <UINT:ldpid> |
| 164 | <code>debug packet tx set header-a lspid &lt;UINT:lspid&gt;</code> | 执行 debug packet tx set header-a lspid <UINT:lspid> |
| 165 | <code>debug packet tx set header-a cos &lt;UINT:cos&gt;</code> | 执行 debug packet tx set header-a cos <UINT:cos> |
| 166 | <code>debug packet tx clear header-a</code> | 执行 debug packet tx clear header-a |
| 167 | <code>debug packet tx get header-a</code> | 执行 debug packet tx get header-a |
| 168 | <code>debug classf get hit-entry</code> | 执行 debug classf get hit-entry |
| 169 | <code>debug gpio init</code> | 执行 debug gpio init |
| 170 | <code>debug gpio set pin &lt;UINT:gpioId&gt; state ( enable &#124; disable )</code> | 执行 debug gpio set pin <UINT:gpioId> state ( enable | disable ) |
| 171 | <code>debug gpio get pin &lt;UINT:gpioId&gt; state</code> | 执行 debug gpio get pin <UINT:gpioId> state |
| 172 | <code>debug gpio set pin &lt;UINT:gpioId&gt; mode ( input &#124; output )</code> | 执行 debug gpio set pin <UINT:gpioId> mode ( input | output ) |
| 173 | <code>debug gpio get pin &lt;UINT:gpioId&gt; mode</code> | 执行 debug gpio get pin <UINT:gpioId> mode |
| 174 | <code>debug gpio set pin &lt;UINT:gpioId&gt; databit &lt;UINT:value&gt;</code> | 执行 debug gpio set pin <UINT:gpioId> databit <UINT:value> |
| 175 | <code>debug gpio get pin &lt;UINT:gpioId&gt; databit</code> | 执行 debug gpio get pin <UINT:gpioId> databit |
| 176 | <code>debug reboot soc</code> | 执行 debug reboot soc |
| 177 | <code>debug gpio set intr &lt;UINT:gpioId&gt; mode ( falling_edge &#124; rising_edge &#124; both_edge &#124; disable )</code> | 执行 debug gpio set intr <UINT:gpioId> mode ( falling_edge | rising_edge | both_edge | disable ) |
| 178 | <code>debug gpio get intr &lt;UINT:gpioId&gt; mode</code> | 执行 debug gpio get intr <UINT:gpioId> mode |
| 179 | <code>debug gpio get intr &lt;UINT:gpioId&gt; state</code> | 执行 debug gpio get intr <UINT:gpioId> state |
| 180 | <code>debug gpio clear intr &lt;UINT:gpioId&gt; state</code> | 执行 debug gpio clear intr <UINT:gpioId> state |
| 181 | <code>debug set ind-phy &lt;UINT:phy_id&gt; &lt;UINT:reg_address&gt; &lt;UINT:value&gt;</code> | 设置间接 PHY（phy_id、reg_address、value） |
| 182 | <code>debug get ind-phy &lt;UINT:phy_id&gt; &lt;UINT:reg_address&gt;</code> | 查询间接 PHY（phy_id、reg_address） |
| 183 | <code>debug set ind-serdes &lt;UINT:idx&gt; &lt;UINT:page&gt; &lt;UINT:reg_addr&gt; &lt;UINT:value&gt;</code> | 设置间接 SerDes（idx、page、reg_addr） |
| 184 | <code>debug get ind-serdes &lt;UINT:idx&gt; &lt;UINT:page&gt; &lt;UINT:reg_addr&gt;</code> | 查询间接 SerDes（idx、page、reg_addr） |
| 185 | <code>debug io dump</code> | 执行 debug io dump |
| 186 | <code>debug io gpio-check &lt;UINT:gpioId&gt;</code> | 执行 debug io gpio-check <UINT:gpioId> |
| 187 | <code>debug io uart-check</code> | 执行 debug io uart-check |
| 188 | <code>debug io mii-check</code> | 执行 debug io mii-check |
| 189 | <code>debug io led-check serial</code> | 执行 debug io led-check serial |
| 190 | <code>debug io led-check parallel &lt;UINT:index&gt;</code> | 执行 debug io led-check parallel <UINT:index> |
| 191 | <code>debug io voip-check</code> | 执行 debug io voip-check |
| 192 | <code>debug pon mode set ( gpon &#124; epon &#124; fiber-1g &#124; fiber-100m &#124; fiber-auto &#124; fiber-force-1g &#124; fiber-force-100m )</code> | 执行 debug pon mode set ( gpon | epon | fiber-1g | fiber-100m | fiber-auto | fiber-force-1g | fiber-force-100m ) |
| 193 | <code>debug pon mode get</code> | 执行 debug pon mode get |
| 194 | <code>debug pkt-parser-dump &lt;UINT:count&gt; latch-mode ( all &#124; none &#124; first-drop &#124; first-pass &#124; first-trap &#124; drop &#124; trap &#124; acl &#124; reason ) &lt;STRING:filename&gt;</code> | 执行 debug pkt-parser-dump <UINT:count> latch-mode ( all | none | first-drop | first-pass | first-trap | drop | trap | acl | reason ) <STRING:filename> |
| 195 | <code>debug set smart-card &lt;UINT:address&gt; &lt;UINT:value&gt;</code> | 设置智能卡（address、value） |
| 196 | <code>debug get smart-card &lt;UINT:address&gt;</code> | 查询智能卡（address） |
| 197 | <code>debug pkt-parser-dump clear</code> | 执行 debug pkt-parser-dump clear |
| 198 | <code>debug pkt-parser-dump show</code> | 执行 debug pkt-parser-dump show |
| 199 | <code>debug pkt-parser-dump set  time &lt;UINT:time&gt;</code> | 执行 debug pkt-parser-dump set  time <UINT:time> |
| 200 | <code>debug pkt-parser-dump set source-port &lt;PORT_LIST:ports&gt;</code> | 执行 debug pkt-parser-dump set source-port <PORT_LIST:ports> |
| 201 | <code>debug pkt-parser-dump set da &lt;MACADDR:da&gt;</code> | 执行 debug pkt-parser-dump set da <MACADDR:da> |
| 202 | <code>debug pkt-parser-dump set sa &lt;MACADDR:sa&gt;</code> | 执行 debug pkt-parser-dump set sa <MACADDR:sa> |
| 203 | <code>debug pkt-parser-dump set ethertype &lt;UINT:ethertype&gt;</code> | 执行 debug pkt-parser-dump set ethertype <UINT:ethertype> |
| 204 | <code>debug pkt-parser-dump set length &lt;UINT:start&gt; &lt;UINT:end&gt;</code> | 执行 debug pkt-parser-dump set length <UINT:start> <UINT:end> |
| 205 | <code>debug pkt-parser-dump set vid &lt;UINT:vid&gt;</code> | 执行 debug pkt-parser-dump set vid <UINT:vid> |
| 206 | <code>debug pkt-parser-dump set svid &lt;UINT:svid&gt;</code> | 执行 debug pkt-parser-dump set svid <UINT:svid> |
| 207 | <code>debug pkt-parser-dump set protocol ( all &#124; igmp &#124; udp &#124; tcp &#124; oam &#124; llc &#124; snap &#124; pppoe )</code> | 执行 debug pkt-parser-dump set protocol ( all | igmp | udp | tcp | oam | llc | snap | pppoe ) |
| 208 | <code>debug pkt-parser-dump set ip ( sip &#124; dip ) &lt;IPV4ADDR:ip&gt;</code> | 执行 debug pkt-parser-dump set ip ( sip | dip ) <IPV4ADDR:ip> |
| 209 | <code>debug reset-wsds ( analog &#124; gpon &#124; epon &#124; warp-all-sds )</code> | 执行 debug reset-wsds ( analog | gpon | epon | warp-all-sds ) |
| 210 | <code>debug europa init ( dol &#124; dcl &#124; scl-bias &#124; scl-mod )</code> | 执行 debug europa init ( dol | dcl | scl-bias | scl-mod ) |
| 211 | <code>debug europa ft-test &lt;UINT:index&gt;</code> | 执行 debug europa ft-test <UINT:index> |
| 212 | <code>debug europa get tx-power ( original &#124; statistic ) &lt;UINT:loop_count&gt;</code> | 执行 debug europa get tx-power ( original | statistic ) <UINT:loop_count> |
| 213 | <code>debug europa get rx-power ( original &#124; statistic &#124; window ) &lt;UINT:loop_count&gt;</code> | 执行 debug europa get rx-power ( original | statistic | window ) <UINT:loop_count> |
| 214 | <code>debug europa get rssi-v0 &lt;UINT:Index&gt; &lt;UINT:loop_count&gt;</code> | 执行 debug europa get rssi-v0 <UINT:Index> <UINT:loop_count> |
| 215 | <code>debug europa reset ( chip &#124; digital &#124; 8051 &#124; analog )</code> | 执行 debug europa reset ( chip | digital | 8051 | analog ) |
| 216 | <code>debug europa get rssi-voltage &lt;UINT:loop_count&gt;</code> | 执行 debug europa get rssi-voltage <UINT:loop_count> |
| 217 | <code>debug europa dump ( all &#124; a0 &#124; a2 &#124; a4 &#124; a5 &#124; ddmi )</code> | 执行 debug europa dump ( all | a0 | a2 | a4 | a5 | ddmi ) |
| 218 | <code>debug europa set mode ( dol &#124; dcl &#124; scl-bias &#124; scl-mod )</code> | 执行 debug europa set mode ( dol | dcl | scl-bias | scl-mod ) |
| 219 | <code>debug europa get mode</code> | 执行 debug europa get mode |
| 220 | <code>debug europa get mpd0 &lt;UINT:loop_count&gt;</code> | 执行 debug europa get mpd0 <UINT:loop_count> |
| 221 | <code>debug europa get vbr &lt;UINT:init&gt; &lt;UINT:max&gt; &lt;UINT:loop_count&gt; &lt;UINT:threshold&gt;</code> | 执行 debug europa get vbr <UINT:init> <UINT:max> <UINT:loop_count> <UINT:threshold> |
| 222 | <code>debug europa get vdd</code> | 执行 debug europa get vdd |
| 223 | <code>debug europa set ddmi ( temperature &#124; vcc &#124; tx-power &#124; rx-power &#124; bias &#124; mod )</code> | 执行 debug europa set ddmi ( temperature | vcc | tx-power | rx-power | bias | mod ) |
| 224 | <code>debug europa get tx-bias</code> | 执行 debug europa get tx-bias |
| 225 | <code>debug europa get tx-mod</code> | 执行 debug europa get tx-mod |
| 226 | <code>debug europa get temperature</code> | 执行 debug europa get temperature |
| 227 | <code>debug europa set rx-param ( a &#124; b &#124; c ) &lt;INT:value&gt;</code> | 执行 debug europa set rx-param ( a | b | c ) <INT:value> |
| 228 | <code>debug europa get rx-param</code> | 执行 debug europa get rx-param |
| 229 | <code>debug europa set tx-param ( a &#124; b &#124; c ) &lt;INT:value&gt;</code> | 执行 debug europa set tx-param ( a | b | c ) <INT:value> |
| 230 | <code>debug europa get tx-param</code> | 执行 debug europa get tx-param |
| 231 | <code>debug europa set flash &lt;UINT:addr&gt; &lt;UINT:len&gt; &lt;UINT:data&gt;</code> | 执行 debug europa set flash <UINT:addr> <UINT:len> <UINT:data> |
| 232 | <code>debug europa get flash &lt;UINT:addr&gt; &lt;UINT:len&gt;</code> | 执行 debug europa get flash <UINT:addr> <UINT:len> |
| 233 | <code>debug europa set apdlut ( factor &#124; offset ) &lt;UINT:rfb1&gt; &lt;UINT:rfb2&gt; &lt;UINT:vbr&gt; &lt;UINT:temp&gt; &lt;UINT:value&gt; &lt;UINT:c1&gt; &lt;UINT:c2&gt;</code> | 执行 debug europa set apdlut ( factor | offset ) <UINT:rfb1> <UINT:rfb2> <UINT:vbr> <UINT:temp> <UINT:value> <UINT:c1> <UINT:c2> |
| 234 | <code>debug europa get apdlut</code> | 执行 debug europa get apdlut |
| 235 | <code>debug europa set bias &lt;FLOAT:current&gt;</code> | 执行 debug europa set bias <FLOAT:current> |
| 236 | <code>debug europa set mod &lt;FLOAT:current&gt;</code> | 执行 debug europa set mod <FLOAT:current> |
| 237 | <code>debug europa save all</code> | 执行 debug europa save all |
| 238 | <code>debug europa cal ( init &#124; load &#124; save &#124; refresh )</code> | 执行 debug europa cal ( init | load | save | refresh ) |
| 239 | <code>debug europa cal ( p0 &#124; p1 &#124; pavg &#124; dacfull ) { &lt;UINT:value&gt; }</code> | 执行 debug europa cal ( p0 | p1 | pavg | dacfull ) { <UINT:value> } |
| 240 | <code>debug europa cal cross  ( up &#124; down &#124; disable &#124; show ) { &lt;UINT:level&gt; }</code> | 执行 debug europa cal cross  ( up | down | disable | show ) { <UINT:level> } |
| 241 | <code>debug europa cal toffset &lt;INT:temp&gt; { &lt;INT:offset&gt; }</code> | 执行 debug europa cal toffset <INT:temp> { <INT:offset> } |
| 242 | <code>debug europa cal tscale &lt;UINT:scale&gt;</code> | 执行 debug europa cal tscale <UINT:scale> |
| 243 | <code>debug europa set calibration state ( disable &#124; enable )</code> | 执行 debug europa set calibration state ( disable | enable ) |
| 244 | <code>debug europa cal qreg &lt;UINT:x1&gt; &lt;UINT:y1&gt; &lt;UINT:x2&gt; &lt;UINT:y2&gt; &lt;UINT:x3&gt; &lt;UINT:y3&gt;</code> | 执行 debug europa cal qreg <UINT:x1> <UINT:y1> <UINT:x2> <UINT:y2> <UINT:x3> <UINT:y3> |
| 245 | <code>debug europa set booster &lt;UINT:Vout&gt; &lt;UINT:Rfb1&gt; &lt;UINT:Rfb2&gt;</code> | 执行 debug europa set booster <UINT:Vout> <UINT:Rfb1> <UINT:Rfb2> |
| 246 | <code>debug europa get booster &lt;UINT:Rfb1&gt; &lt;UINT:Rfb2&gt;</code> | 执行 debug europa get booster <UINT:Rfb1> <UINT:Rfb2> |
| 247 | <code>debug europa cal rx-ddmi ( 0 &#124; 1 &#124; 2 &#124; 3 &#124; calc ) { &lt;UINT:value&gt; }</code> | 执行 debug europa cal rx-ddmi ( 0 | 1 | 2 | 3 | calc ) { <UINT:value> } |
| 248 | <code>debug europa cal tx-ddmi ( 0 &#124; 1 &#124; 2 &#124; calc ) { &lt;UINT:value&gt; }</code> | 执行 debug europa cal tx-ddmi ( 0 | 1 | 2 | calc ) { <UINT:value> } |
| 249 | <code>debug europa cal los ( assert &#124; deassert &#124; show ) { &lt;UINT:value&gt; }</code> | 执行 debug europa cal los ( assert | deassert | show ) { <UINT:value> } |
| 250 | <code>debug europa cal vbr &lt;UINT:Rfb1&gt; &lt;UINT:Rfb2&gt; &lt;UINT:Vstart&gt; &lt;UINT:Vend&gt;</code> | 执行 debug europa cal vbr <UINT:Rfb1> <UINT:Rfb2> <UINT:Vstart> <UINT:Vend> |
| 251 | <code>debug europa get driver-version</code> | 执行 debug europa get driver-version |
| 252 | <code>debug europa set laserlut</code> | 执行 debug europa set laserlut |
| 253 | <code>debug europa generate laserlut &lt;UINT:IB0&gt; &lt;UINT:IM0&gt; &lt;UINT:T0&gt; &lt;FLOAT:SB0&gt; &lt;FLOAT:SB1&gt; &lt;FLOAT:SM0&gt; &lt;FLOAT:SM1&gt;</code> | 执行 debug europa generate laserlut <UINT:IB0> <UINT:IM0> <UINT:T0> <FLOAT:SB0> <FLOAT:SB1> <FLOAT:SM0> <FLOAT:SM1> |
| 254 | <code>debug europa get laserlut</code> | 执行 debug europa get laserlut |
| 255 | <code>debug europa dump laserlut</code> | 执行 debug europa dump laserlut |
| 256 | <code>debug europa get fine { &lt;UINT:count&gt; }</code> | 执行 debug europa get fine { <UINT:count> } |
| 257 | <code>debug europa get laserinfo { &lt;UINT:extra&gt; }</code> | 执行 debug europa get laserinfo { <UINT:extra> } |
| 258 | <code>debug europa generate laserlut2 data &lt;UINT:index&gt; &lt;INT:temp&gt; &lt;FLOAT:bias&gt; &lt;FLOAT:mod&gt;</code> | 执行 debug europa generate laserlut2 data <UINT:index> <INT:temp> <FLOAT:bias> <FLOAT:mod> |
| 259 | <code>debug europa generate laserlut2 clear</code> | 执行 debug europa generate laserlut2 clear |
| 260 | <code>debug europa generate laserlut2 calc { &lt;UINT:Tchop&gt; }</code> | 执行 debug europa generate laserlut2 calc { <UINT:Tchop> } |
| 261 | <code>debug europa cal laserlut data &lt;UINT:index&gt;</code> | 执行 debug europa cal laserlut data <UINT:index> |
| 262 | <code>debug europa cal laserlut clear</code> | 执行 debug europa cal laserlut clear |
| 263 | <code>debug europa cal laserlut calc { &lt;UINT:Tchop&gt; }</code> | 执行 debug europa cal laserlut calc { <UINT:Tchop> } |
| 264 | <code>debug ext-mdio c22 init &lt;UINT:set&gt; &lt;UINT:port&gt; &lt;UINT:phyid&gt;</code> | 执行 debug ext-mdio c22 init <UINT:set> <UINT:port> <UINT:phyid> |
| 265 | <code>debug ext-mdio c22 set &lt;UINT:reg&gt; &lt;UINT:value&gt;</code> | 执行 debug ext-mdio c22 set <UINT:reg> <UINT:value> |
| 266 | <code>debug ext-mdio c22 get &lt;UINT:reg&gt;</code> | 执行 debug ext-mdio c22 get <UINT:reg> |
| 267 | <code>debug ext-67c set &lt;UINT:reg&gt; &lt;UINT:value&gt;</code> | 执行 debug ext-67c set <UINT:reg> <UINT:value> |
| 268 | <code>debug ext-67c get &lt;UINT:reg&gt;</code> | 执行 debug ext-67c get <UINT:reg> |
| 269 | <code>debug ext-mdio c45 init &lt;UINT:set&gt; &lt;UINT:port&gt; &lt;UINT:phyid&gt;</code> | 执行 debug ext-mdio c45 init <UINT:set> <UINT:port> <UINT:phyid> |
| 270 | <code>debug ext-mdio c45 set &lt;UINT:dev&gt; &lt;UINT:reg&gt; &lt;UINT:value&gt;</code> | 执行 debug ext-mdio c45 set <UINT:dev> <UINT:reg> <UINT:value> |
| 271 | <code>debug ext-mdio c45 get &lt;UINT:dev&gt; &lt;UINT:reg&gt;</code> | 执行 debug ext-mdio c45 get <UINT:dev> <UINT:reg> |
| 272 | <code>debug i2c read-test port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt; reg &lt;UINT:register&gt; data &lt;UINT:data&gt; count &lt;UINT:count&gt;</code> | 执行 debug i2c read-test port <UINT:port> dev <UINT:dev_id> reg <UINT:register> data <UINT:data> count <UINT:count> |
| 273 | <code>debug i2c read-write-test port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt; reg &lt;UINT:register&gt; data &lt;UINT:data&gt; count &lt;UINT:count&gt;</code> | 执行 debug i2c read-write-test port <UINT:port> dev <UINT:dev_id> reg <UINT:register> data <UINT:data> count <UINT:count> |
| 274 | <code>debug i2c read-write-test port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt; reg &lt;UINT:register&gt; data &lt;UINT:data&gt; len &lt;UINT:len&gt; count &lt;UINT:count&gt;</code> | 执行 debug i2c read-write-test port <UINT:port> dev <UINT:dev_id> reg <UINT:register> data <UINT:data> len <UINT:len> count <UINT:count> |
| 275 | <code>debug i2c curr-read-write-test port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt; reg &lt;UINT:register&gt; data &lt;UINT:data&gt; len &lt;UINT:len&gt; count &lt;UINT:count&gt;</code> | 执行 debug i2c curr-read-write-test port <UINT:port> dev <UINT:dev_id> reg <UINT:register> data <UINT:data> len <UINT:len> count <UINT:count> |

示例：

```
debug get version
debug get phy 1 0        # 读 PHY1 寄存器 0
register get 0x1000     # 读交换核心寄存器
```

## reg（4 条）

寄存器读写：按地址直接读写交换核心寄存器（32 位字）。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>register set &lt;UINT:address&gt; &lt;UINT:value&gt;</code> | 设置配置（address、value） |
| 2 | <code>register get &lt;UINT:address&gt; { &lt;UINT:words&gt; }</code> | 查询配置（address、words） |
| 3 | <code>register get &lt;UINT:address&gt; times &lt;UINT:words&gt;</code> | 查询时间（address、words） |
| 4 | <code>register get all</code> | 查询配置 |

示例：

```
register get 0x1000
register set 0x1000 0x00000001
```

## rg（554 条）

RG 转发引擎：L3 路由表、NAT、PPPoE、隧道等内核侧表项的查询与配置。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>rg get version</code> | 查询版本 |
| 2 | <code>rg init</code> | 初始化配置 |
| 3 | <code>rg get init</code> | 查询配置 |
| 4 | <code>rg show lan-intf</code> | 显示配置 |
| 5 | <code>rg clear lan-intf</code> | 清空配置 |
| 6 | <code>rg add lan-intf entry</code> | 添加表项 |
| 7 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt;</code> | 设置版本（ip_version、gmac、ip） |
| 8 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable disable mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt;</code> | 设置版本（ip_version、gmac、ip） |
| 9 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt; replace-subnet &lt;UINT:replace_subnet&gt;</code> | 设置版本（ip_version、gmac、ip） |
| 10 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable disable mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt; replace-subnet &lt;UINT:replace_subnet&gt;</code> | 设置版本（ip_version、gmac、ip） |
| 11 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt; add-sw-arp &lt;UINT:add_sw_arp&gt;</code> | 设置版本（ip_version、gmac、ip） |
| 12 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable disable mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt; add-sw-arp &lt;UINT:add_sw_arp&gt;</code> | 设置版本（ip_version、gmac、ip） |
| 13 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt; replace-subnet &lt;UINT:replace_subnet&gt; add-sw-arp &lt;UINT:add_sw_arp&gt;</code> | 设置版本（ip_version、gmac、ip） |
| 14 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable disable mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt; replace-subnet &lt;UINT:replace_subnet&gt; add-sw-arp &lt;UINT:add_sw_arp&gt;</code> | 设置版本（ip_version、gmac、ip） |
| 15 | <code>rg show wan-intf</code> | 显示配置 |
| 16 | <code>rg clear wan-intf</code> | 清空配置 |
| 17 | <code>rg add wan-intf entry</code> | 添加表项 |
| 18 | <code>rg set wan-intf forbiddenUnbindIGMP</code> | 设置配置 |
| 19 | <code>rg set wan-intf forbiddenUnbindMLD</code> | 设置配置 |
| 20 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt;</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 21 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 22 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt;</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 23 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 24 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt;</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 25 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt;</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 26 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt;</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 27 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt;</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 28 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 29 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 30 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 31 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 32 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 33 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 34 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 35 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 36 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 37 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 38 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 39 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 40 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 41 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 42 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 43 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 44 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 45 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 46 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 47 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 48 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 49 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 50 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 51 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | 设置WAN 端口（wan_type、gmac、wan_port_idx） |
| 52 | <code>rg get intf entry &lt;UINT:entry_index&gt;</code> | 查询表项（entry_index） |
| 53 | <code>rg del intf entry &lt;UINT:entry_index&gt;</code> | 删除表项（entry_index） |
| 54 | <code>rg show wan-intf-static-info</code> | 显示配置 |
| 55 | <code>rg clear wan-intf-static-info</code> | 清空配置 |
| 56 | <code>rg add wan-intf-static-info intf-index &lt;UINT:index&gt;</code> | 添加配置（index） |
| 57 | <code>rg set wan-intf-static-info ip-version &lt;UINT:ip_version&gt;</code> | 设置版本（ip_version） |
| 58 | <code>rg set wan-intf-static-info ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt;</code> | 设置版本（ip_version、napt_enable、ip_addr） |
| 59 | <code>rg set wan-intf-static-info ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | 设置版本（ip_version、napt_enable、ip_addr） |
| 60 | <code>rg set wan-intf-static-info ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; routing-type &lt;UINT:routing_type&gt;</code> | 设置版本（ip_version、napt_enable、ip_addr） |
| 61 | <code>rg set wan-intf-static-info ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; routing-type &lt;UINT:routing_type&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | 设置版本（ip_version、napt_enable、ip_addr） |
| 62 | <code>rg set wan-intf-static-info-ipv6 ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt;</code> | 设置配置（ipv6_addr、ipv6_mask_length、ipv6_default_gateway_on） |
| 63 | <code>rg set wan-intf-static-info-ipv6 ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt;</code> | 设置配置（ipv6_addr、ipv6_mask_length、ipv6_default_gateway_on） |
| 64 | <code>rg set wan-intf-static-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 65 | <code>rg set wan-intf-static-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 66 | <code>rg set wan-intf-static-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; nptv6_ipv6_addr &lt;IPV6ADDR:nptv6_ipv6_addr&gt; nptv6_ipv6_mask_length &lt;UINT:nptv6_ipv6_mask_length&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 67 | <code>rg show wan-intf-dslite-info</code> | 显示配置 |
| 68 | <code>rg clear wan-intf-dslite-info</code> | 清空配置 |
| 69 | <code>rg add wan-intf-dslite-info intf-index &lt;UINT:index&gt;</code> | 添加配置（index） |
| 70 | <code>rg set wan-intf-dslite-info ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; mtu &lt;UINT:mtu&gt;</code> | 设置版本（ip_version、napt_enable、ip_addr） |
| 71 | <code>rg set wan-intf-dslite-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; b4_ipv6_addr &lt;IPV6ADDR:b4_ipv6_addr&gt; aftr_ipv6_addr &lt;IPV6ADDR:aftr_ipv6_addr&gt; aftr_mac_auto_learn &lt;UINT:aftr_mac_auto_learn&gt; aftr_mac_addr &lt;MACADDR:aftr_mac_addr&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 72 | <code>rg set wan-intf-dslite-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; b4_ipv6_addr &lt;IPV6ADDR:b4_ipv6_addr&gt; aftr_ipv6_addr &lt;IPV6ADDR:aftr_ipv6_addr&gt; aftr_mac_auto_learn &lt;UINT:aftr_mac_auto_learn&gt; aftr_mac_addr &lt;MACADDR:aftr_mac_addr&gt; dslite_hoplimit &lt;UINT:dslite_hoplimit&gt; dslite_flowlabel &lt;HEX:dslite_flowlabel&gt; dslite_tc copy_from_IPv4_TOS</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 73 | <code>rg set wan-intf-dslite-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; b4_ipv6_addr &lt;IPV6ADDR:b4_ipv6_addr&gt; aftr_ipv6_addr &lt;IPV6ADDR:aftr_ipv6_addr&gt; aftr_mac_auto_learn &lt;UINT:aftr_mac_auto_learn&gt; aftr_mac_addr &lt;MACADDR:aftr_mac_addr&gt; dslite_hoplimit &lt;UINT:dslite_hoplimit&gt; dslite_flowlabel &lt;HEX:dslite_flowlabel&gt; dslite_tc &lt;HEX:dslite_tc&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 74 | <code>rg show wan-intf-vxlan-info</code> | 显示配置 |
| 75 | <code>rg clear wan-intf-vxlan-info</code> | 清空配置 |
| 76 | <code>rg add wan-intf-vxlan-info intf-index &lt;UINT:index&gt;</code> | 添加配置（index） |
| 77 | <code>rg set wan-intf-vxlan-info vxlan_mode &lt;UINT:vxlan_mode&gt; vxlan_remote_ipv4_addr &lt;IPV4ADDR:vxlan_remote_ipv4_addr&gt; vxlan_remote_ipv4_mac &lt;MACADDR:vxlan_remote_ipv4_mac&gt; vxlan_outer_udp_sport &lt;UINT:vxlan_outer_udp_sport&gt; vxlan_outer_udp_dport &lt;UINT:vxlan_outer_udp_dport&gt; vxlan_VNI &lt;UINT:vxlan_VNI&gt; vxlan_baseIntf_idx &lt;UINT:vxlan_baseIntf_idx&gt;</code> | 设置模式（vxlan_mode、vxlan_remote_ipv4_addr、vxlan_remote_ipv4_mac） |
| 78 | <code>rg set wan-intf-vxlan-info ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | 设置版本（ip_version、napt_enable、ip_addr） |
| 79 | <code>rg set wan-intf-vxlan-info ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; routing-type &lt;UINT:routing_type&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | 设置版本（ip_version、napt_enable、ip_addr） |
| 80 | <code>rg set wan-intf-vxlan-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 81 | <code>rg set wan-intf-vxlan-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; nptv6_ipv6_addr &lt;IPV6ADDR:nptv6_ipv6_addr&gt; nptv6_ipv6_mask_length &lt;UINT:nptv6_ipv6_mask_length&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 82 | <code>rg show mac-entry</code> | 显示表项 |
| 83 | <code>rg clear mac-entry</code> | 清空表项 |
| 84 | <code>rg add mac-entry entry</code> | 添加表项 |
| 85 | <code>rg get mac-entry entry &lt;UINT:entry_index&gt;</code> | 查询表项（entry_index） |
| 86 | <code>rg get mac-entry mac-address &lt;MACADDR:mac&gt;</code> | 查询MAC 地址（mac） |
| 87 | <code>rg del mac-entry entry &lt;UINT:entry_index&gt;</code> | 删除表项（entry_index） |
| 88 | <code>rg set mac-entry mac-address &lt;MACADDR:mac&gt; isIVL &lt;UINT:isIVL&gt; fid &lt;UINT:fid&gt; vlan_id &lt;UINT:vlan_id&gt; port_idx &lt;UINT:port_idx&gt; static_entry &lt;UINT:static_entry&gt;</code> | 设置MAC 地址（mac、fid、vlan_id） |
| 89 | <code>rg set mac-entry mac-address &lt;MACADDR:mac&gt; isIVL &lt;UINT:isIVL&gt; fid &lt;UINT:fid&gt; vlan_id &lt;UINT:vlan_id&gt; port_idx &lt;UINT:port_idx&gt; static_entry &lt;UINT:static_entry&gt; auth &lt;UINT:auth&gt;</code> | 设置MAC 地址（mac、fid、vlan_id） |
| 90 | <code>rg set mac-entry mac-address &lt;MACADDR:mac&gt; isIVL &lt;UINT:isIVL&gt; fid &lt;UINT:fid&gt; vlan_id &lt;UINT:vlan_id&gt; ctag_if &lt;UINT:ctag_if&gt; port_idx &lt;UINT:port_idx&gt; static_entry &lt;UINT:static_entry&gt;</code> | 设置MAC 地址（mac、fid、vlan_id） |
| 91 | <code>rg set mac-entry mac-address &lt;MACADDR:mac&gt; isIVL &lt;UINT:isIVL&gt; fid &lt;UINT:fid&gt; vlan_id &lt;UINT:vlan_id&gt; ctag_if &lt;UINT:ctag_if&gt; port_idx &lt;UINT:port_idx&gt; static_entry &lt;UINT:static_entry&gt; auth &lt;UINT:auth&gt;</code> | 设置MAC 地址（mac、fid、vlan_id） |
| 92 | <code>rg set mac-entry mac-address &lt;MACADDR:mac&gt; isIVL &lt;UINT:isIVL&gt; fid &lt;UINT:fid&gt; vlan_id &lt;UINT:vlan_id&gt; ctag_if &lt;UINT:ctag_if&gt; port_idx &lt;UINT:port_idx&gt; wlan_device_idx &lt;INT:wlan_device_idx&gt; static_entry &lt;UINT:static_entry&gt; auth &lt;UINT:auth&gt;</code> | 设置MAC 地址（mac、fid、vlan_id） |
| 93 | <code>rg show arp-entry</code> | 显示表项 |
| 94 | <code>rg clear arp-entry</code> | 清空表项 |
| 95 | <code>rg add arp-entry entry</code> | 添加表项 |
| 96 | <code>rg get arp-entry entry &lt;UINT:entry_index&gt;</code> | 查询表项（entry_index） |
| 97 | <code>rg del arp-entry entry &lt;UINT:entry_index&gt;</code> | 删除表项（entry_index） |
| 98 | <code>rg set arp-entry macEntryIdx &lt;UINT:macEntryIdx&gt; ip_addr &lt;IPV4ADDR:ipv4&gt; static_entry &lt;UINT:static_entry&gt; valid &lt;UINT:valid&gt;</code> | 设置表项（ipv4、static_entry、valid） |
| 99 | <code>rg show napt-connection</code> | 显示配置 |
| 100 | <code>rg clear napt-connection</code> | 清空配置 |
| 101 | <code>rg add napt-connection entry</code> | 添加表项 |
| 102 | <code>rg get napt-connection entry &lt;UINT:entry_index&gt;</code> | 查询表项（entry_index） |
| 103 | <code>rg del napt-connection entry &lt;UINT:entry_index&gt;</code> | 删除表项（entry_index） |
| 104 | <code>rg set napt-connection is_tcp &lt;UINT:is_tcp&gt; local_ip &lt;IPV4ADDR:local_ip&gt; remote_ip &lt;IPV4ADDR:remote_ip&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; local_port &lt;UINT:local_port&gt; remote_port &lt;UINT:remote_port&gt; external_port &lt;UINT:external_port&gt; outbound_pri_valid &lt;UINT:outbound_pri_valid&gt; outbound_priority &lt;UINT:outbound_priority&gt; inbound_pri_valid &lt;UINT:inbound_pri_valid&gt; inbound_priority &lt;UINT:inbound_priority&gt;</code> | 设置端口（is_tcp、local_ip、remote_ip） |
| 105 | <code>rg add url-priority url &lt;STRING:url&gt; path &lt;STRING:path&gt; path-exactly-match &lt;UINT:match&gt; priority &lt;UINT:priority&gt;</code> | 添加配置（url、path、match） |
| 106 | <code>rg del url-priority url-index &lt;UINT:index&gt;</code> | 删除配置（index） |
| 107 | <code>rg clear url-filter entry</code> | 清空表项 |
| 108 | <code>rg add url-filter entry</code> | 添加表项 |
| 109 | <code>rg set url-filter url &lt;STRING:url&gt; path &lt;STRING:path&gt; path-exactly-match &lt;UINT:match&gt; wan-interface &lt;UINT:wanintf&gt;</code> | 设置配置（url、path、match） |
| 110 | <code>rg set url-filter url &lt;STRING:url&gt; path &lt;STRING:path&gt; path-exactly-match &lt;UINT:match&gt; wan-interface &lt;UINT:wanintf&gt; urlfilterSmacCheck &lt;UINT:urlfilterSmacCheck&gt;  urlfilterSamc &lt;MACADDR:urlfilterSamc&gt; urlfilterSmacMode &lt;UINT:urlfilterSmacMode&gt;</code> | 设置配置（url、path、match） |
| 111 | <code>rg get url-filter url-index &lt;UINT:index&gt;</code> | 查询配置（index） |
| 112 | <code>rg del url-filter url-index &lt;UINT:index&gt;</code> | 删除配置（index） |
| 113 | <code>rg get portMibInfo port &lt;UINT:port&gt;</code> | 查询端口（port） |
| 114 | <code>rg clear portMibInfo port &lt;UINT:port&gt;</code> | 清空端口（port） |
| 115 | <code>rg add port-isolation port &lt;UINT:port&gt; portmask &lt;HEX:portmask&gt;</code> | 添加端口隔离（port、portmask） |
| 116 | <code>rg get port-isolation port &lt;UINT:port&gt;</code> | 查询端口隔离（port） |
| 117 | <code>rg show callback</code> | 显示配置 |
| 118 | <code>rg clear callback</code> | 清空配置 |
| 119 | <code>rg set callback initByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 120 | <code>rg set callback arpAddByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 121 | <code>rg set callback arpDelByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 122 | <code>rg set callback macAddByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 123 | <code>rg set callback macDelByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 124 | <code>rg set callback naptAddByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 125 | <code>rg set callback naptDelByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 126 | <code>rg set callback routingAddByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 127 | <code>rg set callback routingDelByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 128 | <code>rg set callback bindingAddByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 129 | <code>rg set callback bindingDelByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 130 | <code>rg set callback interfaceAddByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 131 | <code>rg set callback interfaceDelByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 132 | <code>rg set callback pppoeBeforeDiagByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 133 | <code>rg set callback pptpBeforeDialByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 134 | <code>rg set callback l2tpBeforeDialByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 135 | <code>rg set callback pppoeDsliteBeforeDiagByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 136 | <code>rg set callback neighborAddByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 137 | <code>rg set callback neighborDelByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 138 | <code>rg set callback v6RoutingAddByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 139 | <code>rg set callback v6RoutingDelByHwCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 140 | <code>rg set callback softwareNaptInfoAddCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 141 | <code>rg set callback softwareNaptInfoDeleteCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 142 | <code>rg set callback naptPreRouteDPICallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 143 | <code>rg set callback naptForwardDPICallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 144 | <code>rg set callback pppoeLCPStateCallBack &lt;HEX:addr&gt;</code> | 设置配置（addr） |
| 145 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt;</code> | 初始化IGMP |
| 146 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt;</code> | 初始化IGMP |
| 147 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 148 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 149 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 150 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 151 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 152 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 153 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 154 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 155 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt;</code> | 初始化IGMP |
| 156 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt;</code> | 初始化IGMP |
| 157 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 158 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 159 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 160 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 161 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 162 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 163 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 164 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 165 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt;</code> | 初始化IGMP |
| 166 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt;</code> | 初始化IGMP |
| 167 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 168 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 169 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 170 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 171 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 172 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 173 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 174 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 175 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt;</code> | 初始化IGMP |
| 176 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt;</code> | 初始化IGMP |
| 177 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 178 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 179 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 180 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | 初始化IGMP |
| 181 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 182 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 183 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 184 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | 初始化IGMP |
| 185 | <code>rg get algApps</code> | 查询配置 |
| 186 | <code>rg add algApps app_mask &lt;HEX:appmask&gt;</code> | 添加配置（appmask） |
| 187 | <code>rg set serverInLanAppsIpAddr algType &lt;UINT:algType&gt; serverAddress &lt;IPV4ADDR:serverAddress&gt;</code> | 设置配置 |
| 188 | <code>rg add serverInLanAppsIpAddr entry</code> | 添加表项 |
| 189 | <code>rg del serverInLanAppsIpAddr algType &lt;UINT:algType&gt;</code> | 删除配置 |
| 190 | <code>rg show pppoeClientInfoAfterDial</code> | 显示配置 |
| 191 | <code>rg add pppoeClientInfoAfterDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | 添加配置（wan_intf_idx） |
| 192 | <code>rg clear pppoeClientInfoAfterDial</code> | 清空配置 |
| 193 | <code>rg set pppoeClientInfoAfterDial sessionId &lt;UINT:sessionId&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt;</code> | 设置版本（ip_version、napt_enable、ip_addr） |
| 194 | <code>rg set pppoeClientInfoAfterDial sessionId &lt;UINT:sessionId&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | 设置版本（ip_version、napt_enable、ip_addr） |
| 195 | <code>rg set pppoeClientInfoAfterDial sessionId &lt;UINT:sessionId&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; remote_host_ip_addr &lt;IPV4ADDR:remote_host_ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt;</code> | 设置版本（ip_version、napt_enable、ip_addr） |
| 196 | <code>rg set pppoeClientInfoAfterDial sessionId &lt;UINT:sessionId&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; remote_host_ip_addr &lt;IPV4ADDR:remote_host_ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | 设置版本（ip_version、napt_enable、ip_addr） |
| 197 | <code>rg set pppoeClientInfoAfterDial-ipv6 ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt;</code> | 设置配置（ipv6_addr、ipv6_mask_length、ipv6_default_gateway_on） |
| 198 | <code>rg set pppoeClientInfoAfterDial-ipv6 ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt;</code> | 设置配置（ipv6_addr、ipv6_mask_length、ipv6_default_gateway_on） |
| 199 | <code>rg set pppoeClientInfoAfterDial-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 200 | <code>rg set pppoeClientInfoAfterDial-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 201 | <code>rg set pppoeClientInfoAfterDial-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; nptv6_ipv6_addr &lt;IPV6ADDR:nptv6_ipv6_addr&gt; nptv6_ipv6_mask_length &lt;UINT:nptv6_ipv6_mask_length&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 202 | <code>rg show pppoeClientInfoBeforeDial</code> | 显示配置 |
| 203 | <code>rg add pppoeClientInfoBeforeDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | 添加配置（wan_intf_idx） |
| 204 | <code>rg clear pppoeClientInfoBeforeDial</code> | 清空配置 |
| 205 | <code>rg set pppoeClientInfoBeforeDial username &lt;STRING:username&gt; password &lt;STRING:password&gt; auth_type &lt;UINT:auth_type&gt; pppoe_proxy_enable &lt;UINT:pppoe_proxy_enable&gt; max_pppoe_proxy_num &lt;UINT:max_pppoe_proxy_num&gt; auto_reconnect &lt;UINT:auto_reconnect&gt; dial_on_demond &lt;UINT:dial_on_demond&gt; idle_timeout_secs &lt;UINT:idle_timeout_secs&gt; status &lt;UINT:status&gt; dialOnDemondCallBack &lt;HEX:dialOnDemondCallBack_addr&gt; idleTimeOutCallBack &lt;HEX:idleTimeOutCallBack_addr&gt;</code> | 设置认证（username、password、auth_type） |
| 206 | <code>rg show pptpClientInfoBeforeDial</code> | 显示配置 |
| 207 | <code>rg add pptpClientInfoBeforeDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | 添加配置（wan_intf_idx） |
| 208 | <code>rg clear pptpClientInfoBeforeDial</code> | 清空配置 |
| 209 | <code>rg set pptpClientInfoBeforeDial username &lt;STRING:username&gt; password &lt;STRING:password&gt; pptp_server_addr_for_ipv4 &lt;IPV4ADDR:pptp_server_addr_for_ipv4&gt;</code> | 设置配置（username、password、pptp_server_addr_for_ipv4） |
| 210 | <code>rg show pptpClientInfoAfterDial</code> | 显示配置 |
| 211 | <code>rg add pptpClientInfoAfterDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | 添加配置（wan_intf_idx） |
| 212 | <code>rg clear pptpClientInfoAfterDial</code> | 清空配置 |
| 213 | <code>rg set pptpClientInfoAfterDial callId &lt;UINT:callId&gt; gateway_callId &lt;UINT:gateway_callId&gt; ipv4_addr &lt;IPV4ADDR:ipv4_addr&gt; ipv4_network_mask &lt;IPV4ADDR:ipv4_network_mask&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; ipv4_napt_enable &lt;UINT:ipv4_napt_enable&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | 设置配置（ipv4_addr、ipv4_network_mask、gateway_ipv4_addr） |
| 214 | <code>rg show l2tpClientInfoBeforeDial</code> | 显示配置 |
| 215 | <code>rg add l2tpClientInfoBeforeDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | 添加配置（wan_intf_idx） |
| 216 | <code>rg clear l2tpClientInfoBeforeDial</code> | 清空配置 |
| 217 | <code>rg set l2tpClientInfoBeforeDial username &lt;STRING:username&gt; password &lt;STRING:password&gt; l2tp_server_addr_for_ipv4 &lt;IPV4ADDR:l2tp_server_addr_for_ipv4&gt;</code> | 设置配置（username、password、l2tp_server_addr_for_ipv4） |
| 218 | <code>rg show l2tpClientInfoAfterDial</code> | 显示配置 |
| 219 | <code>rg add l2tpClientInfoAfterDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | 添加配置（wan_intf_idx） |
| 220 | <code>rg clear l2tpClientInfoAfterDial</code> | 清空配置 |
| 221 | <code>rg set l2tpClientInfoAfterDial outer_port &lt;UINT:outer_port&gt; gateway_outer_port &lt;UINT:gateway_outer_port&gt; tunnelId &lt;UINT:tunnelId&gt; sessionId &lt;UINT:sessionId&gt; gateway_tunnelId &lt;UINT:gateway_tunnelId&gt; gateway_sessionId &lt;UINT:gateway_sessionId&gt; ipv4_addr &lt;IPV4ADDR:ipv4_addr&gt; ipv4_network_mask &lt;IPV4ADDR:ipv4_network_mask&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; ipv4_napt_enable &lt;UINT:ipv4_napt_enable&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | 设置端口（outer_port、gateway_outer_port、ipv4_addr） |
| 222 | <code>rg show pppoeDsliteInfoAfterDial</code> | 显示配置 |
| 223 | <code>rg add pppoeDsliteInfoAfterDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | 添加配置（wan_intf_idx） |
| 224 | <code>rg clear pppoeDsliteInfoAfterDial</code> | 清空配置 |
| 225 | <code>rg set pppoeDsliteInfoAfterDial sessionId &lt;UINT:sessionId&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; mtu &lt;UINT:mtu&gt;</code> | 设置版本（ip_version、napt_enable、ip_addr） |
| 226 | <code>rg set pppoeDsliteInfoAfterDial-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; b4_ipv6_addr &lt;IPV6ADDR:b4_ipv6_addr&gt; aftr_ipv6_addr &lt;IPV6ADDR:aftr_ipv6_addr&gt; aftr_mac_auto_learn &lt;UINT:aftr_mac_auto_learn&gt; aftr_mac_addr &lt;MACADDR:aftr_mac_addr&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 227 | <code>rg set pppoeDsliteInfoAfterDial-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; b4_ipv6_addr &lt;IPV6ADDR:b4_ipv6_addr&gt; aftr_ipv6_addr &lt;IPV6ADDR:aftr_ipv6_addr&gt; aftr_mac_auto_learn &lt;UINT:aftr_mac_auto_learn&gt; aftr_mac_addr &lt;MACADDR:aftr_mac_addr&gt; dslite_hoplimit &lt;UINT:dslite_hoplimit&gt; dslite_flowlabel &lt;HEX:dslite_flowlabel&gt; dslite_tc copy_from_IPv4_TOS</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 228 | <code>rg set pppoeDsliteInfoAfterDial-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; b4_ipv6_addr &lt;IPV6ADDR:b4_ipv6_addr&gt; aftr_ipv6_addr &lt;IPV6ADDR:aftr_ipv6_addr&gt; aftr_mac_auto_learn &lt;UINT:aftr_mac_auto_learn&gt; aftr_mac_addr &lt;MACADDR:aftr_mac_addr&gt; dslite_hoplimit &lt;UINT:dslite_hoplimit&gt; dslite_flowlabel &lt;HEX:dslite_flowlabel&gt; dslite_tc &lt;HEX:dslite_tc&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 229 | <code>rg show pppoeDsliteInfoBeforeDial</code> | 显示配置 |
| 230 | <code>rg add pppoeDsliteInfoBeforeDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | 添加配置（wan_intf_idx） |
| 231 | <code>rg clear pppoeDsliteInfoBeforeDial</code> | 清空配置 |
| 232 | <code>rg set pppoeDsliteInfoBeforeDial username &lt;STRING:username&gt; password &lt;STRING:password&gt; auth_type &lt;UINT:auth_type&gt; pppoe_proxy_enable &lt;UINT:pppoe_proxy_enable&gt; max_pppoe_proxy_num &lt;UINT:max_pppoe_proxy_num&gt; auto_reconnect &lt;UINT:auto_reconnect&gt; dial_on_demond &lt;UINT:dial_on_demond&gt; idle_timeout_secs &lt;UINT:idle_timeout_secs&gt; status &lt;UINT:status&gt; dialOnDemondCallBack &lt;HEX:dialOnDemondCallBack_addr&gt; idleTimeOutCallBack &lt;HEX:idleTimeOutCallBack_addr&gt;</code> | 设置认证（username、password、auth_type） |
| 233 | <code>rg show neighbor-entry</code> | 显示表项 |
| 234 | <code>rg clear neighbor-entry</code> | 清空表项 |
| 235 | <code>rg add neighbor-entry entry</code> | 添加表项 |
| 236 | <code>rg get neighbor-entry entry &lt;UINT:entry_index&gt;</code> | 查询表项（entry_index） |
| 237 | <code>rg del neighbor-entry entry &lt;UINT:entry_index&gt;</code> | 删除表项（entry_index） |
| 238 | <code>rg set neighbor-entry l2Idx &lt;UINT:l2Idx&gt; matchRouteIdx &lt;UINT:matchRouteIdx&gt; interfaceId_up &lt;HEX:ipv6_addr_63_32&gt; interfaceId_low &lt;HEX:ipv6_addr_31_0&gt; staticEntry &lt;UINT:staticEntry&gt;</code> | 设置表项（ipv6_addr_63_32、ipv6_addr_31_0） |
| 239 | <code>rg set neighbor-entry l2Idx &lt;UINT:l2Idx&gt; matchRouteIdx &lt;UINT:matchRouteIdx&gt; interfaceId &lt;IPV6ADDR:interfaceId&gt; staticEntry &lt;UINT:staticEntry&gt;</code> | 设置表项 |
| 240 | <code>rg add dhcpRequest entry</code> | 添加表项 |
| 241 | <code>rg set dhcpRequest wan-intf-idx &lt;UINT:wan_intf_idx&gt;</code> | 设置配置（wan_intf_idx） |
| 242 | <code>rg show dhcpClientInfo</code> | 显示配置 |
| 243 | <code>rg add dhcpClientInfo wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | 添加配置（wan_intf_idx） |
| 244 | <code>rg clear dhcpClientInfo</code> | 清空配置 |
| 245 | <code>rg set dhcpClientInfo stauts &lt;UINT:stauts&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt;</code> | 设置版本（stauts、ip_version、napt_enable） |
| 246 | <code>rg set dhcpClientInfo stauts &lt;UINT:stauts&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | 设置版本（stauts、ip_version、napt_enable） |
| 247 | <code>rg set dhcpClientInfo stauts &lt;UINT:stauts&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; routing-type &lt;UINT:routing_type&gt;</code> | 设置版本（stauts、ip_version、napt_enable） |
| 248 | <code>rg set dhcpClientInfo stauts &lt;UINT:stauts&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; routing-type &lt;UINT:routing_type&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | 设置版本（stauts、ip_version、napt_enable） |
| 249 | <code>rg set dhcpClientInfo-ipv6 ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt;</code> | 设置配置（ipv6_addr、ipv6_mask_length、ipv6_default_gateway_on） |
| 250 | <code>rg set dhcpClientInfo-ipv6 ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt;</code> | 设置配置（ipv6_addr、ipv6_mask_length、ipv6_default_gateway_on） |
| 251 | <code>rg set dhcpClientInfo-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 252 | <code>rg set dhcpClientInfo-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 253 | <code>rg set dhcpClientInfo-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; nptv6_ipv6_addr &lt;IPV6ADDR:nptv6_ipv6_addr&gt; nptv6_ipv6_mask_length &lt;UINT:nptv6_ipv6_mask_length&gt;</code> | 设置配置（ipv6_napt_enable、ipv6_addr、ipv6_mask_length） |
| 254 | <code>rg show binding</code> | 显示配置 |
| 255 | <code>rg clear binding</code> | 清空配置 |
| 256 | <code>rg add binding entry</code> | 添加表项 |
| 257 | <code>rg get binding entry &lt;UINT:entry_index&gt;</code> | 查询表项（entry_index） |
| 258 | <code>rg del binding entry &lt;UINT:entry_index&gt;</code> | 删除表项（entry_index） |
| 259 | <code>rg set binding port_idx &lt;UINT:port_idx&gt; ingress_vid &lt;UINT:ingress_vid&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | 设置入方向（port_idx、ingress_vid、wan_intf_idx） |
| 260 | <code>rg show macfilter</code> | 显示配置 |
| 261 | <code>rg clear macfilter</code> | 清空配置 |
| 262 | <code>rg add macfilter entry</code> | 添加表项 |
| 263 | <code>rg get macfilter entry &lt;UINT:entry_index&gt;</code> | 查询表项（entry_index） |
| 264 | <code>rg del macfilter entry &lt;UINT:entry_index&gt;</code> | 删除表项（entry_index） |
| 265 | <code>rg set macfilter mac &lt;MACADDR:mac&gt; direct &lt;UINT:direct&gt;</code> | 设置配置（mac、direct） |
| 266 | <code>rg set macfilter mac &lt;MACADDR:mac&gt; direct &lt;UINT:direct&gt; ivl_svl &lt;UINT:ivl_svl&gt; vid &lt;UINT:vid&gt;</code> | 设置配置（mac、direct、ivl_svl） |
| 267 | <code>rg show virtualServer</code> | 显示配置 |
| 268 | <code>rg clear virtualServer</code> | 清空配置 |
| 269 | <code>rg add virtualServer entry</code> | 添加表项 |
| 270 | <code>rg get virtualServer entry &lt;UINT:entry_index&gt;</code> | 查询表项（entry_index） |
| 271 | <code>rg del virtualServer entry &lt;UINT:entry_index&gt;</code> | 删除表项（entry_index） |
| 272 | <code>rg set virtualServer is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt;</code> | 设置端口（is_tcp、wan_intf_idx、gateway_port_start） |
| 273 | <code>rg set virtualServer is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; remote_ip &lt;IPV4ADDR:remote_ip&gt; local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt;</code> | 设置端口（is_tcp、wan_intf_idx、gateway_port_start） |
| 274 | <code>rg set virtualServer is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; remote_ip &lt;IPV4ADDR:remote_ip&gt; local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt; enable_limit_remote_src_port &lt;UINT:enable_limit_remote_src_port&gt; remote_src_port_start &lt;UINT:remote_src_port_start&gt; remote_src_port_end &lt;UINT:remote_src_port_end&gt;</code> | 设置端口（is_tcp、wan_intf_idx、gateway_port_start） |
| 275 | <code>rg set virtualServer ipversion &lt;UINT:ipversion&gt; is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; local_ipv6 &lt;IPV6ADDR:local_ipv6&gt;  local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt;</code> | 设置版本（ipversion、is_tcp、wan_intf_idx） |
| 276 | <code>rg set virtualServer is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt; hookAlgType &lt;HEX:hookAlgType&gt; disable_wan_check &lt;UINT:disable_wan_check&gt;</code> | 设置端口（is_tcp、wan_intf_idx、gateway_port_start） |
| 277 | <code>rg set virtualServer is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; remote_ip &lt;IPV4ADDR:remote_ip&gt; local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt; hookAlgType &lt;HEX:hookAlgType&gt; disable_wan_check &lt;UINT:disable_wan_check&gt;</code> | 设置端口（is_tcp、wan_intf_idx、gateway_port_start） |
| 278 | <code>rg set virtualServer is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; remote_ip &lt;IPV4ADDR:remote_ip&gt; local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt; enable_limit_remote_src_port &lt;UINT:enable_limit_remote_src_port&gt; remote_src_port_start &lt;UINT:remote_src_port_start&gt; remote_src_port_end &lt;UINT:remote_src_port_end&gt; hookAlgType &lt;HEX:hookAlgType&gt; disable_wan_check &lt;UINT:disable_wan_check&gt;</code> | 设置端口（is_tcp、wan_intf_idx、gateway_port_start） |
| 279 | <code>rg set virtualServer ipversion &lt;UINT:ipversion&gt; is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; local_ipv6 &lt;IPV6ADDR:local_ipv6&gt;  local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt; hookAlgType &lt;HEX:hookAlgType&gt; disable_wan_check &lt;UINT:disable_wan_check&gt;</code> | 设置版本（ipversion、is_tcp、wan_intf_idx） |
| 280 | <code>rg add portTrigger is_outgoing &lt;UINT:is_outgoing&gt; match_is_tcp &lt;UINT:match_is_tcp&gt; match_port_start &lt;UINT:match_port_start&gt; match_port_end &lt;UINT:match_port_end&gt; relate_is_tcp &lt;UINT:relate_is_tcp&gt; relate_port_start &lt;UINT:relate_port_start&gt; relate_port_end &lt;UINT:relate_port_end&gt;</code> | 添加端口（is_outgoing、match_is_tcp、match_port_start） |
| 281 | <code>rg del portTrigger is_outgoing &lt;UINT:is_outgoing&gt; match_is_tcp &lt;UINT:match_is_tcp&gt; match_port_start &lt;UINT:match_port_start&gt; match_port_end &lt;UINT:match_port_end&gt; relate_is_tcp &lt;UINT:relate_is_tcp&gt; relate_port_start &lt;UINT:relate_port_start&gt; relate_port_end &lt;UINT:relate_port_end&gt;</code> | 删除端口（is_outgoing、match_is_tcp、match_port_start） |
| 282 | <code>rg add ipset set_idx &lt;UINT:set_idx&gt; filter_type remote_ipv4_ip ip_address &lt;IPV4ADDR:ip_addr&gt; suffix_len &lt;UINT:suffix_len&gt; action &lt;UINT:action_type&gt;</code> | 添加动作（set_idx、ip_addr、suffix_len） |
| 283 | <code>rg add ipset set_idx &lt;UINT:set_idx&gt; filter_type remote_ipv6_ip ip_address &lt;IPV6ADDR:ip_addr&gt; suffix_len &lt;UINT:suffix_len&gt; action &lt;UINT:action_type&gt;</code> | 添加动作（set_idx、ip_addr、suffix_len） |
| 284 | <code>rg add ipset set_idx &lt;UINT:set_idx&gt; filter_type remote_l4_port is_tcp &lt;UINT:is_tcp&gt; port_start &lt;UINT:port_start&gt; port_end &lt;UINT:port_end&gt; action &lt;UINT:action_type&gt;</code> | 添加动作（set_idx、is_tcp、port_start） |
| 285 | <code>rg del ipset set_idx &lt;UINT:set_idx&gt; entry &lt;INT:index&gt;</code> | 删除表项（set_idx、index） |
| 286 | <code>rg set ipsets grp_idx &lt;UINT:grp_idx&gt; operation &lt;INT:operation&gt; priority &lt;INT:priority&gt; target &lt;INT:target&gt; extra_info &lt;INT:extra_info&gt; extra_info2 &lt;INT:extra_info2&gt;</code> | 设置RG 引擎（grp_idx、operation、priority） |
| 287 | <code>rg add ipsets grp_idx &lt;UINT:grp_idx&gt; protocol &lt;INT:protocol&gt; direction &lt;INT:direction&gt; set_type &lt;INT:set_type&gt;</code> | 添加配置（grp_idx、protocol、direction） |
| 288 | <code>rg add ipsets set_idx &lt;UINT:set_idx&gt; set_type &lt;UINT:set_type&gt; mac &lt;MACADDR:mac&gt; ip-addr &lt;IPV4ADDR:ip&gt; subnet &lt;UINT:subnet&gt; l4_proto &lt;UINT:l4_proto&gt; l4_port_start &lt;UINT:l4_port_start&gt; l4_port_end &lt;UINT:l4_port_end&gt;</code> | 添加端口（set_idx、set_type、mac） |
| 289 | <code>rg add ipsets set_idx &lt;UINT:set_idx&gt; set_type &lt;UINT:set_type&gt; mac &lt;MACADDR:mac&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; subnet &lt;UINT:subnet&gt; l4_proto &lt;UINT:l4_proto&gt; l4_port_start &lt;UINT:l4_port_start&gt; l4_port_end &lt;UINT:l4_port_end&gt;</code> | 添加端口（set_idx、set_type、mac） |
| 290 | <code>rg del ipsets set_idx &lt;INT:set_idx&gt; entry &lt;INT:index&gt;</code> | 删除表项（set_idx、index） |
| 291 | <code>rg add dosPortMaskEnable portmask &lt;HEX:portmask&gt;</code> | 添加端口（portmask） |
| 292 | <code>rg get dosPortMaskEnable</code> | 查询配置 |
| 293 | <code>rg add dosType dos_type &lt;UINT:dos_type&gt; dos_enabled &lt;UINT:dos_enabled&gt; dos_action  &lt;UINT:dos_action&gt;</code> | 添加动作（dos_type、dos_enabled、dos_action） |
| 294 | <code>rg get dosType dos_type &lt;UINT:dos_type&gt;</code> | 查询配置（dos_type） |
| 295 | <code>rg add dosFloodType dos_type &lt;UINT:dos_type&gt; dos_enabled &lt;UINT:dos_enabled&gt; dos_action  &lt;UINT:dos_action&gt; dos_threshold &lt;UINT:dos_threshold&gt;</code> | 添加动作（dos_type、dos_enabled、dos_action） |
| 296 | <code>rg add dosFloodType dos_type &lt;UINT:dos_type&gt; dos_enabled &lt;UINT:dos_enabled&gt; dos_action  &lt;UINT:dos_action&gt; dos_threshold &lt;UINT:dos_threshold&gt; dos_thresholdUnit &lt;UINT:dos_thresholdUnit&gt;</code> | 添加动作（dos_type、dos_enabled、dos_action） |
| 297 | <code>rg get dosFloodType dos_type &lt;UINT:dos_type&gt;</code> | 查询配置（dos_type） |
| 298 | <code>rg show cvlan</code> | 显示VLAN |
| 299 | <code>rg clear cvlan</code> | 清空VLAN |
| 300 | <code>rg add cvlan entry</code> | 添加表项 |
| 301 | <code>rg set cvlan vlanId &lt;UINT:vlanId&gt; isIVL &lt;UINT:isIVL&gt; memberPortMask &lt;HEX:memberPortMask&gt; untagPortMask &lt;HEX:untagPortMask&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt;</code> | 设置VLAN（vlan_based_pri） |
| 302 | <code>rg set cvlan vlanId &lt;UINT:vlanId&gt; isIVL &lt;UINT:isIVL&gt; memberPortMask &lt;HEX:memberPortMask&gt; untagPortMask &lt;HEX:untagPortMask&gt; vlan-based-pri-enable disable</code> | 设置VLAN |
| 303 | <code>rg set cvlan vlanId &lt;UINT:vlanId&gt; isIVL &lt;UINT:isIVL&gt; memberPortMask &lt;HEX:memberPortMask&gt; untagPortMask &lt;HEX:untagPortMask&gt; wlan0DevMask &lt;HEX:wlan0DevMask&gt; wlan0UntagMask &lt;HEX:wlan0UntagMask&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt;</code> | 设置VLAN（vlan_based_pri） |
| 304 | <code>rg set cvlan vlanId &lt;UINT:vlanId&gt; isIVL &lt;UINT:isIVL&gt; memberPortMask &lt;HEX:memberPortMask&gt; untagPortMask &lt;HEX:untagPortMask&gt; wlan0DevMask &lt;HEX:wlan0DevMask&gt; wlan0UntagMask &lt;HEX:wlan0UntagMask&gt; vlan-based-pri-enable disable</code> | 设置VLAN |
| 305 | <code>rg del cvlan vlanId &lt;UINT:vlanId&gt;</code> | 删除VLAN |
| 306 | <code>rg get cvlan vlanId &lt;UINT:vlanId&gt;</code> | 查询VLAN |
| 307 | <code>rg set port-based-vlan port_idx &lt;UINT:port_idx&gt; vlanId &lt;UINT:vlanId&gt;</code> | 设置端口（port_idx） |
| 308 | <code>rg get port-based-vlan port_idx &lt;UINT:port_idx&gt;</code> | 查询端口（port_idx） |
| 309 | <code>rg set wlan-dev-based-vlan wlan_idx &lt;UINT:wlan_idx&gt; dev_idx &lt;UINT:dev_idx&gt; vlanId &lt;UINT:vlanId&gt;</code> | 设置VLAN（wlan_idx、dev_idx） |
| 310 | <code>rg get wlan-dev-based-vlan wlan_idx &lt;UINT:wlan_idx&gt; dev_idx &lt;UINT:dev_idx&gt;</code> | 查询VLAN（wlan_idx、dev_idx） |
| 311 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; learningLimitNumber unlimit action &lt;UINT:action&gt; field &lt;UINT:field&gt;</code> | 添加动作（port_mask、action、field） |
| 312 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt; action &lt;UINT:action&gt; field &lt;UINT:field&gt;</code> | 添加动作（port_mask、action、field） |
| 313 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; wlan_idx &lt;UINT:wlan_idx&gt; wlan_dev_mask &lt;HEX:wlan_dev_mask&gt; learningLimitNumber unlimit action &lt;UINT:action&gt; field &lt;UINT:field&gt;</code> | 添加动作（port_mask、wlan_idx、wlan_dev_mask） |
| 314 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; wlan_idx &lt;UINT:wlan_idx&gt; wlan_dev_mask &lt;HEX:wlan_dev_mask&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt; action &lt;UINT:action&gt; field &lt;UINT:field&gt;</code> | 添加动作（port_mask、wlan_idx、wlan_dev_mask） |
| 315 | <code>rg set dot1xAccessCtrl port_mask &lt;HEX:portmask&gt; status ( enable &#124; disable )</code> | 设置802.1X（开关）（portmask） |
| 316 | <code>rg set dot1xAccessCtrl port_idx &lt;UINT:port&gt; status ( enable &#124; disable )</code> | 设置802.1X（开关）（port） |
| 317 | <code>rg set dot1xAccessFilter unblocking-mac-list ( add &#124; del ) mac &lt;MACADDR:mac&gt;</code> | 设置802.1X（mac） |
| 318 | <code>rg set dot1xAccessFilter unblocking-mac-list ( del_all &#124; dump )</code> | 设置802.1X |
| 319 | <code>rg set softwareIdleTime type &lt;UINT:type&gt; idleTime &lt;UINT:idleTime&gt;</code> | 设置配置（type） |
| 320 | <code>rg get softwareIdleTime type &lt;UINT:type&gt;</code> | 查询配置（type） |
| 321 | <code>rg set funcbasedMeter type &lt;UINT:type&gt; index &lt;UINT:funcbasedMeter_index&gt; state enable rate &lt;UINT:rate&gt; ifgInclude &lt;UINT:ifgInclude&gt;</code> | 设置帧间隙（type、rate） |
| 322 | <code>rg set funcbasedMeter type &lt;UINT:type&gt; index &lt;UINT:funcbasedMeter_index&gt; state disable</code> | 设置配置（type） |
| 323 | <code>rg get funcbasedMeter all</code> | 查询配置 |
| 324 | <code>rg get funcbasedMeter type &lt;UINT:type&gt; all</code> | 查询配置（type） |
| 325 | <code>rg get funcbasedMeter type &lt;UINT:type&gt; index &lt;UINT:funcbasedMeter_index&gt;</code> | 查询配置（type） |
| 326 | <code>rg add wanAccessLimitUnlimit</code> | 添加配置 |
| 327 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; learningLimitNumber unlimit action &lt;UINT:action&gt;</code> | 添加动作（port_mask、action） |
| 328 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt; action &lt;UINT:action&gt;</code> | 添加动作（port_mask、action） |
| 329 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; wlan_idx &lt;UINT:wlan_idx&gt; wlan_dev_mask &lt;HEX:wlan_dev_mask&gt; learningLimitNumber unlimit action &lt;UINT:action&gt;</code> | 添加动作（port_mask、wlan_idx、wlan_dev_mask） |
| 330 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; wlan_idx &lt;UINT:wlan_idx&gt; wlan_dev_mask &lt;HEX:wlan_dev_mask&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt; action &lt;UINT:action&gt;</code> | 添加动作（port_mask、wlan_idx、wlan_dev_mask） |
| 331 | <code>rg add wanAccessLimitCategory category &lt;UINT:category&gt; learningLimitNumber unlimit action &lt;UINT:action&gt;</code> | 添加动作（category、action） |
| 332 | <code>rg add wanAccessLimitCategory category &lt;UINT:category&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt; action &lt;UINT:action&gt;</code> | 添加动作（category、action） |
| 333 | <code>rg set wanAccessLimitCategory mac &lt;MACADDR:mac&gt; category &lt;UINT:category&gt;</code> | 设置配置（mac、category） |
| 334 | <code>rg get wanAccessLimitPortMask</code> | 查询配置 |
| 335 | <code>rg get wanAccessLimitCategory category &lt;UINT:category&gt;</code> | 查询配置（category） |
| 336 | <code>rg get wanAccessLimitCategory mac &lt;MACADDR:mac&gt;</code> | 查询配置（mac） |
| 337 | <code>rg set softwareSourceAddrLearningLimit learningLimitNumber &lt;UINT:learningLimitNumber&gt; action &lt;UINT:action&gt;</code> | 设置动作（action） |
| 338 | <code>rg set softwareSourceAddrLearningLimit learningLimitNumber unlimit action &lt;UINT:action&gt;</code> | 设置动作（action） |
| 339 | <code>rg add softwareSourceAddrLearningLimit port_idx &lt;UINT:port_idx&gt;</code> | 添加端口（port_idx） |
| 340 | <code>rg add softwareSourceAddrLearningLimit wlan_idx &lt;UINT:wlan_idx&gt; device_idx &lt;UINT:device_idx&gt;</code> | 添加配置（wlan_idx、device_idx） |
| 341 | <code>rg get softwareSourceAddrLearningLimit port_idx &lt;UINT:port_idx&gt;</code> | 查询端口（port_idx） |
| 342 | <code>rg get softwareSourceAddrLearningLimit wlan_idx &lt;UINT:wlan_idx&gt; device_idx &lt;UINT:device_idx&gt;</code> | 查询配置（wlan_idx、device_idx） |
| 343 | <code>rg get softwareSourceAddrLearningLimit port_idx all</code> | 查询端口 |
| 344 | <code>rg set phyPortForceAbility force_disable_phy &lt;UINT:force_disable_phy&gt; valid &lt;UINT:valid&gt; speed &lt;UINT:speed&gt; duplex &lt;UINT:duplex&gt; flowCtrl &lt;UINT:flowCtrl&gt;</code> | 设置配置（force_disable_phy、valid、speed） |
| 345 | <code>rg set phyPortForceAbility force_disable_phy &lt;UINT:force_disable_phy&gt; valid &lt;UINT:valid&gt; speed &lt;UINT:speed&gt; duplex &lt;UINT:duplex&gt; flowCtrl &lt;UINT:flowCtrl&gt; fc &lt;UINT:fc&gt; asym_fc &lt;UINT:asym_fc&gt;</code> | 设置配置（force_disable_phy、valid、speed） |
| 346 | <code>rg add phyPortForceAbility port_idx &lt;UINT:port_idx&gt;</code> | 添加端口（port_idx） |
| 347 | <code>rg get phyPortForceAbility port_idx &lt;UINT:port&gt;</code> | 查询端口（port） |
| 348 | <code>rg add cpuPortForceTrafficCtrl tx_fc_state &lt;UINT:tx_fc_state&gt; rx_fc_state &lt;UINT:rx_fc_state&gt;</code> | 添加配置（tx_fc_state、rx_fc_state） |
| 349 | <code>rg get cpuPortForceTrafficCtrl</code> | 查询配置 |
| 350 | <code>rg set portMirror monitorPort &lt;UINT:monitorPort&gt; enabledPortMask &lt;HEX:enabledPortMask&gt; direct &lt;UINT:direct&gt;</code> | 设置LED（direct） |
| 351 | <code>rg add portMirror entry</code> | 添加表项 |
| 352 | <code>rg get portMirror port &lt;UINT:port&gt;</code> | 查询端口（port） |
| 353 | <code>rg add portEgrBandwidthCtrlRate port &lt;UINT:port&gt; rate &lt;UINT:rate&gt;</code> | 添加端口（port、rate） |
| 354 | <code>rg add portIgrBandwidthCtrlRate port &lt;UINT:port&gt; rate &lt;UINT:rate&gt;</code> | 添加端口（port、rate） |
| 355 | <code>rg get portEgrBandwidthCtrlRate port &lt;UINT:port&gt;</code> | 查询端口（port） |
| 356 | <code>rg get portIgrBandwidthCtrlRate port &lt;UINT:port&gt;</code> | 查询端口（port） |
| 357 | <code>rg show upnpConnection</code> | 显示配置 |
| 358 | <code>rg clear upnpConnection</code> | 清空配置 |
| 359 | <code>rg add upnpConnection entry</code> | 添加表项 |
| 360 | <code>rg get upnpConnection entry &lt;UINT:entry_index&gt;</code> | 查询表项（entry_index） |
| 361 | <code>rg del upnpConnection entry &lt;UINT:entry_index&gt;</code> | 删除表项（entry_index） |
| 362 | <code>rg set upnpConnection is_tcp &lt;UINT:is_tcp&gt; valid &lt;UINT:valid&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port &lt;UINT:gateway_port&gt; local_ip &lt;IPV4ADDR:local_ip&gt; local_port &lt;UINT:local_port&gt; limit_remote_ip &lt;UINT:limit_remote_ip&gt; limit_remote_port &lt;UINT:limit_remote_port&gt; remote_ip &lt;IPV4ADDR:remote_ip&gt; remote_port &lt;UINT:remote_port&gt; type &lt;UINT:type&gt; timeout &lt;UINT:timeout&gt;</code> | 设置端口（is_tcp、valid、wan_intf_idx） |
| 363 | <code>rg set dmzHost enabled &lt;UINT:enabled&gt; private_ip &lt;IPV4ADDR:private_ip&gt;</code> | 设置LED（enabled、private_ip） |
| 364 | <code>rg set dmzHost enabled &lt;UINT:enabled&gt; ipversion &lt;UINT:ipversion&gt; private_ip &lt;IPV4ADDR:private_ip&gt; private_ipv6 &lt;IPV6ADDR:private_ipv6&gt;</code> | 设置版本（enabled、ipversion、private_ip） |
| 365 | <code>rg add dmzHost wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | 添加配置（wan_intf_idx） |
| 366 | <code>rg get dmzHost wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | 查询配置（wan_intf_idx） |
| 367 | <code>rg show stormControl</code> | 显示风暴抑制 |
| 368 | <code>rg clear stormControl</code> | 清空风暴抑制 |
| 369 | <code>rg add stormControl entry</code> | 添加风暴抑制 |
| 370 | <code>rg get stormControl entry &lt;UINT:entry_index&gt;</code> | 查询风暴抑制（entry_index） |
| 371 | <code>rg del stormControl entry &lt;UINT:entry_index&gt;</code> | 删除风暴抑制（entry_index） |
| 372 | <code>rg set stormControl valid &lt;UINT:valid&gt; port &lt;UINT:port&gt; stormType &lt;UINT:stormType&gt; meterIdx &lt;UINT:meterIdx&gt;</code> | 设置风暴抑制（valid、port） |
| 373 | <code>rg add shareMeter index &lt;UINT:index&gt; rate &lt;UINT:rate&gt; ifgInclude &lt;UINT:ifgInclude&gt;</code> | 添加帧间隙（index、rate） |
| 374 | <code>rg add shareMeter index &lt;UINT:index&gt; rate &lt;UINT:rate&gt; ifgInclude &lt;UINT:ifgInclude&gt; meterMode &lt;UINT:meterMode&gt;</code> | 添加帧间隙（index、rate） |
| 375 | <code>rg get shareMeter index &lt;UINT:index&gt;</code> | 查询配置（index） |
| 376 | <code>rg add aclLogCounter index &lt;UINT:index&gt; type &lt;UINT:type&gt; mode &lt;UINT:mode&gt;</code> | 添加模式（index、type、mode） |
| 377 | <code>rg get aclLogCounter index &lt;UINT:index&gt;</code> | 查询配置（index） |
| 378 | <code>rg show logCounter index &lt;UINT:index&gt;</code> | 显示日志（index） |
| 379 | <code>rg clear logCounter index &lt;UINT:index&gt;</code> | 清空日志（index） |
| 380 | <code>rg get flowMibCounter index &lt;UINT:index&gt;</code> | 查询配置（index） |
| 381 | <code>rg clear flowMibCounter index &lt;UINT:index&gt;</code> | 清空配置（index） |
| 382 | <code>rg add qosStrictPriorityOrWeightFairQueue q_weight_0 &lt;UINT:q_weight_0&gt; q_weight_1 &lt;UINT:q_weight_1&gt; q_weight_2 &lt;UINT:q_weight_2&gt; q_weight_3 &lt;UINT:q_weight_3&gt; q_weight_4 &lt;UINT:q_weight_4&gt; q_weight_5 &lt;UINT:q_weight_5&gt; q_weight_6 &lt;UINT:q_weight_6&gt; q_weight_7 &lt;UINT:q_weight_7&gt; port &lt;UINT:port&gt;</code> | 添加端口（q_weight_0、q_weight_1、q_weight_2） |
| 383 | <code>rg get qosStrictPriorityOrWeightFairQueue port &lt;UINT:port&gt;</code> | 查询端口（port） |
| 384 | <code>rg add qosInternalPriMapToQueueId intPri &lt;UINT:intPri&gt; queueId &lt;UINT:queueId&gt;</code> | 添加QoS |
| 385 | <code>rg get qosInternalPriMapToQueueId</code> | 查询QoS |
| 386 | <code>rg add qosInternalPriDecisionByWeight weight_of_portBased &lt;UINT:weight_of_portBased&gt; weight_of_dot1q &lt;UINT:weight_of_dot1q&gt; weight_of_dscp &lt;UINT:weight_of_dscp&gt; weight_of_acl &lt;UINT:weight_of_acl&gt; weight_of_lutFwd &lt;UINT:weight_of_lutFwd&gt;  weight_of_saBaed &lt;UINT:weight_of_saBaed&gt; weight_of_vlanBased &lt;UINT:weight_of_vlanBased&gt; weight_of_svlanBased &lt;UINT:weight_of_svlanBased&gt; weight_of_l4Based &lt;UINT:weight_of_l4Based&gt;</code> | 添加端口（weight_of_dot1q、weight_of_dscp、weight_of_acl） |
| 387 | <code>rg get qosInternalPriDecisionByWeight</code> | 查询QoS |
| 388 | <code>rg add qosDscpRemapToInternalPri dscp &lt;UINT:dscp&gt; intPri &lt;UINT:intPri&gt;</code> | 添加QoS（dscp） |
| 389 | <code>rg get qosDscpRemapToInternalPri</code> | 查询QoS |
| 390 | <code>rg add qosPortBasedPriority port &lt;UINT:port&gt; intPri &lt;UINT:intPri&gt;</code> | 添加端口（port） |
| 391 | <code>rg get qosPortBasedPriority</code> | 查询QoS |
| 392 | <code>rg add qosDot1pPriRemapToInternalPri dot1p &lt;UINT:dot1p&gt; intPri &lt;UINT:intPri&gt;</code> | 添加QoS（dot1p） |
| 393 | <code>rg get qosDot1pPriRemapToInternalPri</code> | 查询QoS |
| 394 | <code>rg add qosDscpRemarkEgressPortEnableAndSrcSelect port &lt;UINT:port&gt; enabled &lt;UINT:enabled&gt; source_select &lt;UINT:source_select&gt;</code> | 添加LED（port、enabled、source_select） |
| 395 | <code>rg get qosDscpRemarkEgressPortEnableAndSrcSelect</code> | 查询QoS |
| 396 | <code>rg add qosDscpRemarkByInternalPri intPri &lt;UINT:intPri&gt; remark_dscp &lt;UINT:remark_dscp&gt;</code> | 添加QoS（remark_dscp） |
| 397 | <code>rg get qosDscpRemarkByInternalPri</code> | 查询QoS |
| 398 | <code>rg add qosDscpRemarkByDscp dscp &lt;UINT:dscp&gt; remark_dscp &lt;UINT:remark_dscp&gt;</code> | 添加QoS（dscp、remark_dscp） |
| 399 | <code>rg get qosDscpRemarkByDscp</code> | 查询QoS |
| 400 | <code>rg add qosDot1pPriRemarkByInternalPriEgressPortEnable port &lt;UINT:port&gt; enabled &lt;UINT:enabled&gt;</code> | 添加LED（port、enabled） |
| 401 | <code>rg get qosDot1pPriRemarkByInternalPriEgressPortEnable</code> | 查询QoS |
| 402 | <code>rg add qosDot1pPriRemarkByInternalPri intPri &lt;UINT:intPri&gt; dot1p &lt;UINT:dot1p&gt;</code> | 添加QoS（dot1p） |
| 403 | <code>rg get qosDot1pPriRemarkByInternalPri</code> | 查询QoS |
| 404 | <code>rg show multicastFlow</code> | 显示配置 |
| 405 | <code>rg clear multicastFlow</code> | 清空配置 |
| 406 | <code>rg add multicastFlow entry</code> | 添加表项 |
| 407 | <code>rg get multicastFlow entry &lt;UINT:flow_idx&gt;</code> | 查询表项（flow_idx） |
| 408 | <code>rg del multicastFlow entry &lt;UINT:flow_idx&gt;</code> | 删除表项（flow_idx） |
| 409 | <code>rg set multicastFlow multicast_ipv4_addr &lt;IPV4ADDR:multicast_ipv4_addr&gt; multicast_ipv6_addr &lt;IPV6ADDR:multicast_ipv6_addr&gt; isIPv6 &lt;UINT:isIPv6&gt; port_mask &lt;HEX:port_mask&gt;</code> | 设置端口（multicast_ipv4_addr、multicast_ipv6_addr、port_mask） |
| 410 | <code>rg set multicastFlow multicast_ipv4_addr &lt;IPV4ADDR:multicast_ipv4_addr&gt;  includeMode includeSip &lt;IPV4ADDR:includeSip&gt; port_mask &lt;HEX:port_mask&gt; enRouting &lt;UINT:enRouting&gt;</code> | 设置端口（multicast_ipv4_addr、port_mask） |
| 411 | <code>rg set multicastFlow multicast_ipv4_addr &lt;IPV4ADDR:multicast_ipv4_addr&gt;  excludeMode excludeSip &lt;IPV4ADDR:includeSip&gt; port_mask &lt;HEX:port_mask&gt; enRouting &lt;UINT:enRouting&gt;</code> | 设置端口（multicast_ipv4_addr、port_mask） |
| 412 | <code>rg set multicastFlow multicast_ipv4_addr &lt;IPV4ADDR:multicast_ipv4_addr&gt; multicast_ipv6_addr &lt;IPV6ADDR:multicast_ipv6_addr&gt; isIPv6 &lt;UINT:isIPv6&gt; port_mask &lt;HEX:port_mask&gt; isIVL &lt;UINT:isIVL&gt; vlanId &lt;UINT:vlanId&gt;</code> | 设置端口（multicast_ipv4_addr、multicast_ipv6_addr、port_mask） |
| 413 | <code>rg get portStatus port &lt;UINT:port_idx&gt;</code> | 查询端口（port_idx） |
| 414 | <code>rg add svlanTpid &lt;HEX:tpid&gt;</code> | 添加SVLAN（tpid） |
| 415 | <code>rg get svlanTpid</code> | 查询SVLAN |
| 416 | <code>rg add svlanTpid2 &lt;HEX:tpid&gt;</code> | 添加SVLAN（tpid） |
| 417 | <code>rg get svlanTpid2</code> | 查询SVLAN |
| 418 | <code>rg add svlanTpid2_enable &lt;UINT:enable&gt;</code> | 添加SVLAN（enable） |
| 419 | <code>rg get svlanTpid2_enable</code> | 查询SVLAN |
| 420 | <code>rg add svlanServicePort port &lt;UINT:port&gt; enable &lt;UINT:enable&gt;</code> | 添加端口（port、enable） |
| 421 | <code>rg get svlanServicePort port &lt;UINT:port&gt;</code> | 查询端口（port） |
| 422 | <code>rg get pppoeInterfaceIdleTime interfaceIdx &lt;UINT:interfaceIdx&gt;</code> | 查询配置 |
| 423 | <code>rg show gatewayServicePort</code> | 显示配置 |
| 424 | <code>rg clear gatewayServicePort</code> | 清空配置 |
| 425 | <code>rg add gatewayServicePort entry</code> | 添加表项 |
| 426 | <code>rg get gatewayServicePort entry &lt;UINT:idx&gt;</code> | 查询表项（idx） |
| 427 | <code>rg del gatewayServicePort entry &lt;UINT:idx&gt;</code> | 删除表项（idx） |
| 428 | <code>rg set gatewayServicePort valid &lt;UINT:valid&gt; port_number &lt;UINT:port_number&gt; type &lt;UINT:type&gt;</code> | 设置端口（valid、port_number、type） |
| 429 | <code>rg clear naptFilterAndQos</code> | 清空配置 |
| 430 | <code>rg show naptFilterAndQos</code> | 显示配置 |
| 431 | <code>rg set naptFilterAndQos direction &lt;UINT:direction&gt;</code> | 设置配置（direction） |
| 432 | <code>rg set naptFilterAndQos followDirectionMatch &lt;UINT:followDirectionMatch&gt;</code> | 设置配置 |
| 433 | <code>rg set naptFilterAndQos pattern ingress_src_ipv4_addr &lt;IPV4ADDR:ingress_src_ipv4_addr&gt;</code> | 设置入方向（ingress_src_ipv4_addr） |
| 434 | <code>rg set naptFilterAndQos pattern egress_src_ipv4_addr &lt;IPV4ADDR:egress_src_ipv4_addr&gt;</code> | 设置出方向（egress_src_ipv4_addr） |
| 435 | <code>rg set naptFilterAndQos pattern ingress_dest_ipv4_addr &lt;IPV4ADDR:ingress_dest_ipv4_addr&gt;</code> | 设置入方向（ingress_dest_ipv4_addr） |
| 436 | <code>rg set naptFilterAndQos pattern egress_dest_ipv4_addr &lt;IPV4ADDR:egress_dest_ipv4_addr&gt;</code> | 设置出方向（egress_dest_ipv4_addr） |
| 437 | <code>rg set naptFilterAndQos pattern ingress_src_l4_port &lt;UINT:ingress_src_l4_port&gt;</code> | 设置入方向（ingress_src_l4_port） |
| 438 | <code>rg set naptFilterAndQos pattern egress_src_l4_port &lt;UINT:egress_src_l4_port&gt;</code> | 设置出方向（egress_src_l4_port） |
| 439 | <code>rg set naptFilterAndQos pattern ingress_dest_l4_port &lt;UINT:ingress_dest_l4_port&gt;</code> | 设置入方向（ingress_dest_l4_port） |
| 440 | <code>rg set naptFilterAndQos pattern egress_dest_l4_port &lt;UINT:egress_dest_l4_port&gt;</code> | 设置出方向（egress_dest_l4_port） |
| 441 | <code>rg set naptFilterAndQos pattern ingress_l4_protocal &lt;UINT:ingress_l4_protocal&gt;</code> | 设置入方向（ingress_l4_protocal） |
| 442 | <code>rg set naptFilterAndQos weight &lt;UINT:weight&gt;</code> | 设置配置（weight） |
| 443 | <code>rg set naptFilterAndQos pattern ingress_src_ipv4_addr_range ingress_src_ipv4_addr_range_start &lt;IPV4ADDR:ingress_src_ipv4_addr_range_start&gt; ingress_src_ipv4_addr_range_end &lt;IPV4ADDR:ingress_src_ipv4_addr_range_end&gt;</code> | 设置入方向（ingress_src_ipv4_addr_range_start、ingress_src_ipv4_addr_range_end） |
| 444 | <code>rg set naptFilterAndQos pattern ingress_dest_ipv4_addr_range ingress_dest_ipv4_addr_range_start &lt;IPV4ADDR:ingress_dest_ipv4_addr_range_start&gt; ingress_dest_ipv4_addr_range_end &lt;IPV4ADDR:ingress_dest_ipv4_addr_range_end&gt;</code> | 设置入方向（ingress_dest_ipv4_addr_range_start、ingress_dest_ipv4_addr_range_end） |
| 445 | <code>rg set naptFilterAndQos pattern ingress_src_l4_port_range ingress_src_l4_port_range_start &lt;UINT:ingress_src_l4_port_range_start&gt; ingress_src_l4_port_range_end &lt;UINT:ingress_src_l4_port_range_end&gt;</code> | 设置入方向（ingress_src_l4_port_range_start、ingress_src_l4_port_range_end） |
| 446 | <code>rg set naptFilterAndQos pattern ingress_dest_l4_port_range ingress_dest_l4_port_range_start &lt;UINT:ingress_dest_l4_port_range_start&gt; ingress_dest_l4_port_range_end &lt;UINT:ingress_dest_l4_port_range_end&gt;</code> | 设置入方向（ingress_dest_l4_port_range_start、ingress_dest_l4_port_range_end） |
| 447 | <code>rg set naptFilterAndQos pattern egress_src_ipv4_addr_range egress_src_ipv4_addr_range_start &lt;IPV4ADDR:egress_src_ipv4_addr_range_start&gt; egress_src_ipv4_addr_range_end &lt;IPV4ADDR:egress_src_ipv4_addr_range_end&gt;</code> | 设置出方向（egress_src_ipv4_addr_range_start、egress_src_ipv4_addr_range_end） |
| 448 | <code>rg set naptFilterAndQos pattern egress_dest_ipv4_addr_range egress_dest_ipv4_addr_range_start &lt;IPV4ADDR:egress_dest_ipv4_addr_range_start&gt; egress_dest_ipv4_addr_range_end &lt;IPV4ADDR:egress_dest_ipv4_addr_range_end&gt;</code> | 设置出方向（egress_dest_ipv4_addr_range_start、egress_dest_ipv4_addr_range_end） |
| 449 | <code>rg set naptFilterAndQos pattern egress_src_l4_port_range egress_src_l4_port_range_start &lt;UINT:egress_src_l4_port_range_start&gt; egress_src_l4_port_range_end &lt;UINT:egress_src_l4_port_range_end&gt;</code> | 设置出方向（egress_src_l4_port_range_start、egress_src_l4_port_range_end） |
| 450 | <code>rg set naptFilterAndQos pattern egress_dest_l4_port_range egress_dest_l4_port_range_start &lt;UINT:egress_dest_l4_port_range_start&gt; egress_dest_l4_port_range_end &lt;UINT:egress_dest_l4_port_range_end&gt;</code> | 设置出方向（egress_dest_l4_port_range_start、egress_dest_l4_port_range_end） |
| 451 | <code>rg set naptFilterAndQos pattern ingress_smac &lt;MACADDR:ingress_mac&gt;</code> | 设置入方向（ingress_mac） |
| 452 | <code>rg set naptFilterAndQos pattern egress_dmac &lt;MACADDR:egress_dmac&gt;</code> | 设置出方向（egress_dmac） |
| 453 | <code>rg set naptFilterAndQos action assign_priority &lt;UINT:assign_priority&gt;</code> | 设置动作（assign_priority） |
| 454 | <code>rg set naptFilterAndQos action rate_limit &lt;UINT:rate_limit&gt;</code> | 设置动作（rate_limit） |
| 455 | <code>rg set naptFilterAndQos action sw_trap_to_ps</code> | 设置动作 |
| 456 | <code>rg set naptFilterAndQos action sw_copy_to_ps &lt;UINT:num_copies&gt;</code> | 设置动作（num_copies） |
| 457 | <code>rg set naptFilterAndQos action drop</code> | 设置动作 |
| 458 | <code>rg set naptFilterAndQos action permit</code> | 设置动作 |
| 459 | <code>rg set naptFilterAndQos action packet_count</code> | 设置动作 |
| 460 | <code>rg set naptFilterAndQos action byte_count</code> | 设置动作 |
| 461 | <code>rg set naptFilterAndQos ruleType &lt;UINT:ruleType&gt;</code> | 设置规则 |
| 462 | <code>rg add naptFilterAndQos entry</code> | 添加表项 |
| 463 | <code>rg del naptFilterAndQos entry &lt;UINT:entry_index&gt;</code> | 删除表项（entry_index） |
| 464 | <code>rg get naptFilterAndQos entry &lt;UINT:entry_index&gt;</code> | 查询表项（entry_index） |
| 465 | <code>rg set stpBlockingPortmask port_mask &lt;HEX:portmask&gt;</code> | 设置端口（portmask） |
| 466 | <code>rg get stpBlockingPortmask</code> | 查询生成树 |
| 467 | <code>rg show gponDsBcFilter</code> | 显示PON |
| 468 | <code>rg clear gponDsBcFilter</code> | 清空PON |
| 469 | <code>rg set gponDsBcFilter module &lt;UINT:enable&gt;</code> | 设置PON（enable） |
| 470 | <code>rg get gponDsBcFilter entry &lt;UINT:entry_index&gt;</code> | 查询表项（entry_index） |
| 471 | <code>rg del gponDsBcFilter entry &lt;UINT:entry_index&gt;</code> | 删除表项（entry_index） |
| 472 | <code>rg del gponDsBcFilter entry all</code> | 删除表项 |
| 473 | <code>rg add gponDsBcFilter entry</code> | 添加表项 |
| 474 | <code>rg add gponDsBcFilter entry &lt;UINT:entry_index&gt;</code> | 添加表项（entry_index） |
| 475 | <code>rg set gponDsBcFilter pattern ingress_stream_id &lt;UINT:ingress_stream_id&gt;</code> | 设置入方向（ingress_stream_id） |
| 476 | <code>rg set gponDsBcFilter pattern ingress_stagIf &lt;UINT:ingress_stagIf&gt;</code> | 设置入方向 |
| 477 | <code>rg set gponDsBcFilter pattern ingress_ctagIf &lt;UINT:ingress_ctagIf&gt;</code> | 设置入方向 |
| 478 | <code>rg set gponDsBcFilter pattern ingress_stag_svid &lt;UINT:ingress_stag_svid&gt;</code> | 设置入方向（ingress_stag_svid） |
| 479 | <code>rg set gponDsBcFilter pattern ingress_ctag_cvid &lt;UINT:ingress_ctag_cvid&gt;</code> | 设置入方向（ingress_ctag_cvid） |
| 480 | <code>rg set gponDsBcFilter pattern egress_portmask &lt;HEX:egress_portmask&gt;</code> | 设置出方向（egress_portmask） |
| 481 | <code>rg set gponDsBcFilter action tag_decision &lt;UINT:tag_decision&gt; tag_cvid &lt;UINT:tag_cvid&gt; tag_cpri &lt;UINT:tag_cpri&gt;</code> | 设置动作（tag_decision、tag_cvid、tag_cpri） |
| 482 | <code>rg set gponDsBcFilter action action_type &lt;UINT:action_type&gt;</code> | 设置动作（action_type） |
| 483 | <code>rg set gponDsBcFilter action stag_decision &lt;UINT:stag_decision&gt; tag_svid &lt;UINT:tag_svid&gt; tag_spri &lt;UINT:tag_spri&gt;</code> | 设置动作（stag_decision、tag_svid、tag_spri） |
| 484 | <code>rg del interfaceMibCounter index &lt;UINT:index&gt;</code> | 删除配置（index） |
| 485 | <code>rg get interfaceMibCounter index &lt;UINT:index&gt;</code> | 查询配置（index） |
| 486 | <code>rg set redirectHttpAll disable</code> | 设置配置 |
| 487 | <code>rg set redirectHttpAll enable &lt;INT:enable&gt; pushweb &lt;STRING:pushweb&gt;</code> | 设置配置（enable、pushweb） |
| 488 | <code>rg set redirectHttpAll enable &lt;INT:enable&gt; count &lt;INT:count&gt; pushweb &lt;STRING:pushweb&gt;</code> | 设置配置（enable、count、pushweb） |
| 489 | <code>rg get redirectHttpAll</code> | 查询配置 |
| 490 | <code>rg add redirectHttpURL url &lt;STRING:url&gt; dst_url &lt;STRING:dst_url&gt; count &lt;INT:count&gt;</code> | 添加配置（url、dst_url、count） |
| 491 | <code>rg del redirectHttpURL url &lt;STRING:url&gt;</code> | 删除配置（url） |
| 492 | <code>rg add redirectHttpWhiteList url &lt;STRING:url&gt; keyword &lt;STRING:keyword&gt;</code> | 添加配置（url、keyword） |
| 493 | <code>rg del redirectHttpWhiteList url &lt;STRING:url&gt; keyword &lt;STRING:keyword&gt;</code> | 删除配置（url、keyword） |
| 494 | <code>rg set redirectHttpRsp disable</code> | 设置配置 |
| 495 | <code>rg set redirectHttpRsp enable &lt;INT:enable&gt; statusCode &lt;INT:statusCode&gt; url &lt;STRING:url&gt;</code> | 设置配置（enable、url） |
| 496 | <code>rg get redirectHttpRsp</code> | 查询配置 |
| 497 | <code>rg set redirectHttpCount disable</code> | 设置配置 |
| 498 | <code>rg set redirectHttpCount enable &lt;INT:enable&gt; pushweb &lt;STRING:pushweb&gt;</code> | 设置配置（enable、pushweb） |
| 499 | <code>rg set redirectHttpCount enable &lt;INT:enable&gt; count &lt;INT:count&gt; pushweb &lt;STRING:pushweb&gt;</code> | 设置配置（enable、count、pushweb） |
| 500 | <code>rg set redirectHttpCount enable &lt;INT:enable&gt; count &lt;INT:count&gt; denialSec &lt;INT:denialSec&gt; pushweb &lt;STRING:pushweb&gt;</code> | 设置配置（enable、count、pushweb） |
| 501 | <code>rg get redirectHttpCount</code> | 查询配置 |
| 502 | <code>rg set hostPoliceControl index &lt;UINT:index&gt; mac &lt;MACADDR:mac&gt; mibCountCtrl &lt;UINT:mibCountCtrl&gt; unLimit</code> | 设置配置（index、mac） |
| 503 | <code>rg set hostPoliceControl index &lt;UINT:index&gt; mac &lt;MACADDR:mac&gt; mibCountCtrl &lt;UINT:mibCountCtrl&gt; limitMeterIdx &lt;UINT:limitMeterIdx&gt; ingressLimitCtrl &lt;UINT:ingressLimitCtrl&gt; egressLimitCtrl &lt;UINT:egressLimitCtrl&gt;</code> | 设置入方向（index、mac） |
| 504 | <code>rg get hostPoliceControl index &lt;UINT:index&gt;</code> | 查询配置（index） |
| 505 | <code>rg del hostPoliceLogging index &lt;UINT:index&gt;</code> | 删除配置（index） |
| 506 | <code>rg get hostPoliceLogging index &lt;UINT:index&gt;</code> | 查询配置（index） |
| 507 | <code>rg add staticRoute ip &lt;IPV4ADDR:ip&gt; mask &lt;IPV4ADDR:mask&gt; nexthop &lt;IPV4ADDR:nexthop&gt; nexthopMac &lt;MACADDR:nexthopMac&gt; port &lt;UINT:port&gt;</code> | 添加端口（ip、mask、nexthop） |
| 508 | <code>rg add staticRoute ip &lt;IPV4ADDR:ip&gt; mask &lt;IPV4ADDR:mask&gt; nexthop &lt;IPV4ADDR:nexthop&gt; nexthopMac autolearn</code> | 添加配置（ip、mask、nexthop） |
| 509 | <code>rg add staticRoute ip &lt;IPV4ADDR:ip&gt; mask &lt;IPV4ADDR:mask&gt; localRouteNetif &lt;UINT:localRouteNetif&gt;</code> | 添加配置（ip、mask） |
| 510 | <code>rg add staticRoute ip &lt;IPV4ADDR:ip&gt; mask &lt;IPV4ADDR:mask&gt; localRouteNetif &lt;UINT:localRouteNetif&gt; excludeSubnet</code> | 添加配置（ip、mask） |
| 511 | <code>rg add staticRoute ipv6 &lt;IPV6ADDR:ipv6&gt; mask-length &lt;UINT:mask_length&gt; nexthop &lt;IPV6ADDR:nexthop&gt; nexthopMac &lt;MACADDR:nexthopMac&gt; port &lt;UINT:port&gt;</code> | 添加端口（ipv6、mask_length、nexthop） |
| 512 | <code>rg add staticRoute ipv6 &lt;IPV6ADDR:ipv6&gt; mask-length &lt;UINT:mask_length&gt; nexthop &lt;IPV6ADDR:nexthop&gt; nexthopMac &lt;MACADDR:nexthopMac&gt; port &lt;UINT:port&gt; nexthopNetif &lt;UINT:nexthopNetif&gt;</code> | 添加端口（ipv6、mask_length、nexthop） |
| 513 | <code>rg add staticRoute ipv6 &lt;IPV6ADDR:ipv6&gt; mask-length &lt;UINT:mask_length&gt; nexthop &lt;IPV6ADDR:nexthop&gt; nexthopMac autolearn</code> | 添加配置（ipv6、mask_length、nexthop） |
| 514 | <code>rg add staticRoute ipv6 &lt;IPV6ADDR:ipv6&gt; mask-length &lt;UINT:mask_length&gt; nexthop &lt;IPV6ADDR:nexthop&gt; nexthopMac autolearn nexthopNetif &lt;UINT:nexthopNetif&gt;</code> | 添加配置（ipv6、mask_length、nexthop） |
| 515 | <code>rg add staticRoute ipv6 &lt;IPV6ADDR:ipv6&gt; mask-length &lt;UINT:mask_length&gt; localRouteNetif &lt;UINT:localRouteNetif&gt;</code> | 添加配置（ipv6、mask_length） |
| 516 | <code>rg del staticRoute index &lt;UINT:index&gt;</code> | 删除配置（index） |
| 517 | <code>rg get staticRoute index &lt;UINT:index&gt;</code> | 查询配置（index） |
| 518 | <code>rg add groupMacLimit port_mask &lt;HEX:port_mask&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt;</code> | 添加端口（port_mask） |
| 519 | <code>rg add groupMacLimit port_mask &lt;HEX:port_mask&gt; wlan_idx &lt;UINT:wlan_idx&gt; wlan_dev_mask &lt;HEX:wlan_dev_mask&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt;</code> | 添加端口（port_mask、wlan_idx、wlan_dev_mask） |
| 520 | <code>rg add groupMacLimit unlimit</code> | 添加配置 |
| 521 | <code>rg get groupMacLimit</code> | 查询配置 |
| 522 | <code>rg add vlanGroupMacLimit port &lt;UINT:port&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt;</code> | 添加端口（port） |
| 523 | <code>rg set vlanGroupMacLimit groupIndex &lt;UINT:groupIndex&gt; vlan &lt;UINT:vlanId&gt;</code> | 设置VLAN |
| 524 | <code>rg set vlanGroupMacLimit groupIndex &lt;UINT:groupIndex&gt; vlan untag</code> | 设置VLAN |
| 525 | <code>rg set vlanGroupMacLimit groupIndex &lt;UINT:groupIndex&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt;</code> | 设置VLAN |
| 526 | <code>rg get vlanGroupMacLimit groupIndex &lt;UINT:groupIndex&gt;</code> | 查询VLAN |
| 527 | <code>rg del vlanGroupMacLimit groupIndex &lt;UINT:groupIndex&gt; vlan &lt;UINT:vlanId&gt;</code> | 删除VLAN |
| 528 | <code>rg del vlanGroupMacLimit groupIndex &lt;UINT:groupIndex&gt; vlan untag</code> | 删除VLAN |
| 529 | <code>rg del vlanGroupMacLimit groupIndex &lt;UINT:groupIndex&gt;</code> | 删除VLAN |
| 530 | <code>rg find vlanGroupMacLimit port &lt;UINT:port&gt; vlan &lt;UINT:vlanId&gt;</code> | 执行 rg find vlanGroupMacLimit port <UINT:port> vlan <UINT:vlanId> |
| 531 | <code>rg find vlanGroupMacLimit port &lt;UINT:port&gt; vlan untag</code> | 执行 rg find vlanGroupMacLimit port <UINT:port> vlan untag |
| 532 | <code>rg add flowHiPriEntry ipv6 sipEn &lt;UINT:sipEn&gt; sip &lt;IPV6ADDR:sip&gt; dipEn &lt;UINT:dipEn&gt; dip &lt;IPV6ADDR:dip&gt; sportEn &lt;UINT:sportEn&gt; sport &lt;UINT:sport&gt; dportEn &lt;UINT:dportEn&gt; dport &lt;UINT:dport&gt; l4PortoEn &lt;UINT:l4PortoEn&gt; l4Porto &lt;UINT:l4Porto&gt;</code> | 添加端口（sip、dip、sport） |
| 533 | <code>rg add flowHiPriEntry ipv6 sipEn &lt;UINT:sipEn&gt; sip &lt;IPV6ADDR:sip&gt; dipEn &lt;UINT:dipEn&gt; dip &lt;IPV6ADDR:dip&gt; sportEn &lt;UINT:sportEn&gt; sport &lt;UINT:sport&gt; dportEn &lt;UINT:dportEn&gt; dport &lt;UINT:dport&gt; l4PortoEn &lt;UINT:l4PortoEn&gt; l4Porto &lt;UINT:l4Porto&gt; assignFlowPriEn &lt;UINT:assignFlowPriEn&gt; flowPri &lt;UINT:flowPri&gt;</code> | 添加端口（sip、dip、sport） |
| 534 | <code>rg add flowHiPriEntry ipv4  sipEn &lt;UINT:sipEn&gt; sip &lt;IPV4ADDR:sip&gt; dipEn &lt;UINT:dipEn&gt; dip &lt;IPV4ADDR:dip&gt; sportEn &lt;UINT:sportEn&gt; sport &lt;UINT:sport&gt; dportEn &lt;UINT:dportEn&gt; dport &lt;UINT:dport&gt; l4PortoEn &lt;UINT:l4PortoEn&gt; l4Porto &lt;UINT:l4Porto&gt;</code> | 添加端口（sip、dip、sport） |
| 535 | <code>rg add flowHiPriEntry ipv4  sipEn &lt;UINT:sipEn&gt; sip &lt;IPV4ADDR:sip&gt; dipEn &lt;UINT:dipEn&gt; dip &lt;IPV4ADDR:dip&gt; sportEn &lt;UINT:sportEn&gt; sport &lt;UINT:sport&gt; dportEn &lt;UINT:dportEn&gt; dport &lt;UINT:dport&gt; l4PortoEn &lt;UINT:l4PortoEn&gt; l4Porto &lt;UINT:l4Porto&gt; assignFlowPriEn &lt;UINT:assignFlowPriEn&gt; flowPri &lt;UINT:flowPri&gt;</code> | 添加端口（sip、dip、sport） |
| 536 | <code>rg del flowHiPriEntry index &lt;UINT:index&gt;</code> | 删除配置（index） |
| 537 | <code>rg-asic set ttl-minus state ( enable &#124; disable )</code> | 执行 rg-asic set ttl-minus state ( enable | disable ) |
| 538 | <code>rg-asic get ttl-minus state</code> | 执行 rg-asic get ttl-minus state |
| 539 | <code>rg-asic set ttl-minus state ( enable &#124; disable )</code> | 执行 rg-asic set ttl-minus state ( enable | disable ) |
| 540 | <code>rg-asic get ttl-minus state</code> | 执行 rg-asic get ttl-minus state |
| 541 | <code>rg-asic init</code> | 执行 rg-asic init |
| 542 | <code>rg-asic set netif &lt;UINT:index&gt; gateway-mac &lt;MACADDR:gmac&gt; ip &lt;IPV4ADDR:ip&gt; mtu &lt;UINT:mtu&gt; mtucheck state ( enable &#124; disable ) pppoeact state ( enable &#124; disable ) pppoesid &lt;UINT:sid&gt; denyipv4 state ( enable &#124; disable ) denyipv6 state ( enable &#124; disable ) ingressact &lt;UINT:ingressact&gt; egressact &lt;UINT:egressact&gt; allowpmask  ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none ) allowextpmask ( all &#124; none &#124; &lt;PORT_LIST:ext&gt; )</code> | 执行 rg-asic set netif <UINT:index> gateway-mac <MACADDR:gmac> ip <IPV4ADDR:ip> mtu <UINT:mtu> mtucheck state ( enable | disable ) pppoeact state ( enable | disable ) pppoesid <UINT:sid> denyipv4 state ( enable | disable ) denyipv6 state ( enable | disable ) ingressact <UINT:ingressact> egressact <UINT:egressact> allowpmask  ( <PORT_LIST:ports> | all | none ) allowextpmask ( all | none | <PORT_LIST:ext> ) |
| 543 | <code>rg-asic del netif &lt;UINT:index&gt;</code> | 执行 rg-asic del netif <UINT:index> |
| 544 | <code>rg-asic del flowPath &lt;UINT:index&gt;</code> | 执行 rg-asic del flowPath <UINT:index> |
| 545 | <code>rg-asic add flow path1 out_dmac_trans &lt;UINT:out_dmac_trans&gt; in_intf_idx &lt;UINT:in_intf_idx&gt; in_out_stream_idx_check_act &lt;UINT:in_out_stream_idx_check_act&gt; out_share_meter_act &lt;UINT:out_share_meter_act&gt; out_share_meter_idx &lt;UINT:out_share_meter_idx&gt; in_spa_check &lt;UINT:in_spa_check&gt; in_ctagif &lt;UINT:in_ctagif&gt; in_stagif &lt;UINT:in_stagif&gt; in_pppoeif &lt;UINT:in_pppoeif&gt; out_intf_idx &lt;UINT:out_intf_idx&gt; in_tos &lt;UINT:in_tos&gt; in_protocol &lt;UINT:in_protocol&gt; in_smac_lut_idx &lt;UINT:in_smac_lut_idx&gt; in_dmac_lut_idx &lt;UINT:in_dmac_lut_idx&gt; in_svlan_id &lt;UINT:in_svlan_id&gt; in_cvlan_id &lt;UINT:in_cvlan_id&gt; in_spa &lt;UINT:in_spa&gt; in_ext_spa &lt;UINT:in_ext_spa&gt; in_pppoe_sid &lt;UINT:in_pppoe_sid&gt; out_dmac_idx &lt;UINT:out_dmac_idx&gt; out_svid_format_act &lt;UINT:out_svid_format_act&gt; out_user_priority &lt;UINT:out_user_priority&gt; out_cvid_format_act &lt;UINT:out_cvid_format_act&gt; out_extra_tag_index &lt;UINT:out_extra_tag_index&gt; out_ext_portmask_idx &lt;UINT:out_ext_portmask_idx&gt; out_portmask &lt;UINT:out_portmask&gt; out_spri_format_act &lt;UINT:out_spri_format_act&gt; out_spri &lt;UINT:out_spri&gt; out_svlan_id &lt;UINT:out_svlan_id&gt; out_cpri_format_act &lt;UINT:out_cpri_format_act&gt; out_cpri &lt;UINT:out_cpri&gt; out_cvlan_id &lt;UINT:out_cvlan_id&gt; in_pppoe_sid_check &lt;UINT:in_pppoe_sid_check&gt; in_out_stream_idx &lt;UINT:in_out_stream_idx&gt; out_multiple_act &lt;UINT:out_multiple_act&gt; out_dscp_act &lt;UINT:out_dscp_act&gt; out_dscp &lt;UINT:out_dscp&gt; out_drop &lt;UINT:out_drop&gt; out_egress_cvid_act &lt;UINT:out_egress_cvid_act&gt; out_egress_svid_act &lt;UINT:out_egress_svid_act&gt; out_ctag_format_act &lt;UINT:out_ctag_format_act&gt; out_stag_format_act &lt;UINT:out_stag_format_act&gt; out_user_pri_act &lt;UINT:out_user_pri_act&gt; out_egress_port_to_vid_act &lt;UINT:out_egress_port_to_vid_act&gt; out_smac_trans &lt;UINT:out_smac_trans&gt; out_uc_lut_lookup &lt;UINT:out_uc_lut_lookup&gt; in_tos_check &lt;UINT:in_tos_check&gt; lock &lt;UINT:lock&gt;</code> | 执行 rg-asic add flow path1 out_dmac_trans <UINT:out_dmac_trans> in_intf_idx <UINT:in_intf_idx> in_out_stream_idx_check_act <UINT:in_out_stream_idx_check_act> out_share_meter_act <UINT:out_share_meter_act> out_share_meter_idx <UINT:out_share_meter_idx> in_spa_check <UINT:in_spa_check> in_ctagif <UINT:in_ctagif> in_stagif <UINT:in_stagif> in_pppoeif <UINT:in_pppoeif> out_intf_idx <UINT:out_intf_idx> in_tos <UINT:in_tos> in_protocol <UINT:in_protocol> in_smac_lut_idx <UINT:in_smac_lut_idx> in_dmac_lut_idx <UINT:in_dmac_lut_idx> in_svlan_id <UINT:in_svlan_id> in_cvlan_id <UINT:in_cvlan_id> in_spa <UINT:in_spa> in_ext_spa <UINT:in_ext_spa> in_pppoe_sid <UINT:in_pppoe_sid> out_dmac_idx <UINT:out_dmac_idx> out_svid_format_act <UINT:out_svid_format_act> out_user_priority <UINT:out_user_priority> out_cvid_format_act <UINT:out_cvid_format_act> out_extra_tag_index <UINT:out_extra_tag_index> out_ext_portmask_idx <UINT:out_ext_portmask_idx> out_portmask <UINT:out_portmask> out_spri_format_act <UINT:out_spri_format_act> out_spri <UINT:out_spri> out_svlan_id <UINT:out_svlan_id> out_cpri_format_act <UINT:out_cpri_format_act> out_cpri <UINT:out_cpri> out_cvlan_id <UINT:out_cvlan_id> in_pppoe_sid_check <UINT:in_pppoe_sid_check> in_out_stream_idx <UINT:in_out_stream_idx> out_multiple_act <UINT:out_multiple_act> out_dscp_act <UINT:out_dscp_act> out_dscp <UINT:out_dscp> out_drop <UINT:out_drop> out_egress_cvid_act <UINT:out_egress_cvid_act> out_egress_svid_act <UINT:out_egress_svid_act> out_ctag_format_act <UINT:out_ctag_format_act> out_stag_format_act <UINT:out_stag_format_act> out_user_pri_act <UINT:out_user_pri_act> out_egress_port_to_vid_act <UINT:out_egress_port_to_vid_act> out_smac_trans <UINT:out_smac_trans> out_uc_lut_lookup <UINT:out_uc_lut_lookup> in_tos_check <UINT:in_tos_check> lock <UINT:lock> |
| 546 | <code>rg-asic add flow path2 in_stream_idx_check &lt;UINT:in_stream_idx_check&gt; in_spa_check &lt;UINT:in_spa_check&gt; in_ctagif &lt;UINT:in_ctagif&gt; in_stagif &lt;UINT:in_stagif&gt; in_pppoeif &lt;UINT:in_pppoeif&gt; out_intf_idx &lt;UINT:out_intf_idx&gt; in_tos &lt;UINT:in_tos&gt; in_protocol &lt;UINT:in_protocol&gt; in_smac_lut_idx &lt;UINT:in_smac_lut_idx&gt; in_dmac_lut_idx &lt;UINT:in_dmac_lut_idx&gt; in_svlan_id &lt;UINT:in_svlan_id&gt; in_cvlan_id &lt;UINT:in_cvlan_id&gt; in_spa &lt;UINT:in_spa&gt; in_ext_spa &lt;UINT:in_ext_spa&gt; in_pppoe_sid &lt;UINT:in_pppoe_sid&gt; out_svid_format_act &lt;UINT:out_svid_format_act&gt; out_user_priority &lt;UINT:out_user_priority&gt; out_cvid_format_act &lt;UINT:out_cvid_format_act&gt; out_extra_tag_index &lt;UINT:out_extra_tag_index&gt; out_ext_portmask_idx &lt;UINT:out_ext_portmask_idx&gt; out_portmask &lt;UINT:out_portmask&gt; out_spri_format_act &lt;UINT:out_spri_format_act&gt; out_spri &lt;UINT:out_spri&gt; out_svlan_id &lt;UINT:out_svlan_id&gt; out_cpri_format_act &lt;UINT:out_cpri_format_act&gt; out_cpri &lt;UINT:out_cpri&gt; out_cvlan_id &lt;UINT:out_cvlan_id&gt; in_pppoe_sid_check &lt;UINT:in_pppoe_sid_check&gt; in_stream_idx &lt;UINT:in_stream_idx&gt; out_dscp_act &lt;UINT:out_dscp_act&gt; out_dscp &lt;UINT:out_dscp&gt; out_egress_cvid_act &lt;UINT:out_egress_cvid_act&gt; out_egress_svid_act &lt;UINT:out_egress_svid_act&gt; out_ctag_format_act &lt;UINT:out_ctag_format_act&gt; out_stag_format_act &lt;UINT:out_stag_format_act&gt; out_user_pri_act &lt;UINT:out_user_pri_act&gt; out_egress_port_to_vid_act &lt;UINT:out_egress_port_to_vid_act&gt; out_smac_trans &lt;UINT:out_smac_trans&gt; in_tos_check &lt;UINT:in_tos_check&gt; lock &lt;UINT:lock&gt;</code> | 执行 rg-asic add flow path2 in_stream_idx_check <UINT:in_stream_idx_check> in_spa_check <UINT:in_spa_check> in_ctagif <UINT:in_ctagif> in_stagif <UINT:in_stagif> in_pppoeif <UINT:in_pppoeif> out_intf_idx <UINT:out_intf_idx> in_tos <UINT:in_tos> in_protocol <UINT:in_protocol> in_smac_lut_idx <UINT:in_smac_lut_idx> in_dmac_lut_idx <UINT:in_dmac_lut_idx> in_svlan_id <UINT:in_svlan_id> in_cvlan_id <UINT:in_cvlan_id> in_spa <UINT:in_spa> in_ext_spa <UINT:in_ext_spa> in_pppoe_sid <UINT:in_pppoe_sid> out_svid_format_act <UINT:out_svid_format_act> out_user_priority <UINT:out_user_priority> out_cvid_format_act <UINT:out_cvid_format_act> out_extra_tag_index <UINT:out_extra_tag_index> out_ext_portmask_idx <UINT:out_ext_portmask_idx> out_portmask <UINT:out_portmask> out_spri_format_act <UINT:out_spri_format_act> out_spri <UINT:out_spri> out_svlan_id <UINT:out_svlan_id> out_cpri_format_act <UINT:out_cpri_format_act> out_cpri <UINT:out_cpri> out_cvlan_id <UINT:out_cvlan_id> in_pppoe_sid_check <UINT:in_pppoe_sid_check> in_stream_idx <UINT:in_stream_idx> out_dscp_act <UINT:out_dscp_act> out_dscp <UINT:out_dscp> out_egress_cvid_act <UINT:out_egress_cvid_act> out_egress_svid_act <UINT:out_egress_svid_act> out_ctag_format_act <UINT:out_ctag_format_act> out_stag_format_act <UINT:out_stag_format_act> out_user_pri_act <UINT:out_user_pri_act> out_egress_port_to_vid_act <UINT:out_egress_port_to_vid_act> out_smac_trans <UINT:out_smac_trans> in_tos_check <UINT:in_tos_check> lock <UINT:lock> |
| 547 | <code>rg-asic add flow path3 igr_svid &lt;UINT:igr_svid&gt; igr_cvid &lt;UINT:igr_cvid&gt; lut_da_idx &lt;UINT:lut_da_idx&gt; out_dmac_trans &lt;UINT:out_dmac_trans&gt; in_intf_idx &lt;UINT:in_intf_idx&gt; out_stream_idx_act &lt;UINT:out_stream_idx_act&gt; out_share_meter_act &lt;UINT:out_share_meter_act&gt; out_share_meter_idx &lt;UINT:out_share_meter_idx&gt; in_ipv4_or_ipv6 &lt;UINT:in_ipv4_or_ipv6&gt; in_ctagif &lt;UINT:in_ctagif&gt; in_stagif &lt;UINT:in_stagif&gt; in_pppoeif &lt;UINT:in_pppoeif&gt; out_intf_idx &lt;UINT:out_intf_idx&gt; in_tos &lt;UINT:in_tos&gt; in_src_ipv4_or_ipv6_hash &lt;UINT:in_src_ipv4_or_ipv6_hash&gt; in_dst_ipv4_or_ipv6_hash &lt;UINT:in_dst_ipv4_or_ipv6_hash&gt; in_l4_src_port &lt;UINT:in_l4_src_port&gt; in_l4_dst_port &lt;UINT:in_l4_dst_port&gt; out_dmac_idx &lt;UINT:out_dmac_idx&gt; out_svid_format_act &lt;UINT:out_svid_format_act&gt; out_user_priority &lt;UINT:out_user_priority&gt; out_cvid_format_act &lt;UINT:out_cvid_format_act&gt; out_extra_tag_index &lt;UINT:out_extra_tag_index&gt; out_ext_portmask_idx &lt;UINT:out_ext_portmask_idx&gt; out_portmask &lt;UINT:out_portmask&gt; out_spri_format_act &lt;UINT:out_spri_format_act&gt; out_spri &lt;UINT:out_spri&gt; out_svlan_id &lt;UINT:out_svlan_id&gt; out_cpri_format_act &lt;UINT:out_cpri_format_act&gt; out_cpri &lt;UINT:out_cpri&gt; out_cvlan_id &lt;UINT:out_cvlan_id&gt; in_pppoe_sid_check &lt;UINT:in_pppoe_sid_check&gt; out_stream_idx &lt;UINT:out_stream_idx&gt; out_multiple_act &lt;UINT:out_multiple_act&gt; out_dscp_act &lt;UINT:out_dscp_act&gt; out_dscp &lt;UINT:out_dscp&gt; out_drop &lt;UINT:out_drop&gt; out_egress_cvid_act &lt;UINT:out_egress_cvid_act&gt; out_egress_svid_act &lt;UINT:out_egress_svid_act&gt; out_ctag_format_act &lt;UINT:out_ctag_format_act&gt; out_stag_format_act &lt;UINT:out_stag_format_act&gt; out_user_pri_act &lt;UINT:out_user_pri_act&gt; out_egress_port_to_vid_act &lt;UINT:out_egress_port_to_vid_act&gt; out_smac_trans &lt;UINT:out_smac_trans&gt; out_uc_lut_lookup &lt;UINT:out_uc_lut_lookup&gt; in_l4proto &lt;UINT:in_l4proto&gt; in_tos_check &lt;UINT:in_tos_check&gt; lock &lt;UINT:lock&gt;</code> | 执行 rg-asic add flow path3 igr_svid <UINT:igr_svid> igr_cvid <UINT:igr_cvid> lut_da_idx <UINT:lut_da_idx> out_dmac_trans <UINT:out_dmac_trans> in_intf_idx <UINT:in_intf_idx> out_stream_idx_act <UINT:out_stream_idx_act> out_share_meter_act <UINT:out_share_meter_act> out_share_meter_idx <UINT:out_share_meter_idx> in_ipv4_or_ipv6 <UINT:in_ipv4_or_ipv6> in_ctagif <UINT:in_ctagif> in_stagif <UINT:in_stagif> in_pppoeif <UINT:in_pppoeif> out_intf_idx <UINT:out_intf_idx> in_tos <UINT:in_tos> in_src_ipv4_or_ipv6_hash <UINT:in_src_ipv4_or_ipv6_hash> in_dst_ipv4_or_ipv6_hash <UINT:in_dst_ipv4_or_ipv6_hash> in_l4_src_port <UINT:in_l4_src_port> in_l4_dst_port <UINT:in_l4_dst_port> out_dmac_idx <UINT:out_dmac_idx> out_svid_format_act <UINT:out_svid_format_act> out_user_priority <UINT:out_user_priority> out_cvid_format_act <UINT:out_cvid_format_act> out_extra_tag_index <UINT:out_extra_tag_index> out_ext_portmask_idx <UINT:out_ext_portmask_idx> out_portmask <UINT:out_portmask> out_spri_format_act <UINT:out_spri_format_act> out_spri <UINT:out_spri> out_svlan_id <UINT:out_svlan_id> out_cpri_format_act <UINT:out_cpri_format_act> out_cpri <UINT:out_cpri> out_cvlan_id <UINT:out_cvlan_id> in_pppoe_sid_check <UINT:in_pppoe_sid_check> out_stream_idx <UINT:out_stream_idx> out_multiple_act <UINT:out_multiple_act> out_dscp_act <UINT:out_dscp_act> out_dscp <UINT:out_dscp> out_drop <UINT:out_drop> out_egress_cvid_act <UINT:out_egress_cvid_act> out_egress_svid_act <UINT:out_egress_svid_act> out_ctag_format_act <UINT:out_ctag_format_act> out_stag_format_act <UINT:out_stag_format_act> out_user_pri_act <UINT:out_user_pri_act> out_egress_port_to_vid_act <UINT:out_egress_port_to_vid_act> out_smac_trans <UINT:out_smac_trans> out_uc_lut_lookup <UINT:out_uc_lut_lookup> in_l4proto <UINT:in_l4proto> in_tos_check <UINT:in_tos_check> lock <UINT:lock> |
| 548 | <code>rg-asic add flow path4 igr_svid &lt;UINT:igr_svid&gt; igr_cvid &lt;UINT:igr_cvid&gt; lut_da_idx &lt;UINT:lut_da_idx&gt; in_intf_idx &lt;UINT:in_intf_idx&gt; in_ipv4_or_ipv6 &lt;UINT:in_ipv4_or_ipv6&gt; in_ctagif &lt;UINT:in_ctagif&gt; in_stagif &lt;UINT:in_stagif&gt; in_pppoeif &lt;UINT:in_pppoeif&gt; out_intf_idx &lt;UINT:out_intf_idx&gt; in_tos &lt;UINT:in_tos&gt; in_src_ipv4_or_ipv6_hash &lt;UINT:in_src_ipv4_or_ipv6_hash&gt; in_dst_ipv4_or_ipv6_hash &lt;UINT:in_dst_ipv4_or_ipv6_hash&gt; in_l4_src_port &lt;UINT:in_l4_src_port&gt; in_l4_dst_port &lt;UINT:in_l4_dst_port&gt; out_svid_format_act &lt;UINT:out_svid_format_act&gt; out_user_priority &lt;UINT:out_user_priority&gt; out_cvid_format_act &lt;UINT:out_cvid_format_act&gt; out_extra_tag_index &lt;UINT:out_extra_tag_index&gt; out_ext_portmask_idx &lt;UINT:out_ext_portmask_idx&gt; out_portmask &lt;UINT:out_portmask&gt; out_spri_format_act &lt;UINT:out_spri_format_act&gt; out_spri &lt;UINT:out_spri&gt; out_svlan_id &lt;UINT:out_svlan_id&gt; out_cpri_format_act &lt;UINT:out_cpri_format_act&gt; out_cpri &lt;UINT:out_cpri&gt; out_cvlan_id &lt;UINT:out_cvlan_id&gt; in_pppoe_sid_check &lt;UINT:in_pppoe_sid_check&gt; out_dscp_act &lt;UINT:out_dscp_act&gt; out_dscp &lt;UINT:out_dscp&gt; out_egress_cvid_act &lt;UINT:out_egress_cvid_act&gt; out_egress_svid_act &lt;UINT:out_egress_svid_act&gt; out_ctag_format_act &lt;UINT:out_ctag_format_act&gt; out_stag_format_act &lt;UINT:out_stag_format_act&gt; out_user_pri_act &lt;UINT:out_user_pri_act&gt; out_egress_port_to_vid_act &lt;UINT:out_egress_port_to_vid_act&gt; out_smac_trans &lt;UINT:out_smac_trans&gt; in_l4proto &lt;UINT:in_l4proto&gt; in_tos_check &lt;UINT:in_tos_check&gt; lock &lt;UINT:lock&gt;</code> | 执行 rg-asic add flow path4 igr_svid <UINT:igr_svid> igr_cvid <UINT:igr_cvid> lut_da_idx <UINT:lut_da_idx> in_intf_idx <UINT:in_intf_idx> in_ipv4_or_ipv6 <UINT:in_ipv4_or_ipv6> in_ctagif <UINT:in_ctagif> in_stagif <UINT:in_stagif> in_pppoeif <UINT:in_pppoeif> out_intf_idx <UINT:out_intf_idx> in_tos <UINT:in_tos> in_src_ipv4_or_ipv6_hash <UINT:in_src_ipv4_or_ipv6_hash> in_dst_ipv4_or_ipv6_hash <UINT:in_dst_ipv4_or_ipv6_hash> in_l4_src_port <UINT:in_l4_src_port> in_l4_dst_port <UINT:in_l4_dst_port> out_svid_format_act <UINT:out_svid_format_act> out_user_priority <UINT:out_user_priority> out_cvid_format_act <UINT:out_cvid_format_act> out_extra_tag_index <UINT:out_extra_tag_index> out_ext_portmask_idx <UINT:out_ext_portmask_idx> out_portmask <UINT:out_portmask> out_spri_format_act <UINT:out_spri_format_act> out_spri <UINT:out_spri> out_svlan_id <UINT:out_svlan_id> out_cpri_format_act <UINT:out_cpri_format_act> out_cpri <UINT:out_cpri> out_cvlan_id <UINT:out_cvlan_id> in_pppoe_sid_check <UINT:in_pppoe_sid_check> out_dscp_act <UINT:out_dscp_act> out_dscp <UINT:out_dscp> out_egress_cvid_act <UINT:out_egress_cvid_act> out_egress_svid_act <UINT:out_egress_svid_act> out_ctag_format_act <UINT:out_ctag_format_act> out_stag_format_act <UINT:out_stag_format_act> out_user_pri_act <UINT:out_user_pri_act> out_egress_port_to_vid_act <UINT:out_egress_port_to_vid_act> out_smac_trans <UINT:out_smac_trans> in_l4proto <UINT:in_l4proto> in_tos_check <UINT:in_tos_check> lock <UINT:lock> |
| 549 | <code>rg-asic add flow path5 igr_svid &lt;UINT:igr_svid&gt; igr_cvid &lt;UINT:igr_cvid&gt; in_intf_idx &lt;UINT:in_intf_idx&gt; out_stream_idx_act &lt;UINT:out_stream_idx_act&gt; out_share_meter_act &lt;UINT:out_share_meter_act&gt; out_share_meter_idx &lt;UINT:out_share_meter_idx&gt; in_ipv4_or_ipv6 &lt;UINT:in_ipv4_or_ipv6&gt; in_ctagif &lt;UINT:in_ctagif&gt; in_stagif &lt;UINT:in_stagif&gt; in_pppoeif &lt;UINT:in_pppoeif&gt; out_intf_idx &lt;UINT:out_intf_idx&gt; in_tos &lt;UINT:in_tos&gt; in_src_ipv4_or_ipv6_hash &lt;UINT:in_src_ipv4_or_ipv6_hash&gt; in_out_dst_ipv4_or_in_ipv6_hash &lt;UINT:in_out_dst_ipv4_or_in_ipv6_hash&gt; in_l4_src_port &lt;UINT:in_l4_src_port&gt; in_l4_dst_port &lt;UINT:in_l4_dst_port&gt; out_dmac_idx &lt;UINT:out_dmac_idx&gt; out_svid_format_act &lt;UINT:out_svid_format_act&gt; out_user_priority &lt;UINT:out_user_priority&gt; out_cvid_format_act &lt;UINT:out_cvid_format_act&gt; out_extra_tag_index &lt;UINT:out_extra_tag_index&gt; out_l4_port &lt;UINT:out_l4_port&gt; out_spri_format_act &lt;UINT:out_spri_format_act&gt; out_spri &lt;UINT:out_spri&gt; out_svlan_id &lt;UINT:out_svlan_id&gt; out_cpri_format_act &lt;UINT:out_cpri_format_act&gt; out_cpri &lt;UINT:out_cpri&gt; out_cvlan_id &lt;UINT:out_cvlan_id&gt; out_l4_direction &lt;UINT:out_l4_direction&gt; out_stream_idx &lt;UINT:out_stream_idx&gt; out_l4_act &lt;UINT:out_l4_act&gt; out_dscp_act &lt;UINT:out_dscp_act&gt; out_dscp &lt;UINT:out_dscp&gt; out_drop &lt;UINT:out_drop&gt; out_egress_cvid_act &lt;UINT:out_egress_cvid_act&gt; out_egress_svid_act &lt;UINT:out_egress_svid_act&gt; out_ctag_format_act &lt;UINT:out_ctag_format_act&gt; out_stag_format_act &lt;UINT:out_stag_format_act&gt; out_user_pri_act &lt;UINT:out_user_pri_act&gt; out_egress_port_to_vid_act &lt;UINT:out_egress_port_to_vid_act&gt; in_l4proto &lt;UINT:in_l4proto&gt; in_tos_check &lt;UINT:in_tos_check&gt; lock &lt;UINT:lock&gt;</code> | 执行 rg-asic add flow path5 igr_svid <UINT:igr_svid> igr_cvid <UINT:igr_cvid> in_intf_idx <UINT:in_intf_idx> out_stream_idx_act <UINT:out_stream_idx_act> out_share_meter_act <UINT:out_share_meter_act> out_share_meter_idx <UINT:out_share_meter_idx> in_ipv4_or_ipv6 <UINT:in_ipv4_or_ipv6> in_ctagif <UINT:in_ctagif> in_stagif <UINT:in_stagif> in_pppoeif <UINT:in_pppoeif> out_intf_idx <UINT:out_intf_idx> in_tos <UINT:in_tos> in_src_ipv4_or_ipv6_hash <UINT:in_src_ipv4_or_ipv6_hash> in_out_dst_ipv4_or_in_ipv6_hash <UINT:in_out_dst_ipv4_or_in_ipv6_hash> in_l4_src_port <UINT:in_l4_src_port> in_l4_dst_port <UINT:in_l4_dst_port> out_dmac_idx <UINT:out_dmac_idx> out_svid_format_act <UINT:out_svid_format_act> out_user_priority <UINT:out_user_priority> out_cvid_format_act <UINT:out_cvid_format_act> out_extra_tag_index <UINT:out_extra_tag_index> out_l4_port <UINT:out_l4_port> out_spri_format_act <UINT:out_spri_format_act> out_spri <UINT:out_spri> out_svlan_id <UINT:out_svlan_id> out_cpri_format_act <UINT:out_cpri_format_act> out_cpri <UINT:out_cpri> out_cvlan_id <UINT:out_cvlan_id> out_l4_direction <UINT:out_l4_direction> out_stream_idx <UINT:out_stream_idx> out_l4_act <UINT:out_l4_act> out_dscp_act <UINT:out_dscp_act> out_dscp <UINT:out_dscp> out_drop <UINT:out_drop> out_egress_cvid_act <UINT:out_egress_cvid_act> out_egress_svid_act <UINT:out_egress_svid_act> out_ctag_format_act <UINT:out_ctag_format_act> out_stag_format_act <UINT:out_stag_format_act> out_user_pri_act <UINT:out_user_pri_act> out_egress_port_to_vid_act <UINT:out_egress_port_to_vid_act> in_l4proto <UINT:in_l4proto> in_tos_check <UINT:in_tos_check> lock <UINT:lock> |
| 550 | <code>rg-asic add flow path6 igr_svid &lt;UINT:igr_svid&gt; igr_cvid &lt;UINT:igr_cvid&gt; in_intf_idx &lt;UINT:in_intf_idx&gt; in_l4_src_port_check &lt;UINT:in_l4_src_port_check&gt; in_l4_dst_port_check &lt;UINT:in_l4_dst_port_check&gt; in_l2tp_tunnel_id_check &lt;UINT:in_l2tp_tunnel_id_check&gt; in_l2tp_session_id_check &lt;UINT:in_l2tp_session_id_check&gt; in_src_mac_check &lt;UINT:in_src_mac_check&gt; in_dst_mac_check &lt;UINT:in_dst_mac_check&gt; in_src_ip_check &lt;UINT:in_src_ip_check&gt; in_dst_ip_check &lt;UINT:in_dst_ip_check&gt; in_dsliteif &lt;UINT:in_dsliteif&gt; in_ctagif &lt;UINT:in_ctagif&gt; in_stagif &lt;UINT:in_stagif&gt; in_pppoeif &lt;UINT:in_pppoeif&gt; in_l2tpif &lt;UINT:in_l2tpif&gt; in_pptpif &lt;UINT:in_pptpif&gt; in_pppoe_sid_check &lt;UINT:in_pppoe_sid_check&gt; in_tos &lt;UINT:in_tos&gt; in_src_ipv4_or_ipv6_hash &lt;UINT:in_src_ipv4_or_ipv6_hash&gt; in_dst_ipv4_or_ipv6_hash &lt;UINT:in_dst_ipv4_or_ipv6_hash&gt; in_l4_src_port &lt;UINT:in_l4_src_port&gt; in_l4_dst_port &lt;UINT:in_l4_dst_port&gt; in_protocol &lt;UINT:in_protocol&gt; in_smac_lut_idx &lt;UINT:in_smac_lut_idx&gt; in_dmac_lut_idx &lt;UINT:in_dmac_lut_idx&gt; in_l2tp_tunnel_id &lt;UINT:in_l2tp_tunnel_id&gt; in_l2tp_session_id_or_in_gre_call_id &lt;UINT:in_l2tp_session_id_or_in_gre_call_id&gt; in_pppoe_sid &lt;UINT:in_pppoe_sid&gt; out_drop &lt;UINT:out_drop&gt; in_gre_call_id_check &lt;UINT:in_gre_call_id_check&gt; in_tos_check &lt;UINT:in_tos_check&gt; lock &lt;UINT:lock&gt;</code> | 执行 rg-asic add flow path6 igr_svid <UINT:igr_svid> igr_cvid <UINT:igr_cvid> in_intf_idx <UINT:in_intf_idx> in_l4_src_port_check <UINT:in_l4_src_port_check> in_l4_dst_port_check <UINT:in_l4_dst_port_check> in_l2tp_tunnel_id_check <UINT:in_l2tp_tunnel_id_check> in_l2tp_session_id_check <UINT:in_l2tp_session_id_check> in_src_mac_check <UINT:in_src_mac_check> in_dst_mac_check <UINT:in_dst_mac_check> in_src_ip_check <UINT:in_src_ip_check> in_dst_ip_check <UINT:in_dst_ip_check> in_dsliteif <UINT:in_dsliteif> in_ctagif <UINT:in_ctagif> in_stagif <UINT:in_stagif> in_pppoeif <UINT:in_pppoeif> in_l2tpif <UINT:in_l2tpif> in_pptpif <UINT:in_pptpif> in_pppoe_sid_check <UINT:in_pppoe_sid_check> in_tos <UINT:in_tos> in_src_ipv4_or_ipv6_hash <UINT:in_src_ipv4_or_ipv6_hash> in_dst_ipv4_or_ipv6_hash <UINT:in_dst_ipv4_or_ipv6_hash> in_l4_src_port <UINT:in_l4_src_port> in_l4_dst_port <UINT:in_l4_dst_port> in_protocol <UINT:in_protocol> in_smac_lut_idx <UINT:in_smac_lut_idx> in_dmac_lut_idx <UINT:in_dmac_lut_idx> in_l2tp_tunnel_id <UINT:in_l2tp_tunnel_id> in_l2tp_session_id_or_in_gre_call_id <UINT:in_l2tp_session_id_or_in_gre_call_id> in_pppoe_sid <UINT:in_pppoe_sid> out_drop <UINT:out_drop> in_gre_call_id_check <UINT:in_gre_call_id_check> in_tos_check <UINT:in_tos_check> lock <UINT:lock> |
| 551 | <code>rg-asic get flow { &lt;UINT:flow_idx&gt; }</code> | 执行 rg-asic get flow { <UINT:flow_idx> } |
| 552 | <code>rg-asic get netif { &lt;UINT:netif_idx&gt; }</code> | 执行 rg-asic get netif { <UINT:netif_idx> } |
| 553 | <code>rg-asic set ttl-minus state ( enable &#124; disable )</code> | 执行 rg-asic set ttl-minus state ( enable | disable ) |
| 554 | <code>rg-asic get ttl-minus state</code> | 执行 rg-asic get ttl-minus state |

## rg_acl（208 条）

RG（路由引擎）侧 ACL，用于 L3 报文的过滤与策略，字段与动作比 L2 ACL 更贴近五元组。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>rg show acl-filter</code> | 显示配置 |
| 2 | <code>rg clear acl-filter</code> | 清空配置 |
| 3 | <code>rg add acl-filter entry</code> | 添加表项 |
| 4 | <code>rg get acl-filter entry &lt;UINT:entry_index&gt;</code> | 查询表项（entry_index） |
| 5 | <code>rg del acl-filter entry &lt;UINT:entry_index&gt;</code> | 删除表项（entry_index） |
| 6 | <code>rg set acl-filter fwding_type_and_direction &lt;UINT:fwding_type_and_direction&gt;</code> | 设置配置（fwding_type_and_direction） |
| 7 | <code>rg set acl-filter acl_weight &lt;INT:acl_weight&gt;</code> | 设置配置（acl_weight） |
| 8 | <code>rg set acl-filter pattern ingress_port_mask &lt;HEX:portmask&gt;</code> | 设置入方向（portmask） |
| 9 | <code>rg set acl-filter pattern ingress_dscp &lt;UINT:dscp&gt;</code> | 设置入方向（dscp） |
| 10 | <code>rg set acl-filter pattern ingress_tos &lt;UINT:tos&gt;</code> | 设置入方向（tos） |
| 11 | <code>rg set acl-filter pattern ingress_ipv6_dscp &lt;UINT:dscp&gt;</code> | 设置入方向（dscp） |
| 12 | <code>rg set acl-filter pattern ingress_ipv6_tc &lt;UINT:tc&gt;</code> | 设置入方向（tc） |
| 13 | <code>rg set acl-filter pattern ingress_intf_idx &lt;UINT:igr_intf&gt;</code> | 设置入方向（igr_intf） |
| 14 | <code>rg set acl-filter pattern egress_intf_idx &lt;UINT:egr_intf&gt;</code> | 设置出方向（egr_intf） |
| 15 | <code>rg set acl-filter pattern ingress_stream_id &lt;UINT:stream_id&gt;</code> | 设置入方向（stream_id） |
| 16 | <code>rg set acl-filter pattern ingress_ipv4_tagif &lt;UINT:ingress_ipv4_tagif&gt;</code> | 设置入方向（ingress_ipv4_tagif） |
| 17 | <code>rg set acl-filter pattern ingress_ipv6_tagif &lt;UINT:ingress_ipv6_tagif&gt;</code> | 设置入方向（ingress_ipv6_tagif） |
| 18 | <code>rg set acl-filter pattern ingress_ethertype &lt;HEX:ethtype&gt;</code> | 设置入方向（ethtype） |
| 19 | <code>rg set acl-filter pattern ingress_ctag_vid &lt;UINT:vid&gt;</code> | 设置入方向（vid） |
| 20 | <code>rg set acl-filter pattern ingress_ctag_pri &lt;UINT:pri&gt;</code> | 设置入方向（pri） |
| 21 | <code>rg set acl-filter pattern ingress_ctag_cfi &lt;UINT:cfi&gt;</code> | 设置入方向（cfi） |
| 22 | <code>rg set acl-filter pattern egress_ctag_vid &lt;UINT:vid&gt;</code> | 设置出方向（vid） |
| 23 | <code>rg set acl-filter pattern egress_ctag_vid_mask &lt;HEX:vid_mask&gt;</code> | 设置出方向（vid_mask） |
| 24 | <code>rg set acl-filter pattern egress_ctag_pri &lt;UINT:pri&gt;</code> | 设置出方向（pri） |
| 25 | <code>rg set acl-filter pattern egress_ip4mc_if &lt;UINT:egress_ip4mc_if&gt;</code> | 设置出方向（egress_ip4mc_if） |
| 26 | <code>rg set acl-filter pattern egress_ip6mc_if &lt;UINT:egress_ip6mc_if&gt;</code> | 设置出方向（egress_ip6mc_if） |
| 27 | <code>rg set acl-filter pattern ingress_smac &lt;MACADDR:smac&gt;</code> | 设置入方向（smac） |
| 28 | <code>rg set acl-filter pattern ingress_dmac &lt;MACADDR:dmac&gt;</code> | 设置入方向（dmac） |
| 29 | <code>rg set acl-filter pattern egress_smac &lt;MACADDR:smac&gt;</code> | 设置出方向（smac） |
| 30 | <code>rg set acl-filter pattern egress_dmac &lt;MACADDR:dmac&gt;</code> | 设置出方向（dmac） |
| 31 | <code>rg set acl-filter pattern ingress_src_ipv4_addr_start &lt;IPV4ADDR:igr_sip_low_bound&gt; ingress_src_ipv4_addr_end &lt;IPV4ADDR:igr_sip_up_bound&gt;</code> | 设置入方向（igr_sip_low_bound、igr_sip_up_bound） |
| 32 | <code>rg set acl-filter pattern ingress_dest_ipv4_addr_start  &lt;IPV4ADDR:igr_dip_low_bound&gt; ingress_dest_ipv4_addr_end  &lt;IPV4ADDR:igr_dip_up_bound&gt;</code> | 设置入方向（igr_dip_low_bound、igr_dip_up_bound） |
| 33 | <code>rg set acl-filter pattern ingress_src_ipv6_addr_start  &lt;IPV6ADDR:igr_sip6_low_bound&gt; ingress_src_ipv6_addr_end &lt;IPV6ADDR:igr_sip6_up_bound&gt;</code> | 设置入方向（igr_sip6_low_bound、igr_sip6_up_bound） |
| 34 | <code>rg set acl-filter pattern ingress_src_ipv6_addr  &lt;IPV6ADDR:ingress_src_ipv6_addr&gt;</code> | 设置入方向（ingress_src_ipv6_addr） |
| 35 | <code>rg set acl-filter pattern ingress_src_ipv6_addr_mask  &lt;IPV6ADDR:ingress_src_ipv6_addr_mask&gt;</code> | 设置入方向（ingress_src_ipv6_addr_mask） |
| 36 | <code>rg set acl-filter pattern ingress_dest_ipv6_addr_start &lt;IPV6ADDR:igr_dip6_low_bound&gt; ingress_dest_ipv6_addr_end &lt;IPV6ADDR:igr_sip6_up_bound&gt;</code> | 设置入方向（igr_dip6_low_bound、igr_sip6_up_bound） |
| 37 | <code>rg set acl-filter pattern ingress_dest_ipv6_addr  &lt;IPV6ADDR:ingress_dest_ipv6_addr&gt;</code> | 设置入方向（ingress_dest_ipv6_addr） |
| 38 | <code>rg set acl-filter pattern ingress_dest_ipv6_addr_mask  &lt;IPV6ADDR:ingress_dest_ipv6_addr_mask&gt;</code> | 设置入方向（ingress_dest_ipv6_addr_mask） |
| 39 | <code>rg set acl-filter pattern ingress_src_l4_port_start &lt;UINT:igr_l4sport_low_bound&gt; ingress_src_l4_port_end &lt;UINT:igr_l4sport_up_bound&gt;</code> | 设置入方向（igr_l4sport_low_bound、igr_l4sport_up_bound） |
| 40 | <code>rg set acl-filter pattern ingress_dest_l4_port_start &lt;UINT:igr_l4dport_low_bound&gt; ingress_dest_l4_port_end &lt;UINT:igr_l4dport_up_bound&gt;</code> | 设置入方向（igr_l4dport_low_bound、igr_l4dport_up_bound） |
| 41 | <code>rg set acl-filter pattern egress_src_ipv4_addr_start &lt;IPV4ADDR:egr_sip_low_bound&gt; egress_src_ipv4_addr_end &lt;IPV4ADDR:egr_sip_up_bound&gt;</code> | 设置出方向（egr_sip_low_bound、egr_sip_up_bound） |
| 42 | <code>rg set acl-filter pattern egress_dest_ipv4_addr_start &lt;IPV4ADDR:egr_dip_low_bound&gt; egress_dest_ipv4_addr_end &lt;IPV4ADDR:egr_dip_up_bound&gt;</code> | 设置出方向（egr_dip_low_bound、egr_dip_up_bound） |
| 43 | <code>rg set acl-filter pattern egress_src_l4_port_start &lt;UINT:egr_l4sport_low_bound&gt; egress_src_l4_port_end &lt;UINT:egr_l4sport_up_bound&gt;</code> | 设置出方向（egr_l4sport_low_bound、egr_l4sport_up_bound） |
| 44 | <code>rg set acl-filter pattern egress_dest_l4_port_start &lt;UINT:egr_l4dport_low_bound&gt; egress_dest_l4_port_end &lt;UINT:igr_l4dport_up_bound&gt;</code> | 设置出方向（egr_l4dport_low_bound、igr_l4dport_up_bound） |
| 45 | <code>rg set acl-filter pattern ingress_l4_protocal &lt;UINT:protocal&gt;</code> | 设置入方向（protocal） |
| 46 | <code>rg set acl-filter pattern ingress_l4_protocal_value &lt;HEX:protocal&gt;</code> | 设置入方向（protocal） |
| 47 | <code>rg set acl-filter pattern ingress_port_idx &lt;UINT:ingress_port_idx&gt;</code> | 设置入方向（ingress_port_idx） |
| 48 | <code>rg set acl-filter pattern egress_port_idx &lt;UINT:egress_port_idx&gt;</code> | 设置出方向（egress_port_idx） |
| 49 | <code>rg set acl-filter pattern internal_pri &lt;UINT:internal_pri&gt;</code> | 设置配置（internal_pri） |
| 50 | <code>rg set acl-filter pattern ingress_stag_vid &lt;UINT:ingress_stag_vid&gt;</code> | 设置入方向（ingress_stag_vid） |
| 51 | <code>rg set acl-filter pattern ingress_stag_pri &lt;UINT:ingress_stag_pri&gt;</code> | 设置入方向（ingress_stag_pri） |
| 52 | <code>rg set acl-filter pattern ingress_stag_dei &lt;UINT:ingress_stag_dei&gt;</code> | 设置入方向（ingress_stag_dei） |
| 53 | <code>rg set acl-filter pattern ingress_stagIf &lt;UINT:ingress_stagIf&gt;</code> | 设置入方向 |
| 54 | <code>rg set acl-filter pattern ingress_ctagIf &lt;UINT:ingress_ctagIf&gt;</code> | 设置入方向 |
| 55 | <code>rg set acl-filter pattern ingress_ipv6_flow_label &lt;UINT:ingress_ipv6_flow_label&gt;</code> | 设置入方向（ingress_ipv6_flow_label） |
| 56 | <code>rg set acl-filter pattern ingress_tcp_flags &lt;UINT:ingress_tcp_flags&gt;</code> | 设置入方向（ingress_tcp_flags） |
| 57 | <code>rg set acl-filter pattern ingress_tcp_flags_mask &lt;UINT:ingress_tcp_flags_mask&gt;</code> | 设置入方向（ingress_tcp_flags_mask） |
| 58 | <code>rg set acl-filter pattern ingress_packet_length_start &lt;UINT:ingress_packet_length_start&gt; ingress_packet_length_end &lt;UINT:ingress_packet_length_end&gt;</code> | 设置入方向（ingress_packet_length_start、ingress_packet_length_end） |
| 59 | <code>rg set acl-filter pattern ingress_wlanDevMask &lt;UINT:ingress_wlanDevMask&gt;</code> | 设置入方向 |
| 60 | <code>rg set acl-filter pattern egress_wlanDevMask &lt;UINT:egress_wlanDevMask&gt;</code> | 设置出方向 |
| 61 | <code>rg set acl-filter pattern ingress_smac_mask &lt;MACADDR:smac_mask&gt;</code> | 设置入方向（smac_mask） |
| 62 | <code>rg set acl-filter pattern ingress_dmac_mask &lt;MACADDR:dmac_mask&gt;</code> | 设置入方向（dmac_mask） |
| 63 | <code>rg set acl-filter pattern ingress_ethertype_mask &lt;HEX:ethtype_mask&gt;</code> | 设置入方向（ethtype_mask） |
| 64 | <code>rg set acl-filter pattern ingress_stream_id_mask &lt;HEX:stream_id_mask&gt;</code> | 设置入方向（stream_id_mask） |
| 65 | <code>rg set acl-filter pattern ingress_port_idx_mask &lt;HEX:ingress_port_idx_mask&gt;</code> | 设置入方向（ingress_port_idx_mask） |
| 66 | <code>rg set acl-filter pattern egress_port_idx_mask &lt;HEX:egress_port_idx_mask&gt;</code> | 设置出方向（egress_port_idx_mask） |
| 67 | <code>rg set acl-filter pattern not ingress_port_mask</code> | 设置入方向 |
| 68 | <code>rg set acl-filter pattern not ingress_dscp</code> | 设置入方向 |
| 69 | <code>rg set acl-filter pattern not ingress_ipv6_dscp</code> | 设置入方向 |
| 70 | <code>rg set acl-filter pattern not ingress_intf_idx</code> | 设置入方向 |
| 71 | <code>rg set acl-filter pattern not egress_intf_idx</code> | 设置出方向 |
| 72 | <code>rg set acl-filter pattern not ingress_stream_id</code> | 设置入方向 |
| 73 | <code>rg set acl-filter pattern not ingress_ipv4_tagif</code> | 设置入方向 |
| 74 | <code>rg set acl-filter pattern not ingress_ipv6_tagif</code> | 设置入方向 |
| 75 | <code>rg set acl-filter pattern not ingress_ethertype</code> | 设置入方向 |
| 76 | <code>rg set acl-filter pattern not ingress_ctag_vid</code> | 设置入方向 |
| 77 | <code>rg set acl-filter pattern not ingress_ctag_pri</code> | 设置入方向 |
| 78 | <code>rg set acl-filter pattern not ingress_ctag_cfi</code> | 设置入方向 |
| 79 | <code>rg set acl-filter pattern not egress_ctag_vid</code> | 设置出方向 |
| 80 | <code>rg set acl-filter pattern not egress_ctag_pri</code> | 设置出方向 |
| 81 | <code>rg set acl-filter pattern not egress_ip4mc_if</code> | 设置出方向 |
| 82 | <code>rg set acl-filter pattern not egress_ip6mc_if</code> | 设置出方向 |
| 83 | <code>rg set acl-filter pattern not ingress_smac</code> | 设置入方向 |
| 84 | <code>rg set acl-filter pattern not ingress_dmac</code> | 设置入方向 |
| 85 | <code>rg set acl-filter pattern not egress_smac</code> | 设置出方向 |
| 86 | <code>rg set acl-filter pattern not egress_dmac</code> | 设置出方向 |
| 87 | <code>rg set acl-filter pattern not ingress_src_ipv4_addr_range</code> | 设置入方向 |
| 88 | <code>rg set acl-filter pattern not ingress_dest_ipv4_addr_range</code> | 设置入方向 |
| 89 | <code>rg set acl-filter pattern not ingress_src_ipv6_addr_range</code> | 设置入方向 |
| 90 | <code>rg set acl-filter pattern not ingress_src_ipv6_addr</code> | 设置入方向 |
| 91 | <code>rg set acl-filter pattern not ingress_dest_ipv6_addr_range</code> | 设置入方向 |
| 92 | <code>rg set acl-filter pattern not ingress_dest_ipv6_addr</code> | 设置入方向 |
| 93 | <code>rg set acl-filter pattern not ingress_src_l4_port_range</code> | 设置入方向 |
| 94 | <code>rg set acl-filter pattern not ingress_dest_l4_port_range</code> | 设置入方向 |
| 95 | <code>rg set acl-filter pattern not egress_src_ipv4_addr_range</code> | 设置出方向 |
| 96 | <code>rg set acl-filter pattern not egress_dest_ipv4_addr_range</code> | 设置出方向 |
| 97 | <code>rg set acl-filter pattern not egress_src_l4_port_range</code> | 设置出方向 |
| 98 | <code>rg set acl-filter pattern not egress_dest_l4_port_range</code> | 设置出方向 |
| 99 | <code>rg set acl-filter pattern not ingress_l4_protocal</code> | 设置入方向 |
| 100 | <code>rg set acl-filter pattern not ingress_l4_protocal_value</code> | 设置入方向 |
| 101 | <code>rg set acl-filter pattern not ingress_port_idx</code> | 设置入方向 |
| 102 | <code>rg set acl-filter pattern not egress_port_idx</code> | 设置出方向 |
| 103 | <code>rg set acl-filter pattern not internal_pri</code> | 设置配置 |
| 104 | <code>rg set acl-filter pattern not ingress_stag_vid</code> | 设置入方向 |
| 105 | <code>rg set acl-filter pattern not ingress_stag_pri</code> | 设置入方向 |
| 106 | <code>rg set acl-filter pattern not ingress_stag_dei</code> | 设置入方向 |
| 107 | <code>rg set acl-filter pattern not ingress_stagIf</code> | 设置入方向 |
| 108 | <code>rg set acl-filter pattern not ingress_ctagIf</code> | 设置入方向 |
| 109 | <code>rg set acl-filter pattern not ingress_ipv6_flow_label</code> | 设置入方向 |
| 110 | <code>rg set acl-filter pattern not ingress_wlanDevMask</code> | 设置入方向 |
| 111 | <code>rg set acl-filter pattern not egress_wlanDevMask</code> | 设置出方向 |
| 112 | <code>rg set acl-filter action action_type &lt;UINT:actiontype&gt;</code> | 设置动作（actiontype） |
| 113 | <code>rg set acl-filter action trap_with_priority acl_priority &lt;UINT:priority&gt;</code> | 设置动作（priority） |
| 114 | <code>rg set acl-filter action trap2slave_with_priority acl_priority &lt;UINT:priority&gt;</code> | 设置动作（priority） |
| 115 | <code>rg set acl-filter action udp_encap assign_smac &lt;MACADDR:assign_smac&gt; assign_dmac &lt;MACADDR:assign_dmac&gt; assign_sip &lt;IPV4ADDR:assign_sip&gt; assign_dip &lt;IPV4ADDR:assign_dip&gt; assign_dport &lt;UINT:assign_dport&gt;</code> | 设置动作（assign_smac、assign_dmac、assign_sip） |
| 116 | <code>rg set acl-filter action udp_encap assign_smac &lt;MACADDR:assign_smac&gt; assign_dmac &lt;MACADDR:assign_dmac&gt; assign_sip &lt;IPV4ADDR:assign_sip&gt; assign_dip &lt;IPV4ADDR:assign_dip&gt; assign_dport &lt;UINT:assign_dport&gt; mirror_count &lt;UINT:mirror_count&gt;</code> | 设置动作（assign_smac、assign_dmac、assign_sip） |
| 117 | <code>rg set acl-filter action udp_encap assign_smac &lt;MACADDR:assign_smac&gt; assign_dmac &lt;MACADDR:assign_dmac&gt; assign_sip_ipv6 &lt;IPV6ADDR:assign_sip_ipv6&gt; assign_dip_ipv6 &lt;IPV6ADDR:assign_dip_ipv6&gt; assign_dport &lt;UINT:assign_dport&gt;</code> | 设置动作（assign_smac、assign_dmac、assign_sip_ipv6） |
| 118 | <code>rg set acl-filter action udp_encap assign_smac &lt;MACADDR:assign_smac&gt; assign_dmac &lt;MACADDR:assign_dmac&gt; assign_sip_ipv6 &lt;IPV6ADDR:assign_sip_ipv6&gt; assign_dip_ipv6 &lt;IPV6ADDR:assign_dip_ipv6&gt; assign_dport &lt;UINT:assign_dport&gt; mirror_count &lt;UINT:mirror_count&gt;</code> | 设置动作（assign_smac、assign_dmac、assign_sip_ipv6） |
| 119 | <code>rg set acl-filter action udp_encap tcp_header_only &lt;UINT:tcp_header_only&gt;</code> | 设置动作（tcp_header_only） |
| 120 | <code>rg set acl-filter action udp_encap tcp_rule_idx &lt;UINT:tcp_rule_idx&gt;</code> | 设置动作（tcp_rule_idx） |
| 121 | <code>rg set acl-filter action udp_encap no_encap &lt;UINT:no_encap&gt;</code> | 设置动作（no_encap） |
| 122 | <code>rg set acl-filter action udp_encap no_encap &lt;UINT:no_encap&gt; mirror_count &lt;UINT:mirror_count&gt;</code> | 设置动作（no_encap、mirror_count） |
| 123 | <code>rg set acl-filter action udp_encap no_encap &lt;UINT:no_encap&gt; remake_smac</code> | 设置动作（no_encap） |
| 124 | <code>rg set acl-filter action udp_encap no_encap &lt;UINT:no_encap&gt; mirror_count &lt;UINT:mirror_count&gt; remake_smac</code> | 设置动作（no_encap、mirror_count） |
| 125 | <code>rg set acl-filter action flow-mib flow_counter_idx &lt;UINT:flow_counter_index&gt;</code> | 设置动作（flow_counter_index） |
| 126 | <code>rg set acl-filter action policy-route egress_intf_idx &lt;UINT:egr_intf&gt;</code> | 设置动作（egr_intf） |
| 127 | <code>rg set acl-filter action qos action_dot1p_remarking_pri &lt;UINT:dot1p_remarking_pri&gt;</code> | 设置重标记（dot1p_remarking_pri） |
| 128 | <code>rg set acl-filter action qos action_ip_precedence_remarking_pri  &lt;UINT:ip_precedence_remarking_pri&gt;</code> | 设置重标记（ip_precedence_remarking_pri） |
| 129 | <code>rg set acl-filter action qos action_dscp_remarking_pri &lt;UINT:dscp_remarking_pri&gt;</code> | 设置重标记（dscp_remarking_pri） |
| 130 | <code>rg set acl-filter action qos action_tos_tc_remarking_pri &lt;UINT:tos_tc_remarking_pri&gt;</code> | 设置重标记（tos_tc_remarking_pri） |
| 131 | <code>rg set acl-filter action qos action_queue_id &lt;UINT:queue_id&gt;</code> | 设置动作（queue_id） |
| 132 | <code>rg set acl-filter action qos action_egress_internal_priority &lt;UINT:egress_internal_priority&gt;</code> | 设置动作（egress_internal_priority） |
| 133 | <code>rg set acl-filter action qos action_share_meter &lt;UINT:share_meter&gt;</code> | 设置动作（share_meter） |
| 134 | <code>rg set acl-filter action qos action_log_counter &lt;UINT:log_counter&gt;</code> | 设置动作（log_counter） |
| 135 | <code>rg set acl-filter action qos action_stream_id &lt;UINT:stream_id&gt;</code> | 设置动作（stream_id） |
| 136 | <code>rg set acl-filter action qos action_acl_priority &lt;UINT:priority&gt;</code> | 设置动作（priority） |
| 137 | <code>rg set acl-filter action qos action_redirect &lt;UINT:redirect_portmask&gt;</code> | 设置动作（redirect_portmask） |
| 138 | <code>rg set acl-filter action qos action_stag tagDecision &lt;UINT:tagDecision&gt; svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | 设置动作（svid、spri） |
| 139 | <code>rg set acl-filter action qos action_ctag tagDecision &lt;UINT:tagDecision&gt; cvidDecision &lt;UINT:cvidDecision&gt; cpriDecision &lt;UINT:cpriDecision&gt; cvid &lt;UINT:cvid&gt; cpri &lt;UINT:cpri&gt;</code> | 设置动作（cvid、cpri） |
| 140 | <code>rg set acl-filter action qos action_stag tagWithTPID svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | 设置动作（svid、spri） |
| 141 | <code>rg set acl-filter action qos action_stag tagWith8100 svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | 设置动作（svid、spri） |
| 142 | <code>rg set acl-filter action qos action_stag tagWithSP2C</code> | 设置动作 |
| 143 | <code>rg set acl-filter action qos action_stag untag</code> | 设置动作 |
| 144 | <code>rg set acl-filter action qos action_stag transparent</code> | 设置动作 |
| 145 | <code>rg set acl-filter action qos action_stag nop</code> | 设置动作 |
| 146 | <code>rg set acl-filter action qos action_ctag tagging cvidDecision &lt;UINT:cvidDecision&gt; cpriDecision &lt;UINT:cpriDecision&gt; cvid &lt;UINT:cvid&gt; cpri &lt;UINT:cpri&gt;</code> | 设置动作（cvid、cpri） |
| 147 | <code>rg set acl-filter action qos action_ctag tagWithC2S</code> | 设置动作 |
| 148 | <code>rg set acl-filter action qos action_ctag tagWithSP2C</code> | 设置动作 |
| 149 | <code>rg set acl-filter action qos action_ctag untag</code> | 设置动作 |
| 150 | <code>rg set acl-filter action qos action_ctag transparent</code> | 设置动作 |
| 151 | <code>rg set acl-filter action qos action_ctag nop</code> | 设置动作 |
| 152 | <code>rg set acl-filter action qos action_ingress_vid &lt;UINT:ingress_vid&gt;</code> | 设置动作（ingress_vid） |
| 153 | <code>rg set acl-filter action qos action_downstream_uni_portmask portmask &lt;HEX:portmask&gt;</code> | 设置动作（portmask） |
| 154 | <code>rg show classify-filter</code> | 显示配置 |
| 155 | <code>rg clear classify-filter</code> | 清空配置 |
| 156 | <code>rg add classify-filter entry</code> | 添加表项 |
| 157 | <code>rg get classify-filter entry &lt;UINT:index&gt;</code> | 查询表项（index） |
| 158 | <code>rg del classify-filter entry &lt;UINT:index&gt;</code> | 删除表项（index） |
| 159 | <code>rg set classify-filter entry &lt;UINT:index&gt;</code> | 设置表项（index） |
| 160 | <code>rg set classify-filter pattern etherType &lt;HEX:etherType&gt;</code> | 设置配置 |
| 161 | <code>rg set classify-filter pattern gemidx &lt;UINT:gemidx&gt;</code> | 设置配置（gemidx） |
| 162 | <code>rg set classify-filter pattern llid &lt;UINT:llid&gt;</code> | 设置配置（llid） |
| 163 | <code>rg set classify-filter pattern outterTagVid &lt;UINT:outterTagVid&gt;</code> | 设置配置 |
| 164 | <code>rg set classify-filter pattern outterTagPri &lt;UINT:outterTagPri&gt;</code> | 设置配置 |
| 165 | <code>rg set classify-filter pattern internalPri &lt;UINT:internalPri&gt;</code> | 设置配置 |
| 166 | <code>rg set classify-filter pattern stagIf &lt;UINT:stagIf&gt;</code> | 设置配置 |
| 167 | <code>rg set classify-filter pattern ctagIf &lt;UINT:ctagIf&gt;</code> | 设置配置 |
| 168 | <code>rg set classify-filter pattern uni &lt;UINT:uni&gt;</code> | 设置配置（uni） |
| 169 | <code>rg set classify-filter pattern etherType_mask &lt;HEX:etherType_mask&gt;</code> | 设置配置 |
| 170 | <code>rg set classify-filter pattern gemidx_mask &lt;HEX:gemidx_mask&gt;</code> | 设置配置（gemidx_mask） |
| 171 | <code>rg set classify-filter pattern uni_mask &lt;UINT:uni_mask&gt;</code> | 设置配置（uni_mask） |
| 172 | <code>rg set classify-filter action direction upstream action_stag tagDecision &lt;UINT:tagDecision&gt; svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | 设置动作（svid、spri） |
| 173 | <code>rg set classify-filter action direction upstream action_ctag tagDecision &lt;UINT:tagDecision&gt; cvidDecision &lt;UINT:cvidDecision&gt; cpriDecision &lt;UINT:cpriDecision&gt; cvid &lt;UINT:cvid&gt; cpri &lt;UINT:cpri&gt;</code> | 设置动作（cvid、cpri） |
| 174 | <code>rg set classify-filter action direction upstream action_fwd fwdDecision &lt;UINT:fwdDecision&gt;</code> | 设置动作 |
| 175 | <code>rg set classify-filter action direction upstream action_cfpri cfpriDecision &lt;UINT:cfpriDecision&gt; cfpri &lt;UINT:cfpri&gt;</code> | 设置动作（cfpri） |
| 176 | <code>rg set classify-filter action direction upstream action_dscp dscpDecision &lt;UINT:dscpDecision&gt; dscp &lt;UINT:dscp&gt;</code> | 设置动作（dscp） |
| 177 | <code>rg set classify-filter action direction upstream action_sid sidDecision &lt;UINT:sidDecision&gt; sid &lt;UINT:sid&gt;</code> | 设置动作（sid） |
| 178 | <code>rg set classify-filter action direction downstream action_stag tagDecision &lt;UINT:tagDecision&gt; svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | 设置动作（svid、spri） |
| 179 | <code>rg set classify-filter action direction downstream action_ctag tagDecision &lt;UINT:tagDecision&gt; cvidDecision &lt;UINT:cvidDecision&gt; cpriDecision &lt;UINT:cpriDecision&gt; cvid &lt;UINT:cvid&gt; cpri &lt;UINT:cpri&gt;</code> | 设置动作（cvid、cpri） |
| 180 | <code>rg set classify-filter action direction downstream action_fwd fwdDecision &lt;UINT:fwdDecision&gt; fwdportmask &lt;HEX:fwdportmask&gt;</code> | 设置动作（fwdportmask） |
| 181 | <code>rg set classify-filter action direction downstream action_cfpri cfpriDecision &lt;UINT:cfpriDecision&gt; cfpri &lt;UINT:cfpri&gt;</code> | 设置动作（cfpri） |
| 182 | <code>rg set classify-filter action direction downstream action_dscp dscpDecision &lt;UINT:dscpDecision&gt; dscp &lt;UINT:dscp&gt;</code> | 设置动作（dscp） |
| 183 | <code>rg set classify-filter action direction upstream action_drop</code> | 设置动作 |
| 184 | <code>rg set classify-filter action direction upstream action_sid &lt;UINT:sid&gt;</code> | 设置动作（sid） |
| 185 | <code>rg set classify-filter action direction downstream action_drop</code> | 设置动作 |
| 186 | <code>rg set classify-filter action direction upstream action_stag tagWithTPID svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | 设置动作（svid、spri） |
| 187 | <code>rg set classify-filter action direction upstream action_stag tagWith8100 svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | 设置动作（svid、spri） |
| 188 | <code>rg set classify-filter action direction upstream action_stag unTag</code> | 设置动作 |
| 189 | <code>rg set classify-filter action direction upstream action_stag transparent</code> | 设置动作 |
| 190 | <code>rg set classify-filter action direction upstream action_ctag tagging cvidDecision &lt;UINT:cvidDecision&gt; cpriDecision &lt;UINT:cpriDecision&gt; cvid &lt;UINT:cvid&gt; cpri &lt;UINT:cpri&gt;</code> | 设置动作（cvid、cpri） |
| 191 | <code>rg set classify-filter action direction upstream action_ctag tagWithC2S</code> | 设置动作 |
| 192 | <code>rg set classify-filter action direction upstream action_ctag unTag</code> | 设置动作 |
| 193 | <code>rg set classify-filter action direction upstream action_ctag transparent</code> | 设置动作 |
| 194 | <code>rg set classify-filter action direction upstream action_cfpri &lt;UINT:cfpri&gt;</code> | 设置动作（cfpri） |
| 195 | <code>rg set classify-filter action direction upstream action_dscp &lt;UINT:dscp&gt;</code> | 设置动作（dscp） |
| 196 | <code>rg set classify-filter action direction upstream action_log &lt;UINT:cntIdx&gt;</code> | 设置动作 |
| 197 | <code>rg set classify-filter action direction downstream action_stag tagWithTPID svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | 设置动作（svid、spri） |
| 198 | <code>rg set classify-filter action direction downstream action_stag tagWith8100 svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | 设置动作（svid、spri） |
| 199 | <code>rg set classify-filter action direction downstream action_stag tagWithSP2C</code> | 设置动作 |
| 200 | <code>rg set classify-filter action direction downstream action_stag unTag</code> | 设置动作 |
| 201 | <code>rg set classify-filter action direction downstream action_stag transparent</code> | 设置动作 |
| 202 | <code>rg set classify-filter action direction downstream action_ctag tagging cvidDecision &lt;UINT:cvidDecision&gt; cpriDecision &lt;UINT:cpriDecision&gt; cvid &lt;UINT:cvid&gt; cpri &lt;UINT:cpri&gt;</code> | 设置动作（cvid、cpri） |
| 203 | <code>rg set classify-filter action direction downstream action_ctag tagWithSP2C</code> | 设置动作 |
| 204 | <code>rg set classify-filter action direction downstream action_ctag unTag</code> | 设置动作 |
| 205 | <code>rg set classify-filter action direction downstream action_ctag transparent</code> | 设置动作 |
| 206 | <code>rg set classify-filter action direction downstream action_cfpri &lt;UINT:cfpri&gt;</code> | 设置动作（cfpri） |
| 207 | <code>rg set classify-filter action direction downstream action_dscp &lt;UINT:dscp&gt;</code> | 设置动作（dscp） |
| 208 | <code>rg set classify-filter action direction downstream action_uni uniDecision &lt;UINT:uniDecision&gt; portmask &lt;HEX:portmask&gt;</code> | 设置动作（portmask） |

## l34（215 条）

L3/L4 转发：五元组流表、路由动作、TTL/校验和处理。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>l34 init</code> | 初始化配置 |
| 2 | <code>l34 reset table ( l3 &#124; pppoe &#124; nexthop &#124; interface &#124; external-ip &#124; arp &#124; naptr &#124; napt &#124; wan-type &#124; binding &#124; neighbor &#124; l3v6 &#124; flow )</code> | 重置表 |
| 3 | <code>l34 get arp</code> | 查询配置 |
| 4 | <code>l34 get arp &lt;UINT:index&gt;</code> | 查询配置（index） |
| 5 | <code>l34 set arp &lt;UINT:index&gt; next-hop-table &lt;UINT:nh_index&gt;</code> | 设置表（index、nh_index） |
| 6 | <code>l34 set arp &lt;UINT:index&gt; ip &lt;IPV4ADDR:ip&gt;</code> | 设置配置（index、ip） |
| 7 | <code>l34 del arp &lt;UINT:index&gt;</code> | 删除配置（index） |
| 8 | <code>l34 get external-ip</code> | 查询配置 |
| 9 | <code>l34 get external-ip &lt;UINT:index&gt;</code> | 查询配置（index） |
| 10 | <code>l34 set external-ip &lt;UINT:index&gt; type ( nat &#124; napt &#124; lp )</code> | 设置配置（index） |
| 11 | <code>l34 set external-ip &lt;UINT:index&gt; external-ip &lt;IPV4ADDR:ip&gt;</code> | 设置配置（index、ip） |
| 12 | <code>l34 set external-ip &lt;UINT:index&gt; internal-ip &lt;IPV4ADDR:ip&gt;</code> | 设置配置（index、ip） |
| 13 | <code>l34 set external-ip &lt;UINT:index&gt; next-hop-table &lt;UINT:nh_index&gt;</code> | 设置表（index、nh_index） |
| 14 | <code>l34 set external-ip &lt;UINT:index&gt; nat-priority state ( disable &#124; enable )</code> | 设置配置（开关）（index） |
| 15 | <code>l34 set external-ip &lt;UINT:index&gt; nat-priority &lt;UINT:priority&gt;</code> | 设置配置（index、priority） |
| 16 | <code>l34 set external-ip &lt;UINT:index&gt; state ( disable &#124; enable )</code> | 设置配置（开关）（index） |
| 17 | <code>l34 del external-ip &lt;UINT:index&gt;</code> | 删除配置（index） |
| 18 | <code>l34 get routing</code> | 查询配置 |
| 19 | <code>l34 get routing &lt;UINT:index&gt;</code> | 查询配置（index） |
| 20 | <code>l34 set routing &lt;UINT:index&gt; ip &lt;IPV4ADDR:ip&gt; ip-mask &lt;UINT:mask&gt;</code> | 设置配置（index、ip、mask） |
| 21 | <code>l34 set routing &lt;UINT:index&gt; interface-type ( internal &#124; external )</code> | 设置配置（index） |
| 22 | <code>l34 set routing &lt;UINT:index&gt; type ( drop &#124; trap )</code> | 设置上送（index） |
| 23 | <code>l34 set routing &lt;UINT:index&gt; type local-route destination-netif &lt;UINT:netif_index&gt;</code> | 设置配置（index、netif_index） |
| 24 | <code>l34 set routing &lt;UINT:index&gt; type local-route arp-start-address &lt;UINT:start_addr&gt; arp-end-address &lt;UINT:end_addr&gt;</code> | 设置配置（index、start_addr、end_addr） |
| 25 | <code>l34 set routing &lt;UINT:index&gt; type global-route next-hop-table &lt;UINT:nh_index&gt;</code> | 设置表（index、nh_index） |
| 26 | <code>l34 set routing &lt;UINT:index&gt; type global-route next-hop-start &lt;UINT:address&gt; next-hop-number &lt;UINT:nh_number&gt;</code> | 设置配置（index、address、nh_number） |
| 27 | <code>l34 set routing &lt;UINT:index&gt; type global-route next-hop-algo ( per-packet &#124; per-session &#124; per-source_ip )</code> | 设置配置（index） |
| 28 | <code>l34 set routing &lt;UINT:index&gt; type global-route ip-domain-range &lt;UINT:range&gt;</code> | 设置配置（index、range） |
| 29 | <code>l34 set routing &lt;UINT:index&gt; state ( disable &#124; enable )</code> | 设置配置（开关）（index） |
| 30 | <code>l34 del routing &lt;UINT:index&gt;</code> | 删除配置（index） |
| 31 | <code>l34 get netif</code> | 查询配置 |
| 32 | <code>l34 get netif &lt;UINT:index&gt;</code> | 查询配置（index） |
| 33 | <code>l34 set netif &lt;UINT:index&gt; gateway-mac &lt;MACADDR:mac&gt; mac-mask ( no-mask &#124; 1bit-mask &#124; 2bit-mask &#124; 3bit-mask )</code> | 设置配置（index、mac） |
| 34 | <code>l34 set netif &lt;UINT:index&gt; vid &lt;UINT:vid&gt;</code> | 设置配置（index、vid） |
| 35 | <code>l34 set netif &lt;UINT:index&gt; mtu &lt;UINT:mtu&gt;</code> | 设置配置（index、mtu） |
| 36 | <code>l34 set netif &lt;UINT:index&gt; state ( disable &#124; enable )</code> | 设置配置（开关）（index） |
| 37 | <code>l34 set netif &lt;UINT:index&gt; l3-route state ( enable &#124; disable )</code> | 设置配置（开关）（index） |
| 38 | <code>l34 set netif &lt;UINT:index&gt; dslite state ( enable &#124; disable ) { &lt;UINT:dslite_idx&gt; }</code> | 设置配置（开关）（index、dslite_idx） |
| 39 | <code>l34 set netif &lt;UINT:index&gt; l34 state ( enable &#124; disable )</code> | 设置L3/L4（开关）（index） |
| 40 | <code>l34 set netif &lt;UINT:index&gt; ip &lt;IPV4ADDR:ip&gt;</code> | 设置配置（index、ip） |
| 41 | <code>l34 set netif &lt;UINT:index&gt; ctag-if state ( enable &#124; disable )</code> | 设置C-Tag 接口（开关）（index） |
| 42 | <code>l34 set netif &lt;UINT:index&gt; ipv6 state ( enable &#124; disable )</code> | 设置配置（开关）（index） |
| 43 | <code>l34 del netif &lt;UINT:index&gt;</code> | 删除配置（index） |
| 44 | <code>l34 get nexthop</code> | 查询配置 |
| 45 | <code>l34 get nexthop &lt;UINT:index&gt;</code> | 查询配置（index） |
| 46 | <code>l34 set nexthop &lt;UINT:index&gt; netif &lt;UINT:netif_index&gt;</code> | 设置配置（index、netif_index） |
| 47 | <code>l34 set nexthop &lt;UINT:index&gt; l2 &lt;UINT:l2_index&gt;</code> | 设置配置（index、l2_index） |
| 48 | <code>l34 set nexthop &lt;UINT:index&gt; type ( ethernet &#124; pppoe )</code> | 设置配置（index） |
| 49 | <code>l34 set nexthop &lt;UINT:index&gt; pppoe &lt;UINT:pppoe_index&gt;</code> | 设置配置（index、pppoe_index） |
| 50 | <code>l34 set nexthop &lt;UINT:index&gt; keepPppoe ( replace-by-pppIdx &#124; original &#124; original-tag-or-add-by-pppIdx )</code> | 设置配置（index） |
| 51 | <code>l34 get pppoe</code> | 查询配置 |
| 52 | <code>l34 get pppoe &lt;UINT:index&gt;</code> | 查询配置（index） |
| 53 | <code>l34 set pppoe &lt;UINT:index&gt; session-id &lt;UINT:session_id&gt;</code> | 设置配置（index、session_id） |
| 54 | <code>l34 get napt</code> | 查询配置 |
| 55 | <code>l34 get napt &lt;UINT:index&gt;</code> | 查询配置（index） |
| 56 | <code>l34 set napt &lt;UINT:index&gt; hash-index &lt;UINT:hash_index&gt;</code> | 设置配置（index、hash_index） |
| 57 | <code>l34 set napt &lt;UINT:index&gt; napt-priority state ( disable &#124; enable )</code> | 设置配置（开关）（index） |
| 58 | <code>l34 set napt &lt;UINT:index&gt; napt-priority &lt;UINT:priority&gt;</code> | 设置配置（index、priority） |
| 59 | <code>l34 set napt &lt;UINT:index&gt; state ( disable &#124; enable )</code> | 设置配置（开关）（index） |
| 60 | <code>l34 del napt &lt;UINT:index&gt;</code> | 删除配置（index） |
| 61 | <code>l34 get naptr</code> | 查询配置 |
| 62 | <code>l34 get naptr &lt;UINT:index&gt;</code> | 查询配置（index） |
| 63 | <code>l34 set naptr &lt;UINT:index&gt; internal-ip &lt;IPV4ADDR:ip&gt; internal-port &lt;UINT:port&gt;</code> | 设置端口（index、ip、port） |
| 64 | <code>l34 set naptr &lt;UINT:index&gt; protocol ( tcp &#124; udp )</code> | 设置配置（index） |
| 65 | <code>l34 set naptr &lt;UINT:index&gt; external-ip &lt;UINT:extip_index&gt; ( external-port-lsb &#124; external-port ) &lt;UINT:export&gt;</code> | 设置端口（index、extip_index、export） |
| 66 | <code>l34 set naptr &lt;UINT:index&gt; naptr-priority state ( disable &#124; enable )</code> | 设置配置（开关）（index） |
| 67 | <code>l34 set naptr &lt;UINT:index&gt; naptr-priority &lt;UINT:priority&gt;</code> | 设置配置（index、priority） |
| 68 | <code>l34 set naptr &lt;UINT:index&gt; remote-hash-type ( none &#124; remote_ip &#124; remote_ip_remote_port )</code> | 设置端口（index） |
| 69 | <code>l34 set naptr &lt;UINT:index&gt; hash-value &lt;UINT:value&gt;</code> | 设置配置（index、value） |
| 70 | <code>l34 set naptr &lt;UINT:index&gt; state disable</code> | 设置配置（index） |
| 71 | <code>l34 del naptr &lt;UINT:index&gt;</code> | 删除配置（index） |
| 72 | <code>l34 set port ( &lt;PORT_LIST:ports&gt; &#124; all ) netif &lt;UINT:index&gt;</code> | 设置端口（ports、index） |
| 73 | <code>l34 get port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 74 | <code>l34 set ext ( &lt;PORT_LIST:ext&gt; &#124; all ) netif &lt;UINT:index&gt;</code> | 设置配置（ext、index） |
| 75 | <code>l34 get ext ( &lt;PORT_LIST:ext&gt; &#124; all )</code> | 查询配置（ext） |
| 76 | <code>l34 set l4-fragment action ( trap-to-cpu &#124; forward )</code> | 设置动作 |
| 77 | <code>l34 get l4-fragment</code> | 查询配置 |
| 78 | <code>l34 set l3-checksum-error action ( forward &#124; drop )</code> | 设置动作 |
| 79 | <code>l34 get l3-checksum-error</code> | 查询配置 |
| 80 | <code>l34 set l4-checksum-error action ( forward &#124; drop )</code> | 设置动作 |
| 81 | <code>l34 get l4-checksum-error</code> | 查询配置 |
| 82 | <code>l34 set ttl-minus state ( enable &#124; disable )</code> | 设置配置（开关） |
| 83 | <code>l34 get ttl-minus state</code> | 查询配置 |
| 84 | <code>l34 set interface-decision-mode ( vlan-based &#124; port-based &#124; mac-based )</code> | 设置模式 |
| 85 | <code>l34 get interface-decision-mode</code> | 查询模式 |
| 86 | <code>l34 set nat-attack action ( drop &#124; trap-to-cpu )</code> | 设置动作 |
| 87 | <code>l34 get nat-attack</code> | 查询配置 |
| 88 | <code>l34 set wan-route action ( drop &#124; trap-to-cpu &#124; forward )</code> | 设置动作 |
| 89 | <code>l34 get wan-route</code> | 查询配置 |
| 90 | <code>l34 set route-mode ( l3 &#124; l3-l4 &#124; disable )</code> | 设置模式 |
| 91 | <code>l34 get route-mode</code> | 查询模式 |
| 92 | <code>l34 get pppoe-traffic-indicator index &lt;UINT:index&gt;</code> | 查询配置（index） |
| 93 | <code>l34 get pppoe-traffic-indicator</code> | 查询配置 |
| 94 | <code>l34 get arp-traffic-indicator index &lt;UINT:index&gt;</code> | 查询配置（index） |
| 95 | <code>l34 get arp-traffic-indicator</code> | 查询配置 |
| 96 | <code>l34 reset arp-traffic-indicator ( table0 &#124; table1 )</code> | 重置表 |
| 97 | <code>l34 select arp-traffic-indicator ( table0 &#124; table1 )</code> | 执行 l34 select arp-traffic-indicator ( table0 | table1 ) |
| 98 | <code>l34 get l4-traffic-indicator index &lt;UINT:index&gt;</code> | 查询配置（index） |
| 99 | <code>l34 get l4-traffic-indicator</code> | 查询配置 |
| 100 | <code>l34 reset l4-traffic-indicator ( table0 &#124; table1 )</code> | 重置表 |
| 101 | <code>l34 select l4-traffic-indicator ( table0 &#124; table1 )</code> | 执行 l34 select l4-traffic-indicator ( table0 | table1 ) |
| 102 | <code>l34 get flow-traffic-indicator index &lt;UINT:index&gt;</code> | 查询配置（index） |
| 103 | <code>debug l34 set hsb l2-bridge &lt;UINT:l2bridge&gt;</code> | 执行 debug l34 set hsb l2-bridge <UINT:l2bridge> |
| 104 | <code>debug l34 set hsb ip-fragments &lt;UINT:is_fragments&gt;</code> | 执行 debug l34 set hsb ip-fragments <UINT:is_fragments> |
| 105 | <code>debug l34 set hsb ip-more-fragments &lt;UINT:is_more&gt;</code> | 执行 debug l34 set hsb ip-more-fragments <UINT:is_more> |
| 106 | <code>debug l34 set hsb l4-checksum-ok &lt;UINT:is_ok&gt;</code> | 执行 debug l34 set hsb l4-checksum-ok <UINT:is_ok> |
| 107 | <code>debug l34 set hsb l3-checksum-ok &lt;UINT:is_ok&gt;</code> | 执行 debug l34 set hsb l3-checksum-ok <UINT:is_ok> |
| 108 | <code>debug l34 set hsb direct-tx &lt;UINT:is_direct_tx&gt;</code> | 执行 debug l34 set hsb direct-tx <UINT:is_direct_tx> |
| 109 | <code>debug l34 set hsb udp-no-chksum &lt;UINT:udp_no_chk&gt;</code> | 执行 debug l34 set hsb udp-no-chksum <UINT:udp_no_chk> |
| 110 | <code>debug l34 set hsb parse-fail &lt;UINT:parse_fail&gt;</code> | 执行 debug l34 set hsb parse-fail <UINT:parse_fail> |
| 111 | <code>debug l34 set hsb pppoe-if &lt;UINT:pppoe_if&gt;</code> | 执行 debug l34 set hsb pppoe-if <UINT:pppoe_if> |
| 112 | <code>debug l34 set hsb svlan-if &lt;UINT:svlan_if&gt;</code> | 执行 debug l34 set hsb svlan-if <UINT:svlan_if> |
| 113 | <code>debug l34 set hsb ttls &lt;UINT:ttls&gt;</code> | 执行 debug l34 set hsb ttls <UINT:ttls> |
| 114 | <code>debug l34 set hsb pkt-type &lt;UINT:pkt_type&gt;</code> | 执行 debug l34 set hsb pkt-type <UINT:pkt_type> |
| 115 | <code>debug l34 set hsb tcp-flag &lt;UINT:tcp_flag&gt;</code> | 执行 debug l34 set hsb tcp-flag <UINT:tcp_flag> |
| 116 | <code>debug l34 set hsb cvlan-if &lt;UINT:cvlan_if&gt;</code> | 执行 debug l34 set hsb cvlan-if <UINT:cvlan_if> |
| 117 | <code>debug l34 set hsb source-port &lt;UINT:spa&gt;</code> | 执行 debug l34 set hsb source-port <UINT:spa> |
| 118 | <code>debug l34 set hsb cvid &lt;UINT:cvid&gt;</code> | 执行 debug l34 set hsb cvid <UINT:cvid> |
| 119 | <code>debug l34 set hsb packet-length &lt;UINT:length&gt;</code> | 执行 debug l34 set hsb packet-length <UINT:length> |
| 120 | <code>debug l34 set hsb dport &lt;UINT:dport&gt;</code> | 执行 debug l34 set hsb dport <UINT:dport> |
| 121 | <code>debug l34 set hsb pppoe-id &lt;UINT:pppoe&gt;</code> | 执行 debug l34 set hsb pppoe-id <UINT:pppoe> |
| 122 | <code>debug l34 set hsb dip &lt;IPV4ADDR:ip&gt;</code> | 执行 debug l34 set hsb dip <IPV4ADDR:ip> |
| 123 | <code>debug l34 set hsb sip &lt;IPV4ADDR:ip&gt;</code> | 执行 debug l34 set hsb sip <IPV4ADDR:ip> |
| 124 | <code>debug l34 set hsb sport &lt;UINT:sport&gt;</code> | 执行 debug l34 set hsb sport <UINT:sport> |
| 125 | <code>debug l34 set hsb dmac &lt;MACADDR:mac&gt;</code> | 执行 debug l34 set hsb dmac <MACADDR:mac> |
| 126 | <code>debug l34 get hsb</code> | 执行 debug l34 get hsb |
| 127 | <code>debug l34 get hsa</code> | 执行 debug l34 get hsa |
| 128 | <code>debug l34 set hsba log-mode &lt;UINT:mode&gt;</code> | 执行 debug l34 set hsba log-mode <UINT:mode> |
| 129 | <code>debug l34 get hsba log-mode</code> | 执行 debug l34 get hsba log-mode |
| 130 | <code>l34 get routing6</code> | 查询配置 |
| 131 | <code>l34 get routing6 &lt;UINT:index&gt;</code> | 查询配置（index） |
| 132 | <code>l34 get neighbor</code> | 查询配置 |
| 133 | <code>l34 get neighbor &lt;UINT:index&gt;</code> | 查询配置（index） |
| 134 | <code>l34 get binding</code> | 查询配置 |
| 135 | <code>l34 get binding &lt;UINT:index&gt;</code> | 查询配置（index） |
| 136 | <code>l34 get wan-type</code> | 查询配置 |
| 137 | <code>l34 get wan-type &lt;UINT:index&gt;</code> | 查询配置（index） |
| 138 | <code>l34 set routing6 &lt;UINT:index&gt; state ( disable &#124; enable )</code> | 设置配置（开关）（index） |
| 139 | <code>l34 set routing6 &lt;UINT:index&gt; ip6 &lt;IPV6ADDR:ip6&gt; prefix &lt;UINT:prefix&gt;</code> | 设置配置（index、ip6、prefix） |
| 140 | <code>l34 set routing6 &lt;UINT:index&gt; nexthop &lt;UINT:nexthop&gt;</code> | 设置配置（index、nexthop） |
| 141 | <code>l34 set routing6 &lt;UINT:index&gt; type local-route destination-netif &lt;UINT:netif_index&gt;</code> | 设置配置（index、netif_index） |
| 142 | <code>l34 set routing6 &lt;UINT:index&gt; type global-route next-hop-table &lt;UINT:nh_index&gt;</code> | 设置表（index、nh_index） |
| 143 | <code>l34 set routing6 &lt;UINT:index&gt; type ( drop &#124; trap )</code> | 设置上送（index） |
| 144 | <code>l34 set routing6 &lt;UINT:index&gt; rt2wan state ( enable &#124; disable )</code> | 设置配置（开关）（index） |
| 145 | <code>l34 set neighbor &lt;UINT:index&gt; ifId &lt;UINT:ifIdValue&gt;</code> | 设置配置（index） |
| 146 | <code>l34 set binding &lt;UINT:index&gt;  wan-type &lt;UINT:wanTypeId&gt;</code> | 设置配置（index） |
| 147 | <code>l34 set binding &lt;UINT:index&gt; protocol ( all &#124; ipv4-other &#124; ipv6-other &#124; other-only  )</code> | 设置配置（index） |
| 148 | <code>l34 set binding &lt;UINT:index&gt; vid &lt;UINT:vlanId&gt;</code> | 设置VLAN（index） |
| 149 | <code>l34 set binding &lt;UINT:index&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 设置端口（index、ports） |
| 150 | <code>l34 set binding &lt;UINT:index&gt; ext-port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 设置端口（index、ports） |
| 151 | <code>l34 set wan-type &lt;UINT:index&gt; type ( l2-bridge &#124; l3-routing &#124; l34-nat-route &#124; l34-customize )</code> | 设置L3/L4（index） |
| 152 | <code>l34 set wan-type &lt;UINT:index&gt; next-hop &lt;UINT:nexthopId&gt;</code> | 设置配置（index） |
| 153 | <code>l34 set binding unmatch-type ( l2tol3 &#124; l2tol34 ) act ( drop &#124; trap &#124; force-l2-bridge )</code> | 设置上送 |
| 154 | <code>l34 set binding unmatch-type ( l3tol2 &#124; l34tol2 ) act ( drop &#124; trap &#124; permit-l2-bridge )</code> | 设置上送 |
| 155 | <code>l34 set binding unmatch-type  l3tol34 act ( trap &#124; force-l4-lookup )</code> | 设置上送 |
| 156 | <code>l34 set binding unmatch-type  ( l34tol3 &#124; l3tol3 ) act ( trap &#124; force-l3 )</code> | 设置上送 |
| 157 | <code>l34 set binding customized  l2 act ( trap &#124; drop &#124; permit-l2-bridge )</code> | 设置上送 |
| 158 | <code>l34 set binding customized  l3 act ( trap &#124; drop &#124; force-l3 &#124; force-L4-lookup )</code> | 设置上送 |
| 159 | <code>l34 set binding customized  l34 act ( trap &#124; drop &#124; force-l3 &#124; normal )</code> | 设置RMA |
| 160 | <code>l34 get binding unmatch-type (  l2tol3 &#124; l2tol34 &#124; l3tol2 &#124; l3tol34 &#124; l34tol2 &#124; l34tol3 &#124; l3tol3 )</code> | 查询L3/L4 |
| 161 | <code>l34 get binding customized (  l2 &#124; l3 &#124; l34 )</code> | 查询L3/L4 |
| 162 | <code>l34 set map port &lt;UINT:portId&gt; wan &lt;UINT:wanId&gt; state ( enable &#124; disable )</code> | 设置端口（开关） |
| 163 | <code>l34 set map ext &lt;UINT:extId&gt; wan &lt;UINT:wanId&gt; state ( enable &#124; disable )</code> | 设置配置（开关） |
| 164 | <code>l34 set map wan &lt;UINT:wanId&gt; port &lt;UINT:portId&gt; state ( enable &#124; disable )</code> | 设置端口（开关） |
| 165 | <code>l34 set map wan &lt;UINT:wanId&gt; ext &lt;UINT:extId&gt; state ( enable &#124; disable )</code> | 设置配置（开关） |
| 166 | <code>l34 get map ( port-to-wan &#124; ext-to-wan &#124; wan-to-port &#124; wan-to-ext ) index &lt;UINT:tableId&gt;</code> | 查询表 |
| 167 | <code>l34 set flow-route &lt;UINT:index&gt; state ( enable &#124; disable )</code> | 设置配置（开关）（index） |
| 168 | <code>l34 set flow-route &lt;UINT:index&gt; ipv4 sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt;</code> | 设置配置（index、sip、dip） |
| 169 | <code>l34 set flow-route &lt;UINT:index&gt; ipv6 sip &lt;IPV6ADDR:sip&gt; dip &lt;IPV6ADDR:dip&gt;</code> | 设置配置（index、sip、dip） |
| 170 | <code>l34 set flow-route &lt;UINT:index&gt; sport &lt;UINT:sport&gt; dport &lt;UINT:dport&gt;</code> | 设置端口（index、sport、dport） |
| 171 | <code>l34 set flow-route &lt;UINT:index&gt; tcp state ( enable &#124; disable )</code> | 设置配置（开关）（index） |
| 172 | <code>l34 set flow-route &lt;UINT:index&gt; nexthop &lt;UINT:nhIdx&gt;</code> | 设置配置（index） |
| 173 | <code>l34 set flow-route &lt;UINT:index&gt; type ( drop &#124; trap &#124; local-route &#124; global-route )</code> | 设置上送（index） |
| 174 | <code>l34 set flow-route &lt;UINT:index&gt; priority &lt;UINT:priority&gt;</code> | 设置配置（index、priority） |
| 175 | <code>l34 set flow-route &lt;UINT:index&gt; pri-valid ( enable &#124; disable )</code> | 设置配置（开关）（index） |
| 176 | <code>l34 get flow-route &lt;UINT:index&gt;</code> | 查询配置（index） |
| 177 | <code>l34 get flow-route valid ( ipv4 &#124; ipv6 )</code> | 查询配置 |
| 178 | <code>l34 set flow-route state ( ipv4 &#124; ipv6 ) ( enable &#124; disable )</code> | 设置配置（开关） |
| 179 | <code>l34 get flow-route state</code> | 查询配置 |
| 180 | <code>l34 set ds-lite interface &lt;UINT:index&gt; aftr-ip6 &lt;IPV6ADDR:aftr_ip6&gt; b4-ip6 &lt;IPV6ADDR:b4_ip6&gt;</code> | 设置配置（index、aftr_ip6、b4_ip6） |
| 181 | <code>l34 set ds-lite interface &lt;UINT:index&gt; flow-label &lt;UINT:flow_label&gt; hop-limit &lt;UINT:hop_limit&gt; tc-opt ( assign &#124; copy-egress-tos ) { &lt;UINT:tc_value&gt; }</code> | 设置出方向（index、flow_label、hop_limit） |
| 182 | <code>l34 set ds-lite interface &lt;UINT:index&gt; state ( enable &#124; disable )</code> | 设置配置（开关）（index） |
| 183 | <code>l34 get ds-lite interface</code> | 查询配置 |
| 184 | <code>l34 get ds-lite interface &lt;UINT:index&gt;</code> | 查询配置（index） |
| 185 | <code>l34 set ds-lite mcast-table &lt;UINT:index&gt; src-ip6 &lt;IPV6ADDR:src_ip6&gt; mask &lt;IPV6ADDR:src_mask&gt; dst-ip6 &lt;IPV6ADDR:dst_ip6&gt; mask &lt;IPV6ADDR:dst_mask&gt;</code> | 设置表（index、src_ip6、src_mask） |
| 186 | <code>l34 get ds-lite mcast-table</code> | 查询表 |
| 187 | <code>l34 get ds-lite mcast-table &lt;UINT:index&gt;</code> | 查询表（index） |
| 188 | <code>l34 set ds-lite state ( enable &#124; disable )</code> | 设置配置（开关） |
| 189 | <code>l34 get ds-lite state</code> | 查询配置 |
| 190 | <code>l34 set ds-lite mcast-unmatch-act ( drop &#124; trap )</code> | 设置未匹配动作 |
| 191 | <code>l34 get ds-lite mcast-unmatch-act</code> | 查询未匹配动作 |
| 192 | <code>l34 set ds-lite ds-unmatch-act ( drop &#124; trap )</code> | 设置未匹配动作 |
| 193 | <code>l34 get ds-lite ds-unmatch-act</code> | 查询未匹配动作 |
| 194 | <code>l34 set ds-lite ipv6-next-header-act ( trap-extheader-over-0 &#124; trap-extheader-over-240 )</code> | 设置Header-A |
| 195 | <code>l34 get ds-lite ipv6-next-header-act</code> | 查询Header-A |
| 196 | <code>l34 set ds-lite ipv6-frag-act ( trap &#124; drop )</code> | 设置上送 |
| 197 | <code>l34 get ds-lite ipv6-frag-act</code> | 查询配置 |
| 198 | <code>l34 set ds-lite ipv4-frag-act ( trap &#124; drop &#124; forward )</code> | 设置上送 |
| 199 | <code>l34 get ds-lite ipv4-frag-act</code> | 查询配置 |
| 200 | <code>l34 get counter netif &lt;UINT:index&gt;</code> | 查询配置（index） |
| 201 | <code>l34 reset counter netif &lt;UINT:index&gt;</code> | 重置配置（index） |
| 202 | <code>l34 set lut-miss action ( drop &#124; trap-to-cpu )</code> | 设置动作 |
| 203 | <code>l34 get lut-miss action</code> | 查询动作 |
| 204 | <code>l34 set ip-mcast-trans &lt;UINT:index&gt; netif &lt;UINT:netIfIdx&gt;</code> | 设置IP 组播表项（index） |
| 205 | <code>l34 set ip-mcast-trans &lt;UINT:index&gt; sip-trans ( enable &#124; disable )</code> | 设置IP 组播表项（开关）（index） |
| 206 | <code>l34 set ip-mcast-trans &lt;UINT:index&gt; ext-ip &lt;UINT:extIpIdx&gt;</code> | 设置IP 组播表项（index） |
| 207 | <code>l34 set ip-mcast-trans &lt;UINT:index&gt; pppoe &lt;UINT:pppIdx&gt;</code> | 设置IP 组播表项（index） |
| 208 | <code>l34 set ip-mcast-trans &lt;UINT:index&gt; pppoe-act ( no-act &#124; keep &#124; remove &#124; modify )</code> | 设置IP 组播表项（index） |
| 209 | <code>l34 set ip-mcast-trans &lt;UINT:index&gt; untag-member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | 设置IP 组播表项（index、ports） |
| 210 | <code>l34 get ip-mcast-trans</code> | 查询IP 组播表项 |
| 211 | <code>l34 get ip-mcast-trans &lt;UINT:index&gt;</code> | 查询IP 组播表项（index） |
| 212 | <code>l34 set arp-traffic-indicator sip ( enable &#124; disable )</code> | 设置配置（开关） |
| 213 | <code>l34 get arp-traffic-indicator sip</code> | 查询配置 |
| 214 | <code>l34 set arp-traffic-indicator dip ( enable &#124; disable )</code> | 设置配置（开关） |
| 215 | <code>l34 get arp-traffic-indicator dip</code> | 查询配置 |

## l34lite（44 条）

L3/L4 Lite：精简流表模式，适合低表项需求。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>l34 lite init</code> | 执行 l34 lite init |
| 2 | <code>l34 ip link list</code> | 执行 l34 ip link list |
| 3 | <code>l34 ip link list &lt;UINT:index&gt;</code> | 执行 l34 ip link list <UINT:index> |
| 4 | <code>l34 ip link add netif &lt;UINT:index&gt; address &lt;MACADDR:macaddr&gt; type ( wan &#124; lan )</code> | 执行 l34 ip link add netif <UINT:index> address <MACADDR:macaddr> type ( wan | lan ) |
| 5 | <code>l34 ip link set netif &lt;UINT:index&gt; vid &lt;UINT:vid&gt; default-pri &lt;UINT:pri&gt;</code> | 执行 l34 ip link set netif <UINT:index> vid <UINT:vid> default-pri <UINT:pri> |
| 6 | <code>l34 ip link set netif &lt;UINT:index&gt; pppoe state disable</code> | 执行 l34 ip link set netif <UINT:index> pppoe state disable |
| 7 | <code>l34 ip link set netif &lt;UINT:index&gt; pppoe state enable sessionId &lt;UINT:id&gt; pass-through ( enable &#124; disable )</code> | 执行 l34 ip link set netif <UINT:index> pppoe state enable sessionId <UINT:id> pass-through ( enable | disable ) |
| 8 | <code>l34 ip link set netif &lt;UINT:index&gt; routing state ( disable &#124; enable )</code> | 执行 l34 ip link set netif <UINT:index> routing state ( disable | enable ) |
| 9 | <code>l34 ip link set netif &lt;UINT:index&gt; mtu &lt;UINT:mtu&gt;</code> | 执行 l34 ip link set netif <UINT:index> mtu <UINT:mtu> |
| 10 | <code>l34 ip addr set &lt;IPV4ADDR:ipaddr&gt;  prefix-len &lt;UINT:len&gt; dev &lt;UINT:netifId&gt;</code> | 执行 l34 ip addr set <IPV4ADDR:ipaddr>  prefix-len <UINT:len> dev <UINT:netifId> |
| 11 | <code>l34 ip addr set &lt;IPV4ADDR:ipaddr&gt;  prefix-len &lt;UINT:len&gt; via &lt;MACADDR:macaddr&gt; dev &lt;UINT:netifId&gt;</code> | 执行 l34 ip addr set <IPV4ADDR:ipaddr>  prefix-len <UINT:len> via <MACADDR:macaddr> dev <UINT:netifId> |
| 12 | <code>l34 ip link set netif &lt;UINT:index&gt; nat-type nat internal-ip &lt;IPV4ADDR:ipaddr&gt;</code> | 执行 l34 ip link set netif <UINT:index> nat-type nat internal-ip <IPV4ADDR:ipaddr> |
| 13 | <code>l34 ip link set netif &lt;UINT:index&gt; nat-type ( local-public &#124; full-cone-napt &#124; restricted-napt &#124; port-restricted-napt )</code> | 执行 l34 ip link set netif <UINT:index> nat-type ( local-public | full-cone-napt | restricted-napt | port-restricted-napt ) |
| 14 | <code>l34 ip link set netif &lt;UINT:index&gt; ( down &#124; up )</code> | 执行 l34 ip link set netif <UINT:index> ( down | up ) |
| 15 | <code>l34 ip link del netif &lt;UINT:index&gt;</code> | 执行 l34 ip link del netif <UINT:index> |
| 16 | <code>l34 ip neigh add &lt;IPV4ADDR:ipaddr&gt;  &lt;MACADDR:macaddr&gt;</code> | 执行 l34 ip neigh add <IPV4ADDR:ipaddr>  <MACADDR:macaddr> |
| 17 | <code>l34 ip neigh list { &lt;IPV4ADDR:ipaddr&gt; }</code> | 执行 l34 ip neigh list { <IPV4ADDR:ipaddr> } |
| 18 | <code>l34 ip neigh del &lt;IPV4ADDR:ipaddr&gt;</code> | 执行 l34 ip neigh del <IPV4ADDR:ipaddr> |
| 19 | <code>l34 ip route add default &lt;MACADDR:macaddr&gt; dev &lt;UINT:netifId&gt;</code> | 执行 l34 ip route add default <MACADDR:macaddr> dev <UINT:netifId> |
| 20 | <code>l34 ip route add &lt;IPV4ADDR:ipaddr&gt; prefix-len &lt;UINT:len&gt; via  &lt;MACADDR:macaddr&gt;  dev &lt;UINT:netifId&gt;</code> | 执行 l34 ip route add <IPV4ADDR:ipaddr> prefix-len <UINT:len> via  <MACADDR:macaddr>  dev <UINT:netifId> |
| 21 | <code>l34 ip route add &lt;IPV4ADDR:ipaddr&gt; prefix-len &lt;UINT:len&gt; ( trap &#124; drop ) dev &lt;UINT:netifId&gt;</code> | 执行 l34 ip route add <IPV4ADDR:ipaddr> prefix-len <UINT:len> ( trap | drop ) dev <UINT:netifId> |
| 22 | <code>l34 ip route list { &lt;UINT:index&gt; }</code> | 执行 l34 ip route list { <UINT:index> } |
| 23 | <code>l34 ip route del &lt;IPV4ADDR:ipaddr&gt; prefix-len &lt;UINT:len&gt;</code> | 执行 l34 ip route del <IPV4ADDR:ipaddr> prefix-len <UINT:len> |
| 24 | <code>l34 ip route del default</code> | 执行 l34 ip route del default |
| 25 | <code>l34 conntrack add dir ( upsteram &#124; downstream ) srcip &lt;IPV4ADDR:sip&gt; srcport &lt;UINT:sport&gt; dstip &lt;IPV4ADDR:dip&gt; dstport &lt;UINT:dport&gt; proto ( tcp &#124; udp ) natip &lt;IPV4ADDR:nip&gt; natport &lt;UINT:nport&gt; priority &lt;UINT:pri&gt;</code> | 执行 l34 conntrack add dir ( upsteram | downstream ) srcip <IPV4ADDR:sip> srcport <UINT:sport> dstip <IPV4ADDR:dip> dstport <UINT:dport> proto ( tcp | udp ) natip <IPV4ADDR:nip> natport <UINT:nport> priority <UINT:pri> |
| 26 | <code>l34 conntrack add dir ( upsteram &#124; downstream ) srcip &lt;IPV4ADDR:sip&gt; srcport &lt;UINT:sport&gt; dstip &lt;IPV4ADDR:dip&gt; dstport &lt;UINT:dport&gt; proto ( tcp &#124; udp ) natip &lt;IPV4ADDR:nip&gt; natport &lt;UINT:nport&gt;</code> | 执行 l34 conntrack add dir ( upsteram | downstream ) srcip <IPV4ADDR:sip> srcport <UINT:sport> dstip <IPV4ADDR:dip> dstport <UINT:dport> proto ( tcp | udp ) natip <IPV4ADDR:nip> natport <UINT:nport> |
| 27 | <code>l34 conntrack get srcip &lt;IPV4ADDR:sip&gt; srcport &lt;UINT:sport&gt; dstip &lt;IPV4ADDR:dip&gt; dstport &lt;UINT:dport&gt; proto ( tcp &#124; udp )</code> | 执行 l34 conntrack get srcip <IPV4ADDR:sip> srcport <UINT:sport> dstip <IPV4ADDR:dip> dstport <UINT:dport> proto ( tcp | udp ) |
| 28 | <code>l34 conntrack del  srcip &lt;IPV4ADDR:sip&gt; srcport &lt;UINT:sport&gt; dstip &lt;IPV4ADDR:dip&gt; dstport &lt;UINT:dport&gt; proto ( tcp &#124; udp )</code> | 执行 l34 conntrack del  srcip <IPV4ADDR:sip> srcport <UINT:sport> dstip <IPV4ADDR:dip> dstport <UINT:dport> proto ( tcp | udp ) |
| 29 | <code>l34 sys ( l34-route &#124; l3-nat &#124; l4-nat &#124; l3-checksum-error-allow &#124; l4-checksum-error-allow &#124; nat-attack-log &#124; ttl-minus &#124; fragement-to-cpu &#124; binding ) state ( enable &#124; disable )</code> | 执行 l34 sys ( l34-route | l3-nat | l4-nat | l3-checksum-error-allow | l4-checksum-error-allow | nat-attack-log | ttl-minus | fragement-to-cpu | binding ) state ( enable | disable ) |
| 30 | <code>l34 sys interface-decision-mode mode ( vlan-based &#124; port-based &#124; mac-based )</code> | 执行 l34 sys interface-decision-mode mode ( vlan-based | port-based | mac-based ) |
| 31 | <code>l34 sys  port-map  ( mac-port &#124; ext-port &#124; dslvc-port ) ( &lt;PORT_LIST:ports&gt; &#124; all ) dev &lt;UINT:index&gt;</code> | 执行 l34 sys  port-map  ( mac-port | ext-port | dslvc-port ) ( <PORT_LIST:ports> | all ) dev <UINT:index> |
| 32 | <code>l34 sys wan-route action ( drop &#124; trap-to-cpu &#124; forward )</code> | 执行 l34 sys wan-route action ( drop | trap-to-cpu | forward ) |
| 33 | <code>l34 sys list</code> | 执行 l34 sys list |
| 34 | <code>l34 ip6 route add default &lt;MACADDR:macaddr&gt; dev &lt;UINT:netifId&gt;</code> | 执行 l34 ip6 route add default <MACADDR:macaddr> dev <UINT:netifId> |
| 35 | <code>l34 ip6 route add &lt;IPV6ADDR:ip6addr&gt; prefix-len &lt;UINT:prefixlen&gt; via  &lt;MACADDR:macaddr&gt;  dev &lt;UINT:netifId&gt;</code> | 执行 l34 ip6 route add <IPV6ADDR:ip6addr> prefix-len <UINT:prefixlen> via  <MACADDR:macaddr>  dev <UINT:netifId> |
| 36 | <code>l34 ip6 route add &lt;IPV6ADDR:ip6addr&gt; prefix-len &lt;UINT:prefixlen&gt; ( trap &#124; drop ) dev &lt;UINT:netifId&gt;</code> | 执行 l34 ip6 route add <IPV6ADDR:ip6addr> prefix-len <UINT:prefixlen> ( trap | drop ) dev <UINT:netifId> |
| 37 | <code>l34 ip6 route list { &lt;UINT:index&gt; }</code> | 执行 l34 ip6 route list { <UINT:index> } |
| 38 | <code>l34 ip6 route del  &lt;IPV6ADDR:ip6addr&gt; prefix-len &lt;UINT:prefixlen&gt;</code> | 执行 l34 ip6 route del  <IPV6ADDR:ip6addr> prefix-len <UINT:prefixlen> |
| 39 | <code>l34 ip6 route del default</code> | 执行 l34 ip6 route del default |
| 40 | <code>l34 ip6 neigh add &lt;IPV6ADDR:ip6addr&gt; lladdr &lt;MACADDR:macaddr&gt;</code> | 执行 l34 ip6 neigh add <IPV6ADDR:ip6addr> lladdr <MACADDR:macaddr> |
| 41 | <code>l34 ip6 neigh del &lt;IPV6ADDR:ip6addr&gt;</code> | 执行 l34 ip6 neigh del <IPV6ADDR:ip6addr> |
| 42 | <code>l34 ip6 neigh list { &lt;IPV6ADDR:ip6addr&gt; }</code> | 执行 l34 ip6 neigh list { <IPV6ADDR:ip6addr> } |
| 43 | <code>l34 ip6 addr add &lt;IPV6ADDR:ip6addr&gt; prefix-len &lt;UINT:prefixlen&gt; dev &lt;UINT:netifId&gt;</code> | 执行 l34 ip6 addr add <IPV6ADDR:ip6addr> prefix-len <UINT:prefixlen> dev <UINT:netifId> |
| 44 | <code>l34 ip6 addr del &lt;IPV6ADDR:ip6addr&gt; prefix-len &lt;UINT:prefixlen&gt; dev &lt;UINT:netifId&gt;</code> | 执行 l34 ip6 addr del <IPV6ADDR:ip6addr> prefix-len <UINT:prefixlen> dev <UINT:netifId> |

## oam（12 条）

OAM：以太网 OAM 链路检测与环回。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>oam init</code> | 初始化配置 |
| 2 | <code>oam dump</code> | 导出配置 |
| 3 | <code>oam get state</code> | 查询配置 |
| 4 | <code>oam set state ( disable &#124; enable )</code> | 设置配置（开关） |
| 5 | <code>oam get port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | 查询端口（ports） |
| 6 | <code>oam set port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | 设置端口（开关）（ports） |
| 7 | <code>oam get multiplexer port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | 查询端口（ports） |
| 8 | <code>oam set multiplexer port ( &lt;PORT_LIST:ports&gt; &#124; all ) action ( forward &#124; discard &#124; from-cpu-only )</code> | 设置动作（ports） |
| 9 | <code>oam get parser port ( &lt;PORT_LIST:port&gt; &#124; all )</code> | 查询端口（port） |
| 10 | <code>oam set parser port ( &lt;PORT_LIST:port&gt; &#124; all ) action ( forward &#124; loopback &#124; discard )</code> | 设置动作（port） |
| 11 | <code>oam set trap-priority &lt;UINT:priority&gt;</code> | 设置上送优先级（priority） |
| 12 | <code>oam get trap-priority</code> | 查询上送优先级 |

## rma（5 条）

RMA：保留 MAC 地址表（免于老化/学习）。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>rma dump</code> | 导出配置 |
| 2 | <code>rma set priority &lt;UINT:priority&gt;</code> | 设置配置（priority） |
| 3 | <code>rma get priority</code> | 查询配置 |
| 4 | <code>rma set address &lt;UINT:rma_tail&gt; action ( drop &#124; forward &#124; forward-exclude-cpu &#124; trap-to-cpu )</code> | 设置动作（rma_tail） |
| 5 | <code>rma get address &lt;UINT:rma_tail&gt; action</code> | 查询动作（rma_tail） |

## iol（6 条）

IOL：内部环回测试。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>iol set max-length state ( disable &#124; enable )</code> | 设置配置（开关） |
| 2 | <code>iol get max-length</code> | 查询配置 |
| 3 | <code>iol set error-length state ( disable &#124; enable )</code> | 设置配置（开关） |
| 4 | <code>iol get error-length</code> | 查询配置 |
| 5 | <code>iol set 16-collision state ( disable &#124; enable )</code> | 设置配置（开关） |
| 6 | <code>iol get 16-collision</code> | 查询配置 |

## ppstod（17 条）

PPS-ToD：秒脉冲与时间同步帧。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>ppstod dump frame</code> | 导出配置 |
| 2 | <code>ppstod get baud-rate</code> | 查询配置 |
| 3 | <code>ppstod get delay</code> | 查询配置 |
| 4 | <code>ppstod get frame data offset &lt;UINT:offset&gt;</code> | 查询配置（offset） |
| 5 | <code>ppstod get frame len</code> | 查询配置 |
| 6 | <code>ppstod get mode</code> | 查询模式 |
| 7 | <code>ppstod get pulse-width</code> | 查询配置 |
| 8 | <code>ppstod get sarp-gps-week</code> | 查询配置 |
| 9 | <code>ppstod get sarp-utc-sec</code> | 查询安全 |
| 10 | <code>ppstod init</code> | 初始化配置 |
| 11 | <code>ppstod set baud-rate ( 115200 &#124; 19200 &#124; 9600 &#124; 4800 &#124; 2400 )</code> | 设置配置 |
| 12 | <code>ppstod set delay &lt;UINT:delay&gt;</code> | 设置配置（delay） |
| 13 | <code>ppstod set frame data offset &lt;UINT:offset&gt; value &lt;UINT:value&gt;</code> | 设置配置（offset、value） |
| 14 | <code>ppstod set frame len &lt;UINT:len&gt;</code> | 设置配置（len） |
| 15 | <code>ppstod set mode ( hardware &#124; software )</code> | 设置模式 |
| 16 | <code>ppstod set pulse-width &lt;UINT:width&gt;</code> | 设置配置（width） |
| 17 | <code>ppstod set sarp-gps-week &lt;UINT:week&gt;</code> | 设置配置（week） |

## sdk（2 条）

SDK 自测：按测试组/用例号跑内置用例。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>sdk test group &lt;STRING:item&gt;</code> | 自测配置（item） |
| 2 | <code>sdk test case-id &lt;UINT:start&gt; { &lt;UINT:end&gt; }</code> | 自测配置（start、end） |

## diag_shell（1 条）

diagshell 自身：exit 退出。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>exit</code> | 执行 exit |

## epon（99 条）

EPON MAC：注册、测距、DBA、告警。属于 PON 域，不在本指南的交换机范围。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>epon init</code> | 初始化配置 |
| 2 | <code>epon get bypass-fec state</code> | 查询配置 |
| 3 | <code>epon set bypass-fec state ( disable &#124; enable )</code> | 设置配置（开关） |
| 4 | <code>epon get llid-table &lt;UINT:index&gt;</code> | 查询表（index） |
| 5 | <code>epon get llid-table</code> | 查询表 |
| 6 | <code>epon set llid-table &lt;UINT:index&gt; state ( disable &#124; enable )</code> | 设置表（开关）（index） |
| 7 | <code>epon set llid-table &lt;UINT:index&gt; llid &lt;UINT:llid&gt;</code> | 设置表（index、llid） |
| 8 | <code>epon set llid-table &lt;UINT:index&gt; report-timer &lt;UINT:timer&gt;</code> | 设置表（index、timer） |
| 9 | <code>epon get mpcp-gate action</code> | 查询动作 |
| 10 | <code>epon set mpcp-gate action ( asic-only &#124; trap-and-asic )</code> | 设置动作 |
| 11 | <code>epon get mpcp-invalid-len action</code> | 查询动作 |
| 12 | <code>epon set mpcp-invalid-len action ( drop &#124; pass )</code> | 设置动作 |
| 13 | <code>epon get register mode</code> | 查询模式 |
| 14 | <code>epon set register mode ( asic &#124; sw )</code> | 设置模式 |
| 15 | <code>epon get register llid-idx</code> | 查询寄存器 |
| 16 | <code>epon set register llid-idx &lt;UINT:index&gt;</code> | 设置寄存器（index） |
| 17 | <code>epon get register state</code> | 查询寄存器 |
| 18 | <code>epon set register state ( disable &#124; enable )</code> | 设置寄存器（开关） |
| 19 | <code>epon get register mac-address</code> | 查询MAC 地址 |
| 20 | <code>epon set register mac-address &lt;MACADDR:mac&gt;</code> | 设置MAC 地址（mac） |
| 21 | <code>epon get register pendding-grant</code> | 查询寄存器 |
| 22 | <code>epon set register pendding-grant &lt;UINT:number&gt;</code> | 设置寄存器（number） |
| 23 | <code>epon set force-laser-on state ( disable &#124; enable )</code> | 设置配置（开关） |
| 24 | <code>epon get force-laser-on state</code> | 查询配置 |
| 25 | <code>epon get local-time</code> | 查询时间 |
| 26 | <code>epon get grant-shift</code> | 查询配置 |
| 27 | <code>epon set grant-shift &lt;UINT:number&gt;</code> | 设置配置（number） |
| 28 | <code>epon get discovery-shift</code> | 查询配置 |
| 29 | <code>epon set discovery-shift &lt;UINT:number&gt;</code> | 设置配置（number） |
| 30 | <code>epon get discovery-random-delay state</code> | 查询配置 |
| 31 | <code>epon set discovery-random-delay state ( disable &#124; enable )</code> | 设置配置（开关） |
| 32 | <code>epon get mpcp-gate-trap type</code> | 查询上送 |
| 33 | <code>epon set mpcp-gate-trap type ( all &#124; discovery &#124; normal )</code> | 设置RMA |
| 34 | <code>epon get reg-ack flag</code> | 查询配置 |
| 35 | <code>epon set reg-ack flag &lt;UINT:value&gt;</code> | 设置配置（value） |
| 36 | <code>epon get reg-ack llid-idx</code> | 查询配置 |
| 37 | <code>epon set reg-ack llid-idx &lt;UINT:value&gt;</code> | 设置配置（value） |
| 38 | <code>epon set reg-ack trigger</code> | 设置配置 |
| 39 | <code>epon get laser-on time</code> | 查询时间 |
| 40 | <code>epon set laser-on time &lt;UINT:value&gt;</code> | 设置时间（value） |
| 41 | <code>epon get laser-off time</code> | 查询时间 |
| 42 | <code>epon set laser-off time &lt;UINT:value&gt;</code> | 设置时间（value） |
| 43 | <code>epon get laser-on shift-time</code> | 查询时间 |
| 44 | <code>epon set laser-on shift-time &lt;UINT:value&gt;</code> | 设置时间（value） |
| 45 | <code>epon get laser-off shift-time</code> | 查询时间 |
| 46 | <code>epon set laser-off shift-time &lt;UINT:value&gt;</code> | 设置时间（value） |
| 47 | <code>epon get sync-time</code> | 查询时间 |
| 48 | <code>epon set sync-time &lt;UINT:value&gt;</code> | 设置时间（value） |
| 49 | <code>epon active llid-idx &lt;UINT:value&gt;</code> | 执行 epon active llid-idx <UINT:value> |
| 50 | <code>epon de-active llid-idx &lt;UINT:value&gt;</code> | 执行 epon de-active llid-idx <UINT:value> |
| 51 | <code>epon set report-mode ( normal &#124; report-0-f &#124; force-0 &#124; force-f )</code> | 设置模式 |
| 52 | <code>epon get report-mode</code> | 查询模式 |
| 53 | <code>epon dump mib-counter { &lt;UINT:llididx&gt; }</code> | 导出配置（llididx） |
| 54 | <code>epon reset mib-counter { &lt;UINT:llididx&gt; }</code> | 重置配置（llididx） |
| 55 | <code>epon set us-fec state ( disable &#124; enable )</code> | 设置配置（开关） |
| 56 | <code>epon get us-fec state</code> | 查询配置 |
| 57 | <code>epon set ds-fec state ( disable &#124; enable )</code> | 设置配置（开关） |
| 58 | <code>epon get ds-fec state</code> | 查询配置 |
| 59 | <code>epon set fec-global state ( disable &#124; enable )</code> | 设置配置（开关） |
| 60 | <code>epon get fec-global state</code> | 查询配置 |
| 61 | <code>epon set laser-polarity mode ( low &#124; high )</code> | 设置模式 |
| 62 | <code>epon get laser-polarity mode</code> | 查询模式 |
| 63 | <code>epon set laser-state mode ( normal &#124; force-on &#124; force-off )</code> | 设置模式 |
| 64 | <code>epon get laser-state mode</code> | 查询模式 |
| 65 | <code>epon set threshold-report llid-idx &lt;UINT:index&gt; queue-set &lt;UINT:qnum&gt; th1 &lt;UINT:th1&gt; th2 &lt;UINT:th2&gt;  th3 &lt;UINT:th3&gt;</code> | 设置端口（index、qnum、th1） |
| 66 | <code>epon get threshold-report llid-idx &lt;UINT:index&gt;</code> | 查询端口（index） |
| 67 | <code>epon set llid-table &lt;UINT:index&gt; llid &lt;UINT:llid&gt;</code> | 设置表（index、llid） |
| 68 | <code>epon set llid-table &lt;UINT:index&gt; report-timer &lt;UINT:timer&gt;</code> | 设置表（index、timer） |
| 69 | <code>epon get priority-to-sid llid-idx &lt;UINT:llid_idx&gt;</code> | 查询配置（llid_idx） |
| 70 | <code>epon set priority-to-sid llid-idx &lt;UINT:llid_idx&gt; table &lt;UINT:index&gt;</code> | 设置表（llid_idx、index） |
| 71 | <code>epon set gate-analysis start ( all-gate &#124; discovery-gate )</code> | 设置配置 |
| 72 | <code>epon set gate-analysis start selected-llid &lt;UINT:llididx&gt;</code> | 设置配置（llididx） |
| 73 | <code>epon dump gate-analysis from &lt;UINT:index1&gt; to &lt;UINT:index2&gt;</code> | 导出配置（index1、index2） |
| 74 | <code>epon set interrupt ( los &#124; register-ok &#124; mpcp-timeout &#124; time-drift &#124; 1pps ) state ( disable &#124; enable )</code> | 设置寄存器（开关） |
| 75 | <code>epon dump debug timer</code> | 导出时间 |
| 76 | <code>epon dump debug counter</code> | 导出配置 |
| 77 | <code>epon set debug-timer ( adj-bc &#124; dy-adjbc &#124; rpt-tmg &#124; reg-tmg &#124; qu-tmg &#124; sch-lantency ) &lt;UINT:value&gt;</code> | 设置时间（value） |
| 78 | <code>epon set rtt-adj ( increase &#124; decrease ) &lt;UINT:value&gt;</code> | 设置配置（value） |
| 79 | <code>epon get rtt-adj</code> | 查询配置 |
| 80 | <code>epon set program-grant llid-idx &lt;UINT:index&gt; &lt;UINT:length&gt;</code> | 设置配置（index、length） |
| 81 | <code>epon set stop-local-time state ( enable &#124; disable )</code> | 设置时间（开关） |
| 82 | <code>epon get stop-local-time state</code> | 查询时间 |
| 83 | <code>epon set stop-sync-olt-localtime state ( enable &#124; disable )</code> | 设置时间（开关） |
| 84 | <code>epon get stop-sync-olt-localtime state</code> | 查询时间 |
| 85 | <code>epon set grant-shift ( add &#124; del ) &lt;UINT:value&gt;</code> | 设置配置（value） |
| 86 | <code>epon set test-reg ( PRG_EPON_GN0 &#124; PRG_EPON_GN1 &#124; PRG_EPON_GN2 ) &lt;UINT:value&gt;</code> | 设置配置（value） |
| 87 | <code>epon get test-reg ( PRG_EPON_GN0 &#124; PRG_EPON_GN1 &#124; PRG_EPON_GN2 )</code> | 查询配置 |
| 88 | <code>epon set force-prbs ( off &#124; prbs31 &#124; prbs23 &#124; prbs15 &#124; prbs11 &#124; prbs09 &#124; prbs07 &#124; prbs03 )</code> | 设置配置 |
| 89 | <code>epon get force-prbs</code> | 查询配置 |
| 90 | <code>epon get multi-llid-mode</code> | 查询模式 |
| 91 | <code>epon set multi-llid-mode ( 8-LLID-4-queue &#124; 4-LLID-8-queue )</code> | 设置模式 |
| 92 | <code>epon set auto-powersaving state ( enable &#124; disable )</code> | 设置配置（开关） |
| 93 | <code>epon get auto-powersaving state</code> | 查询配置 |
| 94 | <code>epon set auto-powersaving-oe-recover-time &lt;UINT:value&gt;</code> | 设置时间（value） |
| 95 | <code>epon get auto-powersaving-oe-recover-time</code> | 查询时间 |
| 96 | <code>epon set report-queue-set &lt;UINT:value&gt;</code> | 设置端口（value） |
| 97 | <code>epon get report-queue-set</code> | 查询端口 |
| 98 | <code>epon set threshold-report queue &lt;UINT:index&gt; th1 &lt;UINT:th1&gt; th2 &lt;UINT:th2&gt;  th3 &lt;UINT:th3&gt;</code> | 设置端口（index、th1、th2） |
| 99 | <code>epon get threshold-report queue &lt;UINT:index&gt;</code> | 查询端口（index） |

## gpon（90 条）

GPON MAC：ONU 激活、PLOAM、告警。属于 PON 域。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>gpon set serialnumber &lt;STRING:sn&gt;</code> | 设置配置（sn） |
| 2 | <code>gpon get serialnumber</code> | 查询配置 |
| 3 | <code>gpon set serial-number &lt;STRING:vendor_id&gt; &lt;UINT:serial_number&gt;</code> | 设置配置（vendor_id、serial_number） |
| 4 | <code>gpon get serial-number</code> | 查询配置 |
| 5 | <code>gpon set serial-number-hex &lt;STRING:vendor_id&gt; &lt;STRING:serial_number&gt;</code> | 设置配置（vendor_id、serial_number） |
| 6 | <code>gpon get serial-number-hex</code> | 查询配置 |
| 7 | <code>gpon set password &lt;STRING:password&gt;</code> | 设置配置（password） |
| 8 | <code>gpon get password</code> | 查询配置 |
| 9 | <code>gpon set password-hex &lt;STRING:password&gt;</code> | 设置配置（password） |
| 10 | <code>gpon get password-hex</code> | 查询配置 |
| 11 | <code>gpon set active-timer to1 &lt;UINT:to1_timer&gt; to2 &lt;UINT:to2_timer&gt;</code> | 设置时间（to1_timer、to2_timer） |
| 12 | <code>gpon get active-timer</code> | 查询时间 |
| 13 | <code>gpon set ds-laser ( opt-los &#124; cdr-los ) state ( enable &#124; disable ) polarity ( high &#124; low )</code> | 设置配置（开关） |
| 14 | <code>gpon set ds-laser los-holdover ( enable &#124; disable )</code> | 设置配置（开关） |
| 15 | <code>gpon set ds-phy descramble ( enable &#124; disable )</code> | 设置配置（开关） |
| 16 | <code>gpon set ds-phy fec-state ( enable &#124; disable ) fec-threshold &lt;UINT:threshold&gt;</code> | 设置配置（开关）（threshold） |
| 17 | <code>gpon set ds-ploam ( drop-crc-error &#124; filter-onuid &#124; accept-broadcast ) ( enable &#124; disable )</code> | 设置OAM（开关） |
| 18 | <code>gpon set ds-bwmap ( drop-crc-error &#124; filter-onuid &#124; strict-plen ) ( enable &#124; disable )</code> | 设置配置（开关） |
| 19 | <code>gpon set ds-gem assembly-threshold &lt;UINT:threshold&gt;</code> | 设置配置（threshold） |
| 20 | <code>gpon set ds-eth drop-crc-error ( enable &#124; disable )</code> | 设置配置（开关） |
| 21 | <code>gpon set ds-eth pti-pettern &lt;UINT:pettern&gt; pti-mask &lt;UINT:mask&gt;</code> | 设置配置（pettern、mask） |
| 22 | <code>gpon set ds-omci pti-pettern &lt;UINT:pettern&gt; pti-mask &lt;UINT:mask&gt;</code> | 设置配置（pettern、mask） |
| 23 | <code>gpon get ( ds-laser &#124; ds-phy &#124; ds-ploam &#124; ds-bwmap &#124; ds-gem &#124; ds-eth &#124; ds-omci )</code> | 查询OAM |
| 24 | <code>gpon set us-laser on-offset &lt;UINT:on_offset&gt; off-offset &lt;UINT:off_offset&gt;</code> | 设置配置（on_offset、off_offset） |
| 25 | <code>gpon set us-phy scramble ( enable &#124; disable )</code> | 设置配置（开关） |
| 26 | <code>gpon set us-phy burst-polarity ( high &#124; low )</code> | 设置配置 |
| 27 | <code>gpon set us-phy auto-sstart ( enable &#124; disable )</code> | 设置配置（开关） |
| 28 | <code>gpon set us-phy suppress-laser ( enable &#124; disable )</code> | 设置配置（开关） |
| 29 | <code>gpon set us-ploam state ( enable &#124; disable )</code> | 设置OAM（开关） |
| 30 | <code>gpon set us-dbr state ( enable &#124; disable )</code> | 设置配置（开关） |
| 31 | <code>gpon get ( us-laser &#124; us-phy &#124; us-ploam &#124; us-dbr )</code> | 查询OAM |
| 32 | <code>gpon activate init-state ( o1 &#124; o7 )</code> | 执行 gpon activate init-state ( o1 | o7 ) |
| 33 | <code>gpon deactivate</code> | 执行 gpon deactivate |
| 34 | <code>gpon get onu-state</code> | 查询配置 |
| 35 | <code>gpon add tcont alloc-id &lt;UINT:id&gt;</code> | 添加配置（id） |
| 36 | <code>gpon del tcont alloc-id &lt;UINT:id&gt;</code> | 删除配置（id） |
| 37 | <code>gpon get tcont alloc-id &lt;UINT:id&gt;</code> | 查询配置（id） |
| 38 | <code>gpon add ds-flow flow-id &lt;UINT:id&gt; gem-port &lt;UINT:gem&gt; ether { multicast } { aes }</code> | 添加端口（id、gem） |
| 39 | <code>gpon add ds-flow flow-id &lt;UINT:id&gt; gem-port &lt;UINT:gem&gt; omci { aes }</code> | 添加端口（id、gem） |
| 40 | <code>gpon del ds-flow flow-id &lt;UINT:id&gt;</code> | 删除配置（id） |
| 41 | <code>gpon get ds-flow flow-id &lt;UINT:id&gt;</code> | 查询配置（id） |
| 42 | <code>gpon add us-flow flow-id &lt;UINT:id&gt; gem-port &lt;UINT:gem&gt; ( ether &#124; omci )</code> | 添加端口（id、gem） |
| 43 | <code>gpon del us-flow flow-id &lt;UINT:id&gt;</code> | 删除配置（id） |
| 44 | <code>gpon get us-flow flow-id &lt;UINT:id&gt;</code> | 查询配置（id） |
| 45 | <code>gpon set multicast-filter ( broadcast-pass &#124; non-multicast-pass ) ( enable &#124; disable )</code> | 设置配置（开关） |
| 46 | <code>gpon set multicast-filter ( prefix-ip &#124; prefix-ip6 ) &lt;UINT:prefix&gt;</code> | 设置配置（prefix） |
| 47 | <code>gpon set multicast-filter ( force-ip &#124; force-ip6 ) ( pass &#124; drop &#124; normal )</code> | 设置RMA |
| 48 | <code>gpon set multicast-filter filter-mode ( include &#124; exclude )</code> | 设置模式 |
| 49 | <code>gpon get multicast-filter</code> | 查询配置 |
| 50 | <code>gpon add multicast-filter-entry mac-address &lt;MACADDR:mac&gt;</code> | 添加MAC 地址（mac） |
| 51 | <code>gpon del multicast-filter-entry mac-address &lt;MACADDR:mac&gt;</code> | 删除MAC 地址（mac） |
| 52 | <code>gpon get multicast-filter-entry index &lt;UINT:index&gt;</code> | 查询表项（index） |
| 53 | <code>gpon set rdi ( enable &#124; disable )</code> | 设置配置（开关） |
| 54 | <code>gpon get rdi</code> | 查询配置 |
| 55 | <code>gpon get alarm-status</code> | 查询配置 |
| 56 | <code>gpon set tx-laser ( force-on &#124; force-off &#124; normal )</code> | 设置RMA |
| 57 | <code>gpon set tx-force-idle ( enable &#124; disable )</code> | 设置配置（开关） |
| 58 | <code>gpon set force-prbs ( off &#124; prbs31 &#124; prbs23 &#124; prbs15 &#124; prbs7 )</code> | 设置配置 |
| 59 | <code>gpon get tx</code> | 查询配置 |
| 60 | <code>gpon show ( gtc &#124; tcont &#124; ds-flow &#124; us-flow &#124; multicast-filter-entry )</code> | 显示表项 |
| 61 | <code>gpon show counter global ( active &#124; ds-phy &#124; ds-plm &#124; ds-bw &#124; ds-gem &#124; ds-eth &#124; ds-omci &#124; us-phy &#124; us-dbr &#124; us-plm &#124; us-gem &#124; us-eth &#124; us-omci )</code> | 显示配置 |
| 62 | <code>gpon show counter tcont &lt;UINT:tcont_id&gt;</code> | 显示配置（tcont_id） |
| 63 | <code>gpon show counter flow &lt;UINT:flow_id&gt;</code> | 显示配置（flow_id） |
| 64 | <code>gpon init</code> | 初始化配置 |
| 65 | <code>gpon deinit</code> | 执行 gpon deinit |
| 66 | <code>gpon set debug ( enable &#124; disable )</code> | 设置配置（开关） |
| 67 | <code>gpon set debug ( enable &#124; disable ) ( all &#124; error &#124; warning &#124; normal &#124; info &#124; ploam &#124; omci &#124; debug )</code> | 设置OAM（开关） |
| 68 | <code>gpon reg-get page &lt;UINT:page&gt; offset &lt;UINT:offset&gt;</code> | 执行 gpon reg-get page <UINT:page> offset <UINT:offset> |
| 69 | <code>gpon reg-set page &lt;UINT:page&gt; offset &lt;UINT:offset&gt; value &lt;UINT:value&gt;</code> | 执行 gpon reg-set page <UINT:page> offset <UINT:offset> value <UINT:value> |
| 70 | <code>gpon unit-test &lt;UINT:id&gt;</code> | 执行 gpon unit-test <UINT:id> |
| 71 | <code>gpon pkt-gen-buf item &lt;UINT:item&gt; da &lt;MACADDR:dmac&gt; sa &lt;MACADDR:smac&gt; vid &lt;UINT:vid&gt; pattern &lt;UINT:pattern&gt; length &lt;UINT:length&gt;</code> | 执行 gpon pkt-gen-buf item <UINT:item> da <MACADDR:dmac> sa <MACADDR:smac> vid <UINT:vid> pattern <UINT:pattern> length <UINT:length> |
| 72 | <code>gpon pkt-gen-cfg item &lt;UINT:item&gt; tcont &lt;UINT:tcont&gt; gem &lt;UINT:gem&gt; tx-length &lt;UINT:length&gt; { omci }</code> | 执行 gpon pkt-gen-cfg item <UINT:item> tcont <UINT:tcont> gem <UINT:gem> tx-length <UINT:length> { omci } |
| 73 | <code>gpon omci-tx &lt;UINT:data1&gt; &lt;UINT:data2&gt; &lt;UINT:data3&gt; &lt;UINT:data4&gt; &lt;UINT:data5&gt; &lt;UINT:data6&gt; &lt;UINT:data7&gt; &lt;UINT:data8&gt; &lt;UINT:data9&gt; &lt;UINT:data10&gt; &lt;UINT:data11&gt; &lt;UINT:data12&gt;</code> | 执行 gpon omci-tx <UINT:data1> <UINT:data2> <UINT:data3> <UINT:data4> <UINT:data5> <UINT:data6> <UINT:data7> <UINT:data8> <UINT:data9> <UINT:data10> <UINT:data11> <UINT:data12> |
| 74 | <code>gpon set auto-tcont ( enable &#124; disable )</code> | 设置配置（开关） |
| 75 | <code>gpon get auto-tcont</code> | 查询配置 |
| 76 | <code>gpon set auto-boh ( enable &#124; disable )</code> | 设置配置（开关） |
| 77 | <code>gpon get auto-boh</code> | 查询配置 |
| 78 | <code>gpon set eqd-offset ( plus &#124; minus ) &lt;UINT:offset&gt;</code> | 设置配置（offset） |
| 79 | <code>gpon get eqd-offset</code> | 查询配置 |
| 80 | <code>gpon set aes-framecnt &lt;UINT:framecnt&gt;</code> | 设置配置（framecnt） |
| 81 | <code>gpon get aes-framecnt</code> | 查询配置 |
| 82 | <code>gpon set aes-key &lt;UINT:byte0&gt; &lt;UINT:byte1&gt; &lt;UINT:byte2&gt; &lt;UINT:byte3&gt; &lt;UINT:byte4&gt; &lt;UINT:byte5&gt; &lt;UINT:byte6&gt; &lt;UINT:byte7&gt; &lt;UINT:byte8&gt; &lt;UINT:byte9&gt; &lt;UINT:byte10&gt; &lt;UINT:byte11&gt; &lt;UINT:byte12&gt; &lt;UINT:byte13&gt; &lt;UINT:byte14&gt; &lt;UINT:byte15&gt;</code> | 设置配置（byte0、byte1、byte2） |
| 83 | <code>gpon get bwmap &lt;UINT:count&gt; &lt;UINT:time&gt;</code> | 查询时间（count、time） |
| 84 | <code>gpon get dbru-block-size</code> | 查询配置 |
| 85 | <code>gpon set dbru-block-size &lt;UINT:size&gt;</code> | 设置配置（size） |
| 86 | <code>gpon set rogue-ont state ( enable &#124; disable )</code> | 设置配置（开关） |
| 87 | <code>gpon set ber-timer state ( enable &#124; disable )</code> | 设置时间（开关） |
| 88 | <code>gpon get rogue-sd-cnt</code> | 查询配置 |
| 89 | <code>gpon get pps-cnt</code> | 查询配置 |
| 90 | <code>gpon check omci-crc</code> | 检查配置 |

## ponmac（52 条）

PON MAC 公共层：模式、复位、计数。属于 PON 域。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>pon init</code> | 执行 pon init |
| 2 | <code>pon clear</code> | 执行 pon clear |
| 3 | <code>pon set drain-out t-cont &lt;UINT:tcont&gt; queue-id &lt;MASK_LIST:qid&gt;</code> | 执行 pon set drain-out t-cont <UINT:tcont> queue-id <MASK_LIST:qid> |
| 4 | <code>pon set drain-out t-cont &lt;UINT:tcont&gt;</code> | 执行 pon set drain-out t-cont <UINT:tcont> |
| 5 | <code>pon get drain-out status</code> | 执行 pon get drain-out status |
| 6 | <code>pon get stream &lt;MASK_LIST:sid&gt;</code> | 执行 pon get stream <MASK_LIST:sid> |
| 7 | <code>pon set stream &lt;MASK_LIST:sid&gt; t-cont &lt;UINT:tcont&gt; queue-id &lt;UINT:qid&gt;</code> | 执行 pon set stream <MASK_LIST:sid> t-cont <UINT:tcont> queue-id <UINT:qid> |
| 8 | <code>pon set stream &lt;MASK_LIST:sid&gt; llid &lt;UINT:llid&gt; queue-id &lt;UINT:qid&gt;</code> | 执行 pon set stream <MASK_LIST:sid> llid <UINT:llid> queue-id <UINT:qid> |
| 9 | <code>pon set stream &lt;MASK_LIST:sid&gt; state ( enable &#124; disable )</code> | 执行 pon set stream <MASK_LIST:sid> state ( enable | disable ) |
| 10 | <code>pon get t-cont &lt;UINT:tcont&gt;</code> | 执行 pon get t-cont <UINT:tcont> |
| 11 | <code>pon get t-cont &lt;UINT:tcont&gt; queue-id &lt;UINT:qid&gt;</code> | 执行 pon get t-cont <UINT:tcont> queue-id <UINT:qid> |
| 12 | <code>pon add t-cont &lt;UINT:tcont&gt; queue-id &lt;UINT:qid&gt;</code> | 执行 pon add t-cont <UINT:tcont> queue-id <UINT:qid> |
| 13 | <code>pon del t-cont &lt;UINT:tcont&gt; queue-id &lt;UINT:qid&gt;</code> | 执行 pon del t-cont <UINT:tcont> queue-id <UINT:qid> |
| 14 | <code>pon set t-cont &lt;UINT:tcont&gt; queue-id &lt;UINT:qid&gt; pir rate &lt;UINT:rate&gt;</code> | 执行 pon set t-cont <UINT:tcont> queue-id <UINT:qid> pir rate <UINT:rate> |
| 15 | <code>pon set t-cont &lt;UINT:tcont&gt; queue-id &lt;UINT:qid&gt; cir rate &lt;UINT:rate&gt;</code> | 执行 pon set t-cont <UINT:tcont> queue-id <UINT:qid> cir rate <UINT:rate> |
| 16 | <code>pon set t-cont &lt;UINT:tcont&gt; queue-id &lt;UINT:qid&gt; scheduling type ( strict &#124; wfq &#124; car )</code> | 执行 pon set t-cont <UINT:tcont> queue-id <UINT:qid> scheduling type ( strict | wfq | car ) |
| 17 | <code>pon set t-cont &lt;UINT:tcont&gt; queue-id &lt;UINT:qid&gt; scheduling weight &lt;UINT:weight&gt;</code> | 执行 pon set t-cont <UINT:tcont> queue-id <UINT:qid> scheduling weight <UINT:weight> |
| 18 | <code>pon set t-cont &lt;UINT:tcont&gt; queue-id &lt;UINT:qid&gt; egress-drop state ( enable &#124; disable )</code> | 执行 pon set t-cont <UINT:tcont> queue-id <UINT:qid> egress-drop state ( enable | disable ) |
| 19 | <code>pon get llid &lt;UINT:llid&gt; queue-id &lt;UINT:qid&gt;</code> | 执行 pon get llid <UINT:llid> queue-id <UINT:qid> |
| 20 | <code>pon add llid &lt;UINT:llid&gt; queue-id &lt;UINT:qid&gt;</code> | 执行 pon add llid <UINT:llid> queue-id <UINT:qid> |
| 21 | <code>pon del llid &lt;UINT:llid&gt; queue-id &lt;UINT:qid&gt;</code> | 执行 pon del llid <UINT:llid> queue-id <UINT:qid> |
| 22 | <code>pon set llid &lt;UINT:llid&gt; queue-id &lt;UINT:qid&gt; pir rate &lt;UINT:rate&gt;</code> | 执行 pon set llid <UINT:llid> queue-id <UINT:qid> pir rate <UINT:rate> |
| 23 | <code>pon set llid &lt;UINT:llid&gt; queue-id &lt;UINT:qid&gt; cir rate &lt;UINT:rate&gt;</code> | 执行 pon set llid <UINT:llid> queue-id <UINT:qid> cir rate <UINT:rate> |
| 24 | <code>pon set llid &lt;UINT:llid&gt; queue-id &lt;UINT:qid&gt; scheduling type ( strict &#124; wfq )</code> | 执行 pon set llid <UINT:llid> queue-id <UINT:qid> scheduling type ( strict | wfq ) |
| 25 | <code>pon set llid &lt;UINT:llid&gt; queue-id &lt;UINT:qid&gt; scheduling weight &lt;UINT:weight&gt;</code> | 执行 pon set llid <UINT:llid> queue-id <UINT:qid> scheduling weight <UINT:weight> |
| 26 | <code>pon set llid &lt;UINT:llid&gt; queue-id &lt;UINT:qid&gt; egress-drop state ( enable &#124; disable )</code> | 执行 pon set llid <UINT:llid> queue-id <UINT:qid> egress-drop state ( enable | disable ) |
| 27 | <code>pon get t-cont &lt;UINT:tcont&gt; queue-list</code> | 执行 pon get t-cont <UINT:tcont> queue-list |
| 28 | <code>pon get llid &lt;UINT:llid&gt; queue-list</code> | 执行 pon get llid <UINT:llid> queue-list |
| 29 | <code>pon reset</code> | 执行 pon reset |
| 30 | <code>pon get transceiver ( vendor-name &#124; sn &#124; part-number &#124; temperature &#124; voltage &#124; bias-current &#124; tx-power &#124; rx-power )</code> | 执行 pon get transceiver ( vendor-name | sn | part-number | temperature | voltage | bias-current | tx-power | rx-power ) |
| 31 | <code>pon set transceiver tx-power scale &lt;UINT:scale&gt;</code> | 执行 pon set transceiver tx-power scale <UINT:scale> |
| 32 | <code>pon set scheduling-type ( wfq &#124; wrr )</code> | 执行 pon set scheduling-type ( wfq | wrr ) |
| 33 | <code>pon get scheduling-type</code> | 执行 pon get scheduling-type |
| 34 | <code>pon set schedule-id &lt;UINT:id&gt; rate &lt;UINT:rate&gt;</code> | 执行 pon set schedule-id <UINT:id> rate <UINT:rate> |
| 35 | <code>pon get schedule-id &lt;UINT:id&gt; rate</code> | 执行 pon get schedule-id <UINT:id> rate |
| 36 | <code>pon set egress rate &lt;UINT:rate&gt;</code> | 执行 pon set egress rate <UINT:rate> |
| 37 | <code>pon get egress rate</code> | 执行 pon get egress rate |
| 38 | <code>pon set power_saving_tx_dis state ( enable &#124; disable )</code> | 执行 pon set power_saving_tx_dis state ( enable | disable ) |
| 39 | <code>pon dump power_saving_tx_dis</code> | 执行 pon dump power_saving_tx_dis |
| 40 | <code>pon set power_saving_tx_dis ( ahead &#124; behind ) &lt;UINT:cycle&gt;</code> | 执行 pon set power_saving_tx_dis ( ahead | behind ) <UINT:cycle> |
| 41 | <code>pon set synce state ( enable &#124; disable )</code> | 执行 pon set synce state ( enable | disable ) |
| 42 | <code>pon get synce state</code> | 执行 pon get synce state |
| 43 | <code>pon set egress ifg ( exclude &#124; include )</code> | 执行 pon set egress ifg ( exclude | include ) |
| 44 | <code>pon get egress ifg</code> | 执行 pon get egress ifg |
| 45 | <code>pon set schedule-id ifg ( exclude &#124; include )</code> | 执行 pon set schedule-id ifg ( exclude | include ) |
| 46 | <code>pon get schedule-id ifg</code> | 执行 pon get schedule-id ifg |
| 47 | <code>pon set agg_tcont_state id ( 0_3 &#124; 4_7 &#124; 8_11 &#124; 12_15 ) state ( enable &#124; disable )</code> | 执行 pon set agg_tcont_state id ( 0_3 | 4_7 | 8_11 | 12_15 ) state ( enable | disable ) |
| 48 | <code>pon get agg_tcont_state</code> | 执行 pon get agg_tcont_state |
| 49 | <code>pon get tx-disable state</code> | 执行 pon get tx-disable state |
| 50 | <code>pon set tx-disable state ( enable &#124; disable )</code> | 执行 pon set tx-disable state ( enable | disable ) |
| 51 | <code>pon get tx-power-disable state</code> | 执行 pon get tx-power-disable state |
| 52 | <code>pon set tx-power-disable state ( enable &#124; disable )</code> | 执行 pon set tx-power-disable state ( enable | disable ) |

## pbo（74 条）

PBO：PON 突发输出/光功率参数。属于 PON 域。

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>pbo init</code> | 初始化配置 |
| 2 | <code>pbo init gpon</code> | 初始化PON |
| 3 | <code>pbo init epon</code> | 初始化PON |
| 4 | <code>pbo init gpon us-page-size ( 128 &#124; 256 &#124; 512 ) ds-page-size ( 128 &#124; 256 &#124; 512 )</code> | 初始化PON |
| 5 | <code>pbo init epon us-page-size ( 128 &#124; 256 &#124; 512 ) ds-page-size ( 128 &#124; 256 &#124; 512 )</code> | 初始化PON |
| 6 | <code>pbo set stop-all threshold &lt;UINT:threshold&gt;</code> | 设置配置（threshold） |
| 7 | <code>pbo get stop-all threshold</code> | 查询配置 |
| 8 | <code>pbo set stop-all state ( enable &#124; disable )</code> | 设置配置（开关） |
| 9 | <code>pbo get stop-all state</code> | 查询配置 |
| 10 | <code>pbo set dsc-runout dram &lt;UINT:dram_th&gt; sram &lt;UINT:sram_th&gt;</code> | 设置配置（dram_th、sram_th） |
| 11 | <code>pbo set ( upstream &#124; downstream ) dsc-runout dram &lt;UINT:dram_th&gt; sram &lt;UINT:sram_th&gt;</code> | 设置配置（dram_th、sram_th） |
| 12 | <code>pbo get dsc-runout</code> | 查询配置 |
| 13 | <code>pbo set system flowctrl-threshold ( off &#124; on ) threshold &lt;UINT:threshold&gt;</code> | 设置流控（threshold） |
| 14 | <code>pbo get system flowctrl-threshold ( off &#124; on ) threshold</code> | 查询流控 |
| 15 | <code>pbo set sid &lt;UINT:sid&gt; flowctrl-threshold ( off &#124; on ) threshold &lt;UINT:threshold&gt;</code> | 设置流控（sid、threshold） |
| 16 | <code>pbo get sid &lt;UINT:sid&gt; flowctrl-threshold ( off &#124; on ) threshold</code> | 查询流控（sid） |
| 17 | <code>pbo set state ( enable &#124; disable )</code> | 设置配置（开关） |
| 18 | <code>pbo set ( upstream &#124; downstream ) state ( enable &#124; disable )</code> | 设置配置（开关） |
| 19 | <code>pbo get state</code> | 查询配置 |
| 20 | <code>pbo get status</code> | 查询配置 |
| 21 | <code>pbo get used-page</code> | 查询配置 |
| 22 | <code>pbo get flowcontrol current</code> | 查询配置 |
| 23 | <code>pbo get flowcontrol latch</code> | 查询配置 |
| 24 | <code>pbo clear used-page</code> | 清空配置 |
| 25 | <code>pbo clear ( upstream &#124; downstream ) used-page</code> | 清空配置 |
| 26 | <code>pbo clear flowcontrol latch</code> | 清空配置 |
| 27 | <code>pbo clear counter group ( &lt;MASK_LIST:group&gt; &#124; all )</code> | 清空配置（group） |
| 28 | <code>pbo clear ( upstream &#124; downstream ) counter group ( &lt;MASK_LIST:group&gt; &#124; all )</code> | 清空配置（group） |
| 29 | <code>pbo clear counter pbo</code> | 清空PBO |
| 30 | <code>pbo clear ( upstream &#124; downstream ) counter pbo</code> | 清空PBO |
| 31 | <code>pbo clear counter ponnic</code> | 清空PON |
| 32 | <code>pbo clear ( upstream &#124; downstream ) counter ponnic</code> | 清空PON |
| 33 | <code>pbo set ( upstream &#124; downstream ) counter group &lt;UINT:grp&gt; sid ( &lt;MASK_LIST:sid&gt; &#124; all )</code> | 设置配置（grp、sid） |
| 34 | <code>pbo get counter group &lt;UINT:grp&gt;</code> | 查询配置（grp） |
| 35 | <code>pbo dump counter pbo</code> | 导出PBO |
| 36 | <code>pbo dump counter ponnic</code> | 导出PON |
| 37 | <code>pbo dump counter group ( &lt;MASK_LIST:group&gt; &#124; all )</code> | 导出配置（group） |
| 38 | <code>pbo dump config memory</code> | 导出内存 |
| 39 | <code>pbo set downstream sid2q sid ( &lt;MASK_LIST:sid&gt; &#124; all ) queue ( normal0 &#124; normal1 &#124; high )</code> | 设置RMA（sid） |
| 40 | <code>pbo get downstream sid2q sid ( &lt;MASK_LIST:sid&gt; &#124; all )</code> | 查询配置（sid） |
| 41 | <code>pbo set downstream queue-scheduling ( round-robin &#124; strict-priority )</code> | 设置调度 |
| 42 | <code>pbo get downstream queue-scheduling</code> | 查询调度 |
| 43 | <code>pbo set downstream fc-ignore ( start &#124; stop ) threshold &lt;UINT:threshold&gt;</code> | 设置配置（threshold） |
| 44 | <code>pbo get downstream fc-ignore ( start &#124; stop ) threshold</code> | 查询配置 |
| 45 | <code>pbo reset ( upstream &#124; downstream ) pbo</code> | 重置PBO |
| 46 | <code>swpbo init</code> | 执行 swpbo init |
| 47 | <code>swpbo init page-size ( 128 &#124; 256 &#124; 512 &#124; 1024 ) page-count ( 512 &#124; 1024 &#124; 2048 &#124; 4096 )</code> | 执行 swpbo init page-size ( 128 | 256 | 512 | 1024 ) page-count ( 512 | 1024 | 2048 | 4096 ) |
| 48 | <code>swpbo get port &lt;PORT_LIST:ports&gt; state</code> | 执行 swpbo get port <PORT_LIST:ports> state |
| 49 | <code>swpbo set port &lt;PORT_LIST:ports&gt; state ( enable &#124; disable )</code> | 执行 swpbo set port <PORT_LIST:ports> state ( enable | disable ) |
| 50 | <code>swpbo get port &lt;PORT_LIST:ports&gt; auto-conf</code> | 执行 swpbo get port <PORT_LIST:ports> auto-conf |
| 51 | <code>swpbo set port &lt;PORT_LIST:ports&gt; auto-conf ( enable &#124; disable )</code> | 执行 swpbo set port <PORT_LIST:ports> auto-conf ( enable | disable ) |
| 52 | <code>swpbo set port &lt;PORT_LIST:ports&gt; dsc-runout sram &lt;UINT:sram_th&gt; dram &lt;UINT:dram_th&gt;</code> | 执行 swpbo set port <PORT_LIST:ports> dsc-runout sram <UINT:sram_th> dram <UINT:dram_th> |
| 53 | <code>swpbo get port &lt;PORT_LIST:ports&gt; dsc-runout</code> | 执行 swpbo get port <PORT_LIST:ports> dsc-runout |
| 54 | <code>swpbo set port &lt;PORT_LIST:ports&gt; threshold &lt;UINT:port_th&gt;</code> | 执行 swpbo set port <PORT_LIST:ports> threshold <UINT:port_th> |
| 55 | <code>swpbo get port &lt;PORT_LIST:ports&gt; threshold</code> | 执行 swpbo get port <PORT_LIST:ports> threshold |
| 56 | <code>swpbo get port &lt;PORT_LIST:ports&gt; used-page</code> | 执行 swpbo get port <PORT_LIST:ports> used-page |
| 57 | <code>swpbo clear port &lt;PORT_LIST:ports&gt; used-page</code> | 执行 swpbo clear port <PORT_LIST:ports> used-page |
| 58 | <code>swpbo set port &lt;PORT_LIST:ports&gt; queue ( &lt;MASK_LIST:qid&gt; &#124; all ) threshold &lt;UINT:queue_th&gt;</code> | 执行 swpbo set port <PORT_LIST:ports> queue ( <MASK_LIST:qid> | all ) threshold <UINT:queue_th> |
| 59 | <code>swpbo get port &lt;PORT_LIST:ports&gt; queue ( &lt;MASK_LIST:qid&gt; &#124; all ) threshold</code> | 执行 swpbo get port <PORT_LIST:ports> queue ( <MASK_LIST:qid> | all ) threshold |
| 60 | <code>swpbo get port &lt;PORT_LIST:ports&gt; queue ( &lt;MASK_LIST:qid&gt; &#124; all ) used-page</code> | 执行 swpbo get port <PORT_LIST:ports> queue ( <MASK_LIST:qid> | all ) used-page |
| 61 | <code>swpbo clear port &lt;PORT_LIST:ports&gt; queue ( &lt;MASK_LIST:qid&gt; &#124; all ) used-page</code> | 执行 swpbo clear port <PORT_LIST:ports> queue ( <MASK_LIST:qid> | all ) used-page |
| 62 | <code>swpbo set link-state ( link-down &#124; link-up )</code> | 执行 swpbo set link-state ( link-down | link-up ) |
| 63 | <code>swpbo get link-state</code> | 执行 swpbo get link-state |
| 64 | <code>swpbo get port &lt;PORT_LIST:ports&gt; dsc</code> | 执行 swpbo get port <PORT_LIST:ports> dsc |
| 65 | <code>swpbo clear port &lt;PORT_LIST:ports&gt; dsc</code> | 执行 swpbo clear port <PORT_LIST:ports> dsc |
| 66 | <code>swpbo set sram ( bist &#124; drf-bist )</code> | 执行 swpbo set sram ( bist | drf-bist ) |
| 67 | <code>swpbo dump counter ponnic</code> | 执行 swpbo dump counter ponnic |
| 68 | <code>swpbo clear counter group ( &lt;MASK_LIST:group&gt; &#124; all )</code> | 执行 swpbo clear counter group ( <MASK_LIST:group> | all ) |
| 69 | <code>swpbo set counter group &lt;UINT:grp&gt; qid ( &lt;MASK_LIST:qid&gt; &#124; all )</code> | 执行 swpbo set counter group <UINT:grp> qid ( <MASK_LIST:qid> | all ) |
| 70 | <code>swpbo get counter group &lt;UINT:grp&gt;</code> | 执行 swpbo get counter group <UINT:grp> |
| 71 | <code>swpbo dump counter group ( &lt;MASK_LIST:group&gt; &#124; all )</code> | 执行 swpbo dump counter group ( <MASK_LIST:group> | all ) |
| 72 | <code>swpbo dump counter swpbo</code> | 执行 swpbo dump counter swpbo |
| 73 | <code>swpbo clear counter swpbo</code> | 执行 swpbo clear counter swpbo |
| 74 | <code>swpbo dump config memory</code> | 执行 swpbo dump config memory |

## 9. 文件系统接口（fs 层）

diagshell 是"人用的入口"，内核还直接暴露了一层 `proc` 节点和一张字符设备。两者不是重复：`proc` 更适合脚本轮询/采集，`/dev/rtcore` 是 diagshell 自己的私有通道。

| 路径 | 类型 | 归属 | 能做什么 |
|---|---|---|---|
| `/dev/rtcore` | 字符设备，主设备号 200 | `sdk/system/linux/rtcore/rtcore_drv.c` | ioctl 通道，diagshell 的每条命令最终都从这里下发到 SDK |
| `/proc/eth_nic`、`/proc/eth_nic1`、`/proc/eth_nic2` | proc 目录（GMAC0/1/2） | `nicDriver/re8686_rtl9607c.c` | 每个 GMAC 的 NIC 统计、寄存器、调试项，具体文件名由 `rtk_ni_proc_table` 决定 |
| `/proc/igmp/dump/*` | proc 文件（只读） | `igmpHookModule/rtk_igmp_proc.c` | IGMP 组成员、设备配置的转储，首个文件是 `devConfig` |
| `/proc/igmp/ctrl/*` | proc 文件（可写） | 同上 | IGMP 行为控制 |
| `/proc/rg`、`/proc/rg2` | proc 目录 | `romeDriver/rtk_rg_*RomeDriver.c` | RG 转发引擎的 L3/NAT/PPPoE 表项与统计 |
| `/proc/phy_recovery/stop_recovery` | proc 文件 | `dal/rtl9607c/dal_rtl9607c_switch.c` | 写 1 停止 PHY 自动恢复流程，调试链路抖动时用 |
| `/proc/ca_rtk/*` | proc 目录 | `dal/ca8277b/dal_ca8277b_ca_rtk.c` | CA 系列芯片的调试/发包入口；RTL8198D 不用 CA 方案时不会出现 |

读的例子：

```sh
cat /proc/igmp/dump/devConfig        # IGMP 设备配置快照
cat /proc/eth_nic/statistics         # GMAC0 统计（文件名随表定义）
```

写之前先确认节点存在：

```sh
ls /proc/igmp/dump /proc/igmp/ctrl
ls /proc/eth_nic
```

`/proc/eth_nic*` 里每个文件的名字来自 `rtk_ni_proc_table[]`，不同 BSP 版本会增删，所以这里不逐条列文件名，**以实机 `ls` 结果为准**。

配置文件这一层还有 `scfg`：

| 路径 | 作用 |
|---|---|
| `/etc/scfg.txt` | 出厂默认交换机配置文本，启动时由 `create_scfg_txt.sh` 拷到 `/var/config/` |
| `/var/config/scfg.txt` | 运行态配置；`/var/config/scfg.lock` 存在时启动脚本不覆盖它 |
| `/var/config/serdes/` | SerDes 参数文本，同理有 `serdes.lock` |

改 `scfg.txt` 是"持久化"的正路；只敲 diagshell 命令属于"运行态调试"。两者不要混着排查问题，否则重启后现象会变。

## 10. 危险命令清单

这些命令会直接改硬件状态或清表，执行前先确认在维护窗口：

| 命令 | 后果 |
|---|---|
| `switch reset ( switch-core \| chip \| global )` | 复位交换核心/整芯片，所有端口断链 |
| `debug reboot soc` | 重启 SoC |
| `register set <addr> <val>` | 直接写交换核心寄存器，写错地址可能让芯片挂死 |
| `debug set memory / soc-memory <addr> <val>` | 直接写内存映射寄存器 |
| `l2-table del all` | 清空整张 L2 表，瞬间全表泛洪 |
| `l2-table clear l2-table` | 同上，语义更彻底 |
| `acl clear` / `classf clear` | 清空 ACL/分类器全部规则 |
| `mib reset counter global` | 清零所有统计，排障前先导出 |
| `switch set system-init ...` | 重放初始化配置，可能覆盖当前运行态 |
| `debug set register dump enable` | 打开寄存器读写日志，高频打印会拖慢系统 |

## 11. 和 RTL9617C 那套的区别

9617C 的私有能力挂在 `debugfs`（36 个节点，六段式：路径与权限、硬件表规模、子命令、键取值、示例、坑）。8198D 的 BSP 走的是另一条路：

| | RTL9617C（Taurus） | RTL8198D（BPI BSP） |
|---|---|---|
| 私有入口 | `debugfs` 文件，读写即命令 | `diagshell` 子命令，`/dev/rtcore` ioctl |
| 命令粒度 | 一个节点 + 若干子命令/键 | 38 个模块、2890 条命令 |
| 脚本友好度 | `echo > /sys/kernel/debug/...` | 需要驱动 diagshell 或直接 ioctl |
| 典型能力 | FE/TE/PON 的流表、镜像、QoS | 端口、L2、ACL、分类器、QoS、RG 全量 |

一句话：**9617C 是"文件即接口"，8198D BSP 是"shell 即接口"。** 不要把 9617C 的 `echo` 用法搬到 8198D，也不要把 diagshell 命令搬到 OpenWrt 官方固件。

## 12. 速查表

| 目的 | 命令 |
|---|---|
| 看所有端口状态 | `port get status port all` |
| 看单端口自协商能力 | `port get auto-nego port 1 ability` |
| 强制千兆全双工 | `port set mac-force port 1 ability 1000f flow-control enable` |
| 开关端口 | `port set port 1 state disable` |
| 读 PHY 寄存器 | `port get phy-reg port 1 page 0 register 0` |
| 读交换机 MAC | `switch get mac-address` |
| 改最大帧长 | `switch set max-pkt-len port all length 1536` |
| 查 L2 单播表项 | `l2-table get mac-ucast vid 100 mac-address 00:11:22:33:44:55` |
| 钉一条静态表项 | `l2-table add mac-ucast vid 100 mac-address 00:11:22:33:44:55 spn 2 static state enable` |
| 清空 L2 表 | `l2-table set flush mac-ucast` |
| 改老化时间 | `l2-table set aging-time 300` |
| 查未命中单播动作 | `l2-table get lookup-miss port 1 unicast action` |
| 建 VLAN | `vlan set vid 100 state enable` |
| 端口加入 VLAN | `vlan set member port 2 vid 100 state enable` |
| 加 ACL 规则 | `acl set rule dmac data 00:11:22:33:44:55 mask ff:ff:ff:ff:ff:00` |
| ACL 动作丢弃 | `acl set action drop` |
| 端口使能 ACL | `acl set port 1 state enable` |
| 查端口队列映射 | `qos get priority-to-queue port 1` |
| 队列改严格优先级 | `qos set scheduling algorithm port 1 queue-id 0 strict` |
| 入向限速 | `bandwidth set ingress port 1 rate 100000` |
| 端口镜像 | `mirror set state enable` |
| 看计数 | `mib dump counter port 1` |
| 清计数 | `mib reset counter port 1` |
| 读交换核心寄存器 | `register get 0x1000` |
| 看固件版本 | `debug get version` |
| 读 PHY（调试口） | `debug get phy 1 0` |
| 链路抖动时停 PHY 恢复 | `echo 1 > /proc/phy_recovery/stop_recovery` |

## 13. 已知边界

- 命令语义来自 `.cli` 定义与 `dal_rtl9607c_*` 实现，**没有在 BPI-RT2 实机上逐条回归**；参数范围（VID 上限、队列数、表项深度）随芯片型号与固件配置变化，以 `?`/`help` 回显与实测为准。
- PON 组（`epon`、`gpon`、`ponmac`、`pbo`）属于光接口域，本文只列命令，不展开时序与 OMCI。
- `rg` 模块的 554 条是 RG 引擎的表项读写，强依赖 `romeDriver` 版本；换 BSP 版本后命令名可能变化。
- 本文不覆盖 OpenWrt 上游 DSA 版的 `ip`/`bridge` 用法；那套见另一份 RTL960X DSA 说明。
