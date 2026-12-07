# RTL8198D-Control-Guide

**English** · [简体中文](README.zh-Hans.md) · [繁體中文](README.zh-Hant.md)

Switch control-plane guide for RTL8198D (RTL9607C core) on the **Realtek BSP shipped with BPI-RT2**. Commands are taken verbatim from `diag_rtk/config/*.cli`, listed in full, with examples and the path they take to hardware.

## Why this version

The same RTL8198D has two incompatible open stacks:

| | OpenWrt / ImmortalWrt upstream | BPI-RT2 BSP (this repo) |
|---|---|---|
| Switch node | `ethernet-switch@1b000000`, `realtek,rtl9607c-switch` | `switch@0`, `rtk,switch` |
| Driver | DSA (`drivers/net/dsa/rtl960x/`) | private driver + Realtek Switch SDK |
| Command | `ip`, `bridge`, `ethtool` | `/bin/diagshell` |
| Kernel channel | netlink / switchdev | `/dev/rtcore` (major 200) ioctl |

`swconfig`, `robocfg` and `bridge vlan` do nothing on a BSP image. The real entry point is `diagshell`, which has no public documentation. This guide lists all 38 modules and 2890 command lines.

## Control path

```
diagshell command
   → librtk.so / libut.so
      → /dev/rtcore ioctl (major 200)
         → sdk/src/dal/rtl9607c/dal_rtl9607c_*.c
            → switch-core registers
```

Board init: `drivers/soc/realtek/board_rtl8198d.c`. Platform DAL: `sdk/src/dal/rtl9607c/`.

## Size

| Item | Count |
|---|---|
| Modules | 38 |
| Command lines | 2890 |
| diagshell body | 3529 lines per language |
| fs body | 233 lines per language |
| FS nodes | `/dev/rtcore`, `/proc/eth_nic*`, `/proc/igmp/*`, `/proc/rg`, `/proc/phy_recovery` |

## Layout

```
README.md / README.zh-Hans.md / README.zh-Hant.md
docs/{en,zh-Hans,zh-Hant}/overview.md             control-plane overview
docs/{en,zh-Hans,zh-Hant}/diagshell-reference.md  shell command dictionary (38 modules, 2890 commands)
docs/{en,zh-Hans,zh-Hant}/fs-reference.md         /dev/rtcore and procfs, file by file
tools/gen_command_reference.py                    regenerates command tables from .cli
```

## Quick start

```sh
diagshell
port get status port all
port set mac-force port 1 ability 1000f flow-control enable
l2-table get mac-ucast vid 100 mac-address 00:11:22:33:44:55
l2-table set flush mac-ucast
qos get priority-to-queue port 1
register get 0x1000
exit
```

## Prerequisites

- Firmware built from the **BPI-RT2 BSP** (`make preconfig_BPI-RT2`), root access.
- `/dev/rtcore` present and the SDK service running (started at boot by `/etc/init.d/diagshell`).
- Official OpenWrt images have no `diagshell`; use the DSA tooling there.

## Scope

Covers port layer, L2 tables, VLAN/SVLAN, ACL/classifier, QoS/meter/bandwidth/flow-control, mirroring, STP, trunking, IGMP, 802.1X, security, counters, debug plane, registers, RG engine.

Excludes PON timing/OMCI, upstream DSA usage, and `scfg` business orchestration.

**Semantics come from static analysis, not a per-command regression on hardware; verify limits with `?` and on the device.**

## Sources

- `BPI-SINOVOIP/BPI-RT2` → `rtk_openwrt/target/linux/realtek_bb/files-5.10`
- `rtl86900/sdk/src/app/diag_rtk/config/*.cli`
- `rtl86900/sdk/src/dal/rtl9607c/*.c`
- `rtl86900/sdk/system/linux/rtcore/rtcore_drv.c`

---

## Donate

**English:** If you would like to donate to me:

**简体中文：** 如果你想捐赠支持我：

**繁體中文：** 如果你想捐贈支持我：

- USDT (BEP20): `0xf411865df639a6c39ba628856c4b193a3f7779a0`
- USDT (TRC20): `TCcHxQaE9As3a2nUBPYXXgue4HsPeHot8s`
- USDT (ERC20): `0xf411865df639a6c39ba628856c4b193a3f7779a0`
- HKD (FPS): Bank `930 EPAYLINKS TECHNOLOGY CO., LIMITED`; Account `ricklou2@outlook.com`
