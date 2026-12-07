# RTL8198D-Control-Guide

[English](README.md) · [简体中文](README.zh-Hans.md) · **繁體中文**

RTL8198D（RTL9607C 核）在 **BPI-RT2 的 Realtek BSP** 上的交換機控制面指南。命令取自 `diag_rtk/config/*.cli` 原始定義，逐條收錄，附示例與落地鏈路說明。

## 為什麼是這一版

同一顆 RTL8198D，開源世界有兩套互不相容的控制棧：

| | OpenWrt / ImmortalWrt 上游 | BPI-RT2 BSP（本倉庫） |
|---|---|---|
| 交換機節點 | `ethernet-switch@1b000000`，`realtek,rtl9607c-switch` | `switch@0`，`rtk,switch` |
| 驅動 | DSA（`drivers/net/dsa/rtl960x/`） | 私有驅動 + Realtek Switch SDK |
| 命令 | `ip`、`bridge`、`ethtool` | `/bin/diagshell` |
| 核心通道 | netlink / switchdev | `/dev/rtcore`（major 200）ioctl |

網上的 `swconfig`、`robocfg`、`bridge vlan` 教程在 BSP 韌體上都不生效；BSP 真正的入口是 `diagshell`，而它沒有任何公開文件。這份指南把那 38 個模組、2890 條命令逐條列出來。

## 控制鏈路

```
diagshell 命令
   → librtk.so / libut.so
      → /dev/rtcore ioctl（主裝置號 200）
         → sdk/src/dal/rtl9607c/dal_rtl9607c_*.c
            → 交換核心暫存器
```

板級初始化在 `drivers/soc/realtek/board_rtl8198d.c`，平臺 DAL 在 `sdk/src/dal/rtl9607c/`。

## 內容規模

| 項 | 數量 |
|---|---|
| 模組 | 38（`port`、`switch`、`vlan`、`svlan`、`l2`、`acl`、`classf`、`qos`、`flowctrl`、`debug`、`rg` 等） |
| 命令列 | 2890 |
| 命令參考正文 | 3604 行 / 語 |
| 檔案系統節點 | `/dev/rtcore`、`/proc/eth_nic*`、`/proc/igmp/*`、`/proc/rg`、`/proc/phy_recovery` |

## 目錄

```
README.md / README.zh-Hans.md / README.zh-Hant.md
docs/en/overview.md          docs/en/command-reference.md
docs/zh-Hans/overview.md     docs/zh-Hans/command-reference.md
docs/zh-Hant/overview.md     docs/zh-Hant/command-reference.md
tools/gen_command_reference.py   從 .cli 復現本文命令表的指令碼
```

## 快速上手

```sh
diagshell
port get status port all                                   # 埠全景
port set mac-force port 1 ability 1000f flow-control enable  # 強制千兆全雙工
l2-table get mac-ucast vid 100 mac-address 00:11:22:33:44:55 # 查 L2
l2-table set flush mac-ucast                               # 清動態表
qos get priority-to-queue port 1                           # 佇列對映
register get 0x1000                                        # 讀交換核心暫存器
exit
```

## 前置條件

- 韌體來自 **BPI-RT2 的 BSP 構建**（`make preconfig_BPI-RT2`），root 許可權。
- `/dev/rtcore` 存在且 SDK 服務已起（`/etc/init.d/diagshell` 開機拉起 `runsdk.sh`）。
- 在 OpenWrt 官方韌體上沒有 `diagshell`，本文命令全部無效——請換用 DSA 那套。

## 範圍

覆蓋：埠層、L2 表、VLAN/SVLAN、ACL/分類器、QoS/計量/頻寬/流控、映象、STP、聚合、IGMP、802.1X、安全、計數、除錯面、暫存器、RG 引擎。

不覆蓋：PON 時序與 OMCI（`epon`/`gpon`/`ponmac`/`pbo` 只列命令）、OpenWrt DSA 用法、上層 `scfg` 業務編排。

**命令語義來自原始碼靜態分析，未在實機逐條迴歸；引數上限以 `?` 回顯與實測為準。**

## 來源

- `BPI-SINOVOIP/BPI-RT2` → `rtk_openwrt/target/linux/realtek_bb/files-5.10`
- `rtl86900/sdk/src/app/diag_rtk/config/*.cli`（命令定義）
- `rtl86900/sdk/src/dal/rtl9607c/*.c`（實現）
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
