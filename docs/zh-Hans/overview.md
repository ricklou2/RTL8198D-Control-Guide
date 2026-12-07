# RTL8198D 控制面总览（BPI-RT2 BSP）

## 1. 这颗芯片上的"交换机"是什么

RTL8198D 是光猫/路由 SoC，交换功能在 RTL9607C 核里：一个 11 端口的交换核心（端口 0–4 挂内置 1G PHY，5–7 挂 HSGMII，8 保留，9/10 是 CPU 端口接 GMAC0/1），加上 L2 表、ACL、分类器、QoS/计量、流控、镜像、STP、聚合等模块。

在 BSP 里，它被抽象成一个 platform 设备：

```
switch@0 {
    compatible = "rtk,switch";
};
```

节点本身没有 `reg`，因为寄存器访问不经过 device tree 的资源映射，而是由 SDK 的 DAL 层按芯片型号直接算地址。这也是它和 OpenWrt 上游 DSA 版最根本的差别——后者把整个 16 MiB 寄存器块映射成 `syscon`，再由 DSA 驱动按端口操作。

## 2. 三条控制通路

| 通路 | 使用者 | 特点 |
|---|---|---|
| `diagshell` 交互命令 | 人、产测脚本 | 38 个模块、2890 条命令，覆盖最全 |
| `/dev/rtcore` ioctl | `librtk.so`、二次开发 | 主设备号 200，命令的最终落点 |
| `/proc` 节点 | 监控脚本 | `eth_nic*`、`igmp`、`rg`、`phy_recovery`，只读居多 |

三者不是并列关系：`diagshell` 的每条命令都经 `librtk.so` 走 `/dev/rtcore`，`proc` 是驱动另外挂出来的观测面。

## 3. 为什么 BSP 没有 debugfs

OpenWrt 上游的 `rtl960x` DSA 驱动里没有任何 `debugfs_create`/`proc_create`（全树 grep 命中 0），因为 DSA 模型要求能力通过标准接口暴露：端口状态走 `ethtool`，VLAN/FDB 走 `bridge`，镜像走 `tc`。

BSP 走的是相反路线：不做标准抽象，直接给一个私有 shell。好处是能力全（ACL 四表、分类器、RG 引擎都能碰），坏处是**没有任何脚本友好的稳定接口**，且命令语法随 SDK 版本漂移。

## 4. 能力对照

| 能力 | BSP（diagshell） | OpenWrt DSA |
|---|---|---|
| 端口速率/双工 | `port set mac-force` / `phy-force` | `ethtool -s` |
| VLAN | `vlan` / `svlan`（81 + 94 条） | `bridge vlan` |
| FDB | `l2-table add mac-ucast` | `bridge fdb` |
| ACL | `acl`（151 条，四表 + 动作） | 不支持 |
| 分类器 | `classf`（108 条） | 不支持 |
| QoS/计量 | `qos`/`meter`/`bandwidth` | `tc`（部分） |
| 镜像 | `mirror` | `tc mirred`（驱动未实现则无效） |
| 寄存器直读 | `register`/`debug` | 无 |
| PON | `epon`/`gpon`/`ponmac`/`pbo` | 由 `realtek` PON 驱动另管 |

结论：**BSP 的能力是 DSA 版的超集，但只对人开放，不对标准工具开放。**

## 5. 边界

- 命令语义来自 `.cli` 与 `dal_rtl9607c_*` 的静态分析，未在 BPI-RT2 实机逐条回归。
- 参数上限（VID 4095、队列数、表项深度）随芯片与固件配置变化。
- PON 域只列命令，不展开时序与 OMCI。
- 持久化依赖 `scfg`，`diagshell` 改动默认是运行态的。
