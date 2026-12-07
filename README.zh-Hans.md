# RTL8198D-Control-Guide

[English](README.md) · **简体中文** · [繁體中文](README.zh-Hant.md)

RTL8198D（RTL9607C 核）在 **BPI-RT2 的 Realtek BSP** 上的交换机控制面指南。命令取自 `diag_rtk/config/*.cli` 原始定义，逐条收录，附示例与落地链路说明。

## 为什么是这一版

同一颗 RTL8198D，开源世界有两套互不兼容的控制栈：

| | OpenWrt / ImmortalWrt 上游 | BPI-RT2 BSP（本仓库） |
|---|---|---|
| 交换机节点 | `ethernet-switch@1b000000`，`realtek,rtl9607c-switch` | `switch@0`，`rtk,switch` |
| 驱动 | DSA（`drivers/net/dsa/rtl960x/`） | 私有驱动 + Realtek Switch SDK |
| 命令 | `ip`、`bridge`、`ethtool` | `/bin/diagshell` |
| 内核通道 | netlink / switchdev | `/dev/rtcore`（major 200）ioctl |

网上的 `swconfig`、`robocfg`、`bridge vlan` 教程在 BSP 固件上都不生效；BSP 真正的入口是 `diagshell`，而它没有任何公开文档。这份指南把那 38 个模块、2890 条命令逐条列出来。

## 控制链路

```
diagshell 命令
   → librtk.so / libut.so
      → /dev/rtcore ioctl（主设备号 200）
         → sdk/src/dal/rtl9607c/dal_rtl9607c_*.c
            → 交换核心寄存器
```

板级初始化在 `drivers/soc/realtek/board_rtl8198d.c`，平台 DAL 在 `sdk/src/dal/rtl9607c/`。

## 内容规模

| 项 | 数量 |
|---|---|
| 模块 | 38（`port`、`switch`、`vlan`、`svlan`、`l2`、`acl`、`classf`、`qos`、`flowctrl`、`debug`、`rg` 等） |
| 命令行 | 2890 |
| shell 命令正文 | 3564 行 / 语 |
| fs 接口正文 | 245 行 / 语 |
| 文件系统节点 | `/dev/rtcore`、`/proc/eth_nic*`、`/proc/igmp/*`、`/proc/rg`、`/proc/phy_recovery` |

## 目录

```
README.md / README.zh-Hans.md / README.zh-Hant.md
docs/{en,zh-Hans,zh-Hant}/overview.md            控制面总览：三条通路、能力对照
docs/{en,zh-Hans,zh-Hant}/diagshell-reference.md shell 命令字典：38 模块、2890 条
docs/{en,zh-Hans,zh-Hant}/fs-reference.md        /dev/rtcore 与 procfs 逐文件详解
tools/gen_command_reference.py                   从 .cli 复现命令表
```

## 快速上手

```sh
diagshell
port get status port all                                   # 端口全景
port set mac-force port 1 ability 1000f flow-control enable  # 强制千兆全双工
l2-table get mac-ucast vid 100 mac-address 00:11:22:33:44:55 # 查 L2
l2-table set flush mac-ucast                               # 清动态表
qos get priority-to-queue port 1                           # 队列映射
register get 0x1000                                        # 读交换核心寄存器
exit
```

## 前置条件

- 固件来自 **BPI-RT2 的 BSP 构建**（`make preconfig_BPI-RT2`），root 权限。
- `/dev/rtcore` 存在且 SDK 服务已起（`/etc/init.d/diagshell` 开机拉起 `runsdk.sh`）。
- 在 OpenWrt 官方固件上没有 `diagshell`，本文命令全部无效——请换用 DSA 那套。

## 范围

覆盖：端口层、L2 表、VLAN/SVLAN、ACL/分类器、QoS/计量/带宽/流控、镜像、STP、聚合、IGMP、802.1X、安全、计数、调试面、寄存器、RG 引擎。

不覆盖：PON 时序与 OMCI（`epon`/`gpon`/`ponmac`/`pbo` 只列命令）、OpenWrt DSA 用法、上层 `scfg` 业务编排。

**命令语义来自源码静态分析，未在实机逐条回归；参数上限以 `?` 回显与实测为准。**

## 来源

- `BPI-SINOVOIP/BPI-RT2` → `rtk_openwrt/target/linux/realtek_bb/files-5.10`
- `rtl86900/sdk/src/app/diag_rtk/config/*.cli`（命令定义）
- `rtl86900/sdk/src/dal/rtl9607c/*.c`（实现）
- `rtl86900/sdk/system/linux/rtcore/rtcore_drv.c`（`/dev/rtcore`）

---

## Donate

**English:** If you would like to donate to me:

**简体中文：** 如果你想捐赠支持我：

**繁體中文：** 如果你想捐贈支持我：

- USDT (BEP20): `0xf411865df639a6c39ba628856c4b193a3f7779a0`
- USDT (TRC20): `TCcHxQaE9As3a2nUBPYXXgue4HsPeHot8s`
- USDT (ERC20): `0xf411865df639a6c39ba628856c4b193a3f7779a0`
- HKD (FPS): Bank `930 EPAYLINKS TECHNOLOGY CO., LIMITED`; Account `ricklou2@outlook.com`
