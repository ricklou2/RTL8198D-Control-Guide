# RTL8198D Command Reference (BPI-RT2 BSP / diagshell)

> A command dictionary for the switch control plane: 38 modules, 2890 command lines.
> The first half explains how these commands reach the hardware; the second half is a per-module lookup.

## 1. Which stack are you on?

RTL8198D has two incompatible open implementations:

| | OpenWrt / ImmortalWrt upstream | Realtek BSP in BPI-RT2 (this document) |
|---|---|---|
| Device tree | `ethernet-switch@1b000000`, `compatible = "realtek,rtl9607c-switch"` | `switch@0`, `compatible = "rtk,switch"` |
| Model | DSA (`drivers/net/dsa/rtl960x/`) | private platform driver + Realtek Switch SDK |
| Entry point | `ip`, `bridge`, `ethtool` | `/bin/diagshell` interactive shell |
| Kernel channel | netlink / switchdev | `/dev/rtcore` char device ioctl |
| Private debug nodes | none (`grep debugfs_create` = 0) | `/proc/rg`, `/proc/igmp`, `/proc/phy_recovery` |

`bridge vlan` or `swconfig` will not touch this switch on a BSP image, and `diagshell` does not exist on an official OpenWrt image. **Check the firmware first.**

## 2. What diagshell is

Realtek's runtime switch/PON debug tool, package version 4.1, described in its own Makefile as `Realtek switch/pon debug Tool` and `Switch/Pon runtime debug/configuration tool`.

Three parts:

1. **Command tree** — `sdk/src/app/diag_rtk/config/*.cli`, one file per module, compiled by `mk_parser.py` into `cparser_tree.c`. The `.cli` files are the single source of truth for spelling, optional arguments and enum values.
2. **User-space library** — `librtk.so` / `libut.so` in `/lib`, translating CLI arguments into SDK API calls.
3. **Kernel channel** — the `rtcore` char device, major **200**, name `rtcore`, whose `ioctl` pushes requests through DAL/HAL into switch-core registers.

```
diagshell command → librtk.so → /dev/rtcore ioctl → dal_rtl9607c_*.c → switch registers
```

Platform layer lives in `sdk/src/dal/rtl9607c/` (`dal_rtl9607c_switch.c`, `_l2.c`, `_acl.c`, `_classify.c`, `_qos.c`, `_flowctrl.c`, `_led.c`, `_intr.c`, `_i2c.c`, `_gpio.c`).

## 3. Enter and leave

`/etc/init.d/diagshell` prepares `scfg`, loads modules, runs `/etc/insdrv.sh`, then starts `/etc/runsdk.sh` with `nice -n -18`. The SDK service is started at boot; no manual insmod.

```sh
diagshell
```

Exit with `exit` — the only top-level command in `diag_shell.cli`. Enum values must match `.cli` exactly (`wfq`, not `WFQ`).

## 4. Syntax conventions

| Form | Meaning | Example |
|---|---|---|
| `{ ... }` | optional | `register get <addr> { <words> }` |
| `( a \| b \| c )` | exactly one | `state ( disable \| enable )` |
| `<UINT:name>` | placeholder, `name` is the parameter name | `<UINT:vid>` |
| bare word | literal, type as-is | `mac-ucast`, `spn` |

Repeated-looking lines in one module are different argument combinations of the same command; the parser picks the longest match.

## 5. Parameter types

| Type | Meaning |
|---|---|
| `UINT` | unsigned integer, decimal or `0x` hex; width depends on the field (VID 12 bits, port 4 bits, queue 3 bits) |
| `UINT64` | 64-bit unsigned, used by log module bitmasks |
| `HEX` | hex data, usually with `0x` |
| `MACADDR` | `00:11:22:33:44:55` |
| `IPV4ADDR` / `IPV6ADDR` | dotted quad / colon-separated |
| `PORT_LIST` | single port `1`; comma/hyphen lists; `all`; `none` |
| `MASK_LIST` | bitmask list to hit several queues/priorities/VIDs at once |
| `STRING` | file name, test group name |

Port-list separators depend on the cparser list parser and vary between versions. Verify with `port get status port all` and a single-port command before using multi-port expressions.

## 6. Port numbering on RTL8198D

`arch/mips/boot/dts/realtek/rtl8198d_soc.dtsi` only declares `switch@0` and `ethernet@0`; ports are assigned in the board dts (`vendor/Realtek_ap/conf2203/BPI-RT2/dts/rtl8198d_engboard.dts`). Typical RTL9607C layout:

| Port | Use |
|---|---|
| 0–4 | internal 1G PHY (RJ45, usually lan1–lan4) |
| 5 | HSGMII #1 |
| 6 | HSGMII #2 (shared with PCIe1) |
| 7 | HSGMII #3 (shared with PCIe1 or GMAC2) |
| 8 | reserved |
| 9 / 10 | CPU ports (GMAC0 / GMAC1) |

Always align command port numbers with the output of `port get status port all`.

## 7. A complete sequence

```sh
diagshell
port get status port 1                                        # current state
port set mac-force port 1 ability 1000f flow-control enable    # force 1G full duplex
port get mac-force port 1                                     # read back
```

L2 example:

```sh
l2-table add mac-ucast vid 100 mac-address 00:11:22:33:44:55 spn 2 static state enable
l2-table get mac-ucast vid 100 mac-address 00:11:22:33:44:55
```

Runtime changes are not automatically persisted; persistence depends on `scfg` (`/etc/scfg.txt`, `/var/config/scfg.txt`) and upper-layer scripts.

## 8. Module index

| 模块 | 命令数 | 用途 |
|---|---|---|
| `port` | 73 | Physical port layer: MAC/PHY abilities, autoneg, forced speed, SerDes, EEE, isolation and loopback. |
| `switch` | 47 | Switch-global knobs: MAC address, max frame length, IPG compensation, backpressure, global reset, system init. |
| `vlan` | 81 | VLAN table: create/delete VLANs, member ports, tagging mode. |
| `svlan` | 94 | SVLAN (outer VLAN) table and VLAN conversion rules for QinQ. |
| `l2` | 217 | L2 forwarding tables: unicast/multicast/IP-multicast entries, learning/aging, flooding and miss actions, hash debug. |
| `acl` | 151 | ACL: rule fields, actions (permit/drop/trap/mirror/redirect/meter), templates and range tables. |
| `classf` | 108 | Classifier: match VLAN/priority/ethertype/protocol bits and apply upstream/downstream actions. |
| `qos` | 49 | QoS: priority selectors, priority-to-queue mapping, scheduling (strict/wfq/wrr), weights, DSCP/802.1p remarking. |
| `meter` | 16 | Meters: token-bucket parameters (CIR/CBS/EBS) referenced by ACL/QoS. |
| `bandwidth` | 26 | Bandwidth: port/queue rate limiting, ingress flow control, IFG accounting, host bandwidth table. |
| `flowctrl` | 94 | Flow control: pause frames, watermarks, drop policy, congestion management. |
| `storm_control` | 11 | Storm control: rate limits and actions for broadcast/multicast/unknown unicast. |
| `mirror` | 5 | Port mirroring: copy ingress/egress traffic of ports to a monitor port. |
| `stp` | 3 | Spanning tree: per-port STP state (forwarding/blocking). |
| `trunk` | 15 | Trunking: member ports and load-balancing mode. |
| `igmp` | 18 | IGMP/MLD snooping: membership, fast leave, query parameters. |
| `dot1x` | 16 | 802.1X: port authentication state and guest VLAN. |
| `sec` | 13 | Security: MAC limits, port security, illegal frame handling. |
| `rldp` | 28 | RLDP: loop detection and per-port action. |
| `auto_fallback` | 19 | Auto fallback: downshift or reset a port when error counters exceed thresholds. |
| `counter` | 33 | MIB counters: per-port RMON/IF-MIB counters, reset and count mode. |
| `cpu` | 13 | CPU port: aware ports, CPU tag format, trap tagging. |
| `trap` | 19 | Traps to CPU: per-protocol trap enable and priority. |
| `led` | 20 | LED: per-port LED definition and blink mode. |
| `intr` | 12 | Interrupts: inspect and enable switch interrupt sources. |
| `i2c` | 24 | I2C: access external devices (EEPROM, optical module). |
| `time` | 27 | Time: chip clock and timestamp access. |
| `debug` | 275 | Debug plane: logs, direct register/memory/PHY access, HSB/HSD/FB headers, packet RX/TX, GPIO, Europa. |
| `reg` | 4 | Register access: read/write switch-core registers by address. |
| `rg` | 554 | RG engine: L3 routing, NAT, PPPoE and tunnel tables. |
| `rg_acl` | 208 | Router-engine ACL for L3 traffic filtering and policy. |
| `l34` | 215 | L3/L4 forwarding: 5-tuple flow table, routing actions, TTL/checksum. |
| `l34lite` | 44 | L3/L4 Lite: reduced flow-table mode. |
| `oam` | 12 | OAM: Ethernet OAM link monitoring and loopback. |
| `rma` | 5 | RMA: reserved MAC addresses exempt from aging/learning. |
| `iol` | 6 | IOL: internal loopback test. |
| `ppstod` | 17 | PPS-ToD: pulse-per-second and time-of-day frames. |
| `sdk` | 2 | SDK self-test: run built-in test groups/cases. |
| `diag_shell` | 1 | diagshell itself: exit. |
| `epon` | 99 | EPON MAC: registration, ranging, DBA, alarms (PON domain). |
| `gpon` | 90 | GPON MAC: ONU activation, PLOAM, alarms (PON domain). |
| `ponmac` | 52 | PON MAC common layer (PON domain). |
| `pbo` | 74 | PBO: burst output / optical power parameters (PON domain). |

## port（73 条）

Physical port layer: MAC/PHY abilities, autoneg, forced speed, SerDes, EEE, isolation and loopback.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>port init</code> | init configuration |
| 2 | <code>port dump isolation</code> | dump port isolation |
| 3 | <code>port get auto-nego port ( &lt;PORT_LIST:ports&gt; &#124; all ) ability</code> | query auto negotiation (ports) |
| 4 | <code>port get auto-nego port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query auto negotiation (ports) |
| 5 | <code>port get status port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 6 | <code>port get enhanced-fid port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query enhanced FID (ports) |
| 7 | <code>port set enhanced-fid port ( &lt;PORT_LIST:ports&gt; &#124; all ) enhanced-fid &lt;UINT:efid&gt;</code> | set enhanced FID (ports, efid) |
| 8 | <code>port get force-dmp port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query force DMP (ports) |
| 9 | <code>port get force-dmp</code> | query force DMP |
| 10 | <code>port set force-dmp port ( &lt;PORT_LIST:ports&gt; &#124; all ) port-mask ( &lt;PORT_LIST:port_mask&gt; &#124; all &#124; none )</code> | set force DMP (ports, port_mask) |
| 11 | <code>port set force-dmp port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set force DMP (ports) |
| 12 | <code>port set force-dmp state ( disable &#124; enable )</code> | set force DMP |
| 13 | <code>port get isolation ext &lt;PORT_LIST:ext&gt;</code> | query port isolation (ext) |
| 14 | <code>port get isolation ext-l34 &lt;PORT_LIST:ext&gt;</code> | query port isolation (ext) |
| 15 | <code>port get isolation port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port isolation (ports) |
| 16 | <code>port get isolation port-l34 ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port isolation (ports) |
| 17 | <code>port set isolation ext &lt;PORT_LIST:ext&gt; vlan-index &lt;UINT:vidx&gt;</code> | set port isolation (ext, vidx) |
| 18 | <code>port set isolation ext-l34 &lt;PORT_LIST:ext&gt; vlan-index &lt;UINT:vidx&gt;</code> | set port isolation (ext, vidx) |
| 19 | <code>port set isolation port ( &lt;PORT_LIST:ports&gt; &#124; all ) vlan-index &lt;UINT:vidx&gt;</code> | set port isolation (ports, vidx) |
| 20 | <code>port set isolation port-l34 ( &lt;PORT_LIST:ports&gt; &#124; all ) vlan-index &lt;UINT:vidx&gt;</code> | set port isolation (ports, vidx) |
| 21 | <code>port set isolation port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( mode0 &#124; mode1 ) egress-port ( &lt;PORT_LIST:egressports&gt; &#124; none )</code> | set port isolation (ports, egressports) |
| 22 | <code>port set isolation port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( mode0 &#124; mode1 ) egress-ext ( &lt;PORT_LIST:egress_ext&gt; &#124; none )</code> | set port isolation (ports, egress_ext) |
| 23 | <code>port get isolation port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( mode0 &#124; mode1 )</code> | query port isolation (ports) |
| 24 | <code>port set isolation ext &lt;PORT_LIST:ext&gt; ( mode0 &#124; mode1 ) egress-port ( &lt;PORT_LIST:egressports&gt; &#124; none )</code> | set port isolation (ext, egressports) |
| 25 | <code>port set isolation ext &lt;PORT_LIST:ext&gt; ( mode0 &#124; mode1 ) egress-ext ( &lt;PORT_LIST:egress_ext&gt; &#124; none )</code> | set port isolation (ext, egress_ext) |
| 26 | <code>port get isolation ext &lt;PORT_LIST:ext&gt; ( mode0 &#124; mode1 )</code> | query port isolation (ext) |
| 27 | <code>port set isolation ctag ( mode0 &#124; mode1 )</code> | set port isolation |
| 28 | <code>port get isolation ctag</code> | query port isolation |
| 29 | <code>port set isolation l34 ( mode0 &#124; mode1 )</code> | set port isolation |
| 30 | <code>port get isolation l34</code> | query port isolation |
| 31 | <code>port get master-slave port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query master/slave (ports) |
| 32 | <code>port set master-slave port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( auto &#124; master &#124; slave )</code> | set master/slave (ports) |
| 33 | <code>port get phy-reg port ( &lt;PORT_LIST:ports&gt; &#124; all ) page &lt;UINT:page&gt; register &lt;UINT:register&gt;</code> | query PHY register (ports, page, register) |
| 34 | <code>port set phy-reg port ( &lt;PORT_LIST:ports&gt; &#124; all ) page &lt;UINT:page&gt; register &lt;UINT:register&gt; data &lt;UINT:data&gt;</code> | set PHY register (ports, page, register) |
| 35 | <code>port set phy-reg port ( &lt;PORT_LIST:ports&gt; &#124; all ) page &lt;UINT:page&gt; register &lt;UINT:register&gt; bits &lt;UINT:msb&gt; &lt;UINT:lsb&gt; &lt;UINT:data&gt;</code> | set PHY register (ports, page, register) |
| 36 | <code>port set auto-nego port ( &lt;PORT_LIST:ports&gt; &#124; all ) ability { 10h } { 10f } { 100h } { 100f } { 1000f } { 2500f } { 10000f } { flow-control } { asy-flow-control }</code> | set flow control (ports) |
| 37 | <code>port set auto-nego port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set auto negotiation (ports) |
| 38 | <code>port get mac-force port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query MAC force mode (ports) |
| 39 | <code>port set mac-force port ( &lt;PORT_LIST:ports&gt; &#124; all ) ability ( 10h &#124; 10f &#124; 100h &#124; 100f &#124; 1000f &#124; 10000f &#124; &#124; 500f &#124; 2g5 &#124; 2g5l &#124; 5g &#124; 5gl &#124; 10g ) flow-control ( disable &#124; enable )</code> | set flow control (ports) |
| 40 | <code>port set mac-force port ( &lt;PORT_LIST:ports&gt; &#124; all ) ability ( speed &#124; duplex &#124; tx-pause &#124; rx-pause &#124; nway &#124; link-state &#124; lpi-100M &#124; lpi-giga ) state ( disable &#124; enable )</code> | set MAC force mode (ports) |
| 41 | <code>port get rtct ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 42 | <code>port set rtct ( &lt;PORT_LIST:ports&gt; &#124; all ) start</code> | set port (ports) |
| 43 | <code>port set mac-force port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( lpi-100M &#124; lpi-giga ) state ( disable &#124; enable )</code> | set MAC force mode (ports) |
| 44 | <code>port set mac-force port ( &lt;PORT_LIST:ports&gt; &#124; all ) link-state ( link-down &#124; link-up )</code> | set MAC force mode (ports) |
| 45 | <code>port set mac-force port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set MAC force mode (ports) |
| 46 | <code>port set isolation leaky ip-mcast port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | set IP multicast entry (on/off) (ports) |
| 47 | <code>port get isolation leaky ip-mcast port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query IP multicast entry (ports) |
| 48 | <code>port set isolation leaky rma &lt;UINT:rma_tail&gt; state ( enable &#124; disable )</code> | set port isolation (on/off) (rma_tail) |
| 49 | <code>port get isolation leaky rma &lt;UINT:rma_tail&gt; state</code> | query port isolation (rma_tail) |
| 50 | <code>port get isolation leaky ( igmp &#124; cdp &#124; csstp ) state</code> | query port isolation |
| 51 | <code>port set isolation leaky ( igmp &#124; cdp &#124; csstp ) state ( disable &#124; enable )</code> | set port isolation |
| 52 | <code>port get special-congest ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query special congestion (ports) |
| 53 | <code>port set special-congest ( &lt;PORT_LIST:ports&gt; &#124; all ) sustain-timer &lt;UINT:second&gt;</code> | set special congestion (ports, second) |
| 54 | <code>port get special-congest ( &lt;PORT_LIST:ports&gt; &#124; all ) indicator</code> | query special congestion (ports) |
| 55 | <code>port clear special-congest ( &lt;PORT_LIST:ports&gt; &#124; all ) indicator</code> | clear special congestion (ports) |
| 56 | <code>port set port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set port (ports) |
| 57 | <code>port get port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query port (ports) |
| 58 | <code>port set phy-testmode port ( &lt;PORT_LIST:ports&gt; &#124; all ) test-mode ( normal &#124; 1 &#124; 2 &#124; 3 &#124; 4 )</code> | set PHY test mode (ports) |
| 59 | <code>port get phy-testmode port ( &lt;PORT_LIST:ports&gt; &#124; all ) test-mode</code> | query PHY test mode (ports) |
| 60 | <code>port set giga-lite port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set Giga-Lite (ports) |
| 61 | <code>port get giga-lite port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query Giga-Lite (ports) |
| 62 | <code>port get phy-force port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query PHY force mode (ports) |
| 63 | <code>port set phy-force port ( &lt;PORT_LIST:ports&gt; &#124; all ) ability ( 10h &#124; 10f &#124; 100h &#124; 100f &#124; 1000f &#124; 10000f ) flow-control ( disable &#124; enable )</code> | set flow control (ports) |
| 64 | <code>port set mac-loopback port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set MAC loopback (ports) |
| 65 | <code>port get mac-loopback port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query MAC loopback (ports) |
| 66 | <code>port set phy-force-power-down port ( &lt;PORT_LIST:ports&gt; &#124; all ) state  ( disable &#124; enable )</code> | set PHY force mode (ports) |
| 67 | <code>port get phy-force-power-down port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query PHY force mode (ports) |
| 68 | <code>port set eee port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set port (ports) |
| 69 | <code>port get eee port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query port (ports) |
| 70 | <code>port set serdes port ( &lt;PORT_LIST:ports&gt; &#124; all )  ( fiber-1g &#124; sgmii-mac &#124; hsgmii-mac &#124; 2500basex &#124; xfi &#124; usxgmii &#124; rxaui &#124; qxgmii ) n-way ( force &#124; auto )</code> | set port (ports) |
| 71 | <code>port get serdes port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 72 | <code>port set green port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set port (ports) |
| 73 | <code>port get green port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query port (ports) |

示例：

```
port get status port all                 # 看所有端口链路/速率/双工
port set mac-force port 1 ability 1000f flow-control enable   # 强制千兆全双工+流控
port get phy-reg port 1 page 0 register 0  # 读 PHY 寄存器 0
```

## switch（47 条）

Switch-global knobs: MAC address, max frame length, IPG compensation, backpressure, global reset, system init.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>switch init</code> | init configuration |
| 2 | <code>switch get 48-pass-1 state</code> | query 48-pass-1 |
| 3 | <code>switch set 48-pass-1 state ( disable &#124; enable )</code> | set 48-pass-1 |
| 4 | <code>switch set ipg-compensation state ( disable &#124; enable )</code> | set IPG compensation |
| 5 | <code>switch set ipg-compensation ( 65ppm &#124; 90ppm )</code> | set IPG compensation |
| 6 | <code>switch get ipg-compensation state</code> | query IPG compensation |
| 7 | <code>switch get ipg-compensation</code> | query IPG compensation |
| 8 | <code>switch set bypass-tx-crc state ( disable &#124; enable )</code> | set bypass TX CRC |
| 9 | <code>switch get bypass-tx-crc state</code> | query bypass TX CRC |
| 10 | <code>switch set tx-crc ( pkt-changed &#124; disable &#124; always )</code> | set TX CRC |
| 11 | <code>switch get tx-crc</code> | query TX CRC |
| 12 | <code>switch set rx-check-crc port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set RX CRC check (ports) |
| 13 | <code>switch get rx-check-crc port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query RX CRC check (ports) |
| 14 | <code>switch set mac-address &lt;MACADDR:mac&gt;</code> | set MAC address (mac) |
| 15 | <code>switch get mac-address</code> | query MAC address |
| 16 | <code>switch set max-pkt-len ( fe &#124; ge ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( rx &#124; tx ) length &lt;UINT:len&gt;</code> | set max packet length (ports, len) |
| 17 | <code>switch set max-pkt-len port ( &lt;PORT_LIST:ports&gt; &#124; all ) length &lt;UINT:len&gt;</code> | set max packet length (ports, len) |
| 18 | <code>switch get max-pkt-len port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query max packet length (ports) |
| 19 | <code>switch set max-pkt-len rx-inc-tag port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | set max packet length (on/off) (ports) |
| 20 | <code>switch get max-pkt-len rx-inc-tag port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query max packet length (ports) |
| 21 | <code>switch set max-pkt-len ( fe &#124; ge ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) index &lt;UINT:index&gt;</code> | set max packet length (ports, index) |
| 22 | <code>switch get max-pkt-len ( fe &#124; ge ) port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query max packet length (ports) |
| 23 | <code>switch set max-pkt-len index &lt;UINT:index&gt; length &lt;UINT:len&gt;</code> | set max packet length (index, len) |
| 24 | <code>switch get max-pkt-len index &lt;UINT:index&gt;</code> | query max packet length (index) |
| 25 | <code>switch set limit-pause state ( disable &#124; enable )</code> | set configuration |
| 26 | <code>switch get limit-pause state</code> | query configuration |
| 27 | <code>switch set small-ipg-tag port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | set small IPG tag (on/off) (ports) |
| 28 | <code>switch get small-ipg-tag port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query small IPG tag (ports) |
| 29 | <code>switch get back-pressure</code> | query back pressure |
| 30 | <code>switch set back-pressure ( jam &#124; defer )</code> | set back pressure |
| 31 | <code>switch set small-pkt port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | set small packet (on/off) (ports) |
| 32 | <code>switch get small-pkt port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query small packet (ports) |
| 33 | <code>switch reset ( global &#124; chip &#124; config &#124; queue &#124; pon-mac &#124; serdes &#124; switch-core &#124; gphy )</code> | reset switch global |
| 34 | <code>switch set output-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set output drop (ports) |
| 35 | <code>switch get output-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query output drop (ports) |
| 36 | <code>switch set output-drop ( broadcast &#124; unknown-unicast &#124; multicast ) state ( disable &#124; enable )</code> | set output drop |
| 37 | <code>switch get output-drop ( broadcast &#124; unknown-unicast &#124; multicast ) state</code> | query output drop |
| 38 | <code>switch set change-duplex state ( disable &#124; enable )</code> | set duplex change |
| 39 | <code>switch get change-duplex state</code> | query duplex change |
| 40 | <code>switch set change-duplex threshold &lt;UINT:threshold&gt;</code> | set duplex change (threshold) |
| 41 | <code>switch get change-duplex threshold</code> | query duplex change |
| 42 | <code>switch set change-duplex frccol ( include &#124; exclude )</code> | set duplex change |
| 43 | <code>switch get change-duplex frccol</code> | query duplex change |
| 44 | <code>switch set system-init ( default &#124; igmp &#124; storm &#124; 8696 )</code> | set storm |
| 45 | <code>switch set system-init ( lan &#124; wan ) mac &lt;MACADDR:mac&gt; ip &lt;IPV4ADDR:ip&gt;</code> | set system init (mac, ip) |
| 46 | <code>switch set system-init rldp mac &lt;MACADDR:mac&gt;</code> | set system init (mac) |
| 47 | <code>switch get thermal</code> | query thermal |

示例：

```
switch get mac-address                    # 读交换机 MAC
switch set max-pkt-len port all length 1536  # 全局最大帧长
switch reset switch-core                 # 复位交换核心（会断网）
```

## vlan（81 条）

VLAN table: create/delete VLANs, member ports, tagging mode.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>vlan init</code> | init configuration |
| 2 | <code>vlan create vlan-table vid &lt;UINT:vid&gt;</code> | 执行 vlan create vlan-table vid <UINT:vid> |
| 3 | <code>vlan destroy vlan-table all { restore-default-vlan }</code> | 执行 vlan destroy vlan-table all { restore-default-vlan } |
| 4 | <code>vlan destroy vlan-table vid &lt;UINT:vid&gt;</code> | 执行 vlan destroy vlan-table vid <UINT:vid> |
| 5 | <code>vlan destroy vlan-table all untag</code> | 执行 vlan destroy vlan-table all untag |
| 6 | <code>vlan destroy entry all</code> | 执行 vlan destroy entry all |
| 7 | <code>vlan destroy entry &lt;UINT:index&gt;</code> | 执行 vlan destroy entry <UINT:index> |
| 8 | <code>vlan get state</code> | query configuration |
| 9 | <code>vlan set state ( enable &#124; disable )</code> | set configuration (on/off) |
| 10 | <code>vlan get vlan-treat vid ( 0 &#124; 4095 ) type</code> | query VLAN |
| 11 | <code>vlan set vlan-treat vid ( 0 &#124; 4095 ) type ( tagging &#124; un-tagging )</code> | set VLAN |
| 12 | <code>vlan get accept-frame-type port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 13 | <code>vlan set accept-frame-type port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( all &#124; tag-only &#124; untag-only &#124; priority-tag-and-tag )</code> | set port (ports) |
| 14 | <code>vlan get ingress-filter port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query ingress (ports) |
| 15 | <code>vlan set ingress-filter port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | set ingress (on/off) (ports) |
| 16 | <code>vlan get egress port ( &lt;PORT_LIST:egr_ports&gt; &#124; all ) keep-tag ingress-port ( &lt;PORT_LIST:igr_ports&gt; &#124; all ) state</code> | query ingress (egr_ports, igr_ports) |
| 17 | <code>vlan set egress port ( &lt;PORT_LIST:egr_ports&gt; &#124; all ) keep-tag ingress-port ( &lt;PORT_LIST:igr_ports&gt; &#124; all ) state ( enable &#124; disable )</code> | set ingress (on/off) (egr_ports, igr_ports) |
| 18 | <code>vlan get transparent state</code> | query configuration |
| 19 | <code>vlan set transparent state ( enable &#124; disable )</code> | set configuration (on/off) |
| 20 | <code>vlan get entry &lt;UINT:index&gt;</code> | query entry (index) |
| 21 | <code>vlan get entry all</code> | query entry |
| 22 | <code>vlan set entry &lt;UINT:index&gt; enhanced-vid &lt;UINT:evid&gt;</code> | set entry (index, evid) |
| 23 | <code>vlan set entry &lt;UINT:index&gt; fid-msti &lt;UINT:fid_msti&gt;</code> | set entry (index, fid_msti) |
| 24 | <code>vlan set entry &lt;UINT:index&gt; member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set entry (index, ports) |
| 25 | <code>vlan set entry &lt;UINT:index&gt; ext-member ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | set entry (index, ext) |
| 26 | <code>vlan set entry &lt;UINT:index&gt; vlan-based-policing state ( disable &#124; enable )</code> | set entry (index) |
| 27 | <code>vlan set entry &lt;UINT:index&gt; meter &lt;UINT:meter&gt;</code> | set entry (index, meter) |
| 28 | <code>vlan set entry &lt;UINT:index&gt; vlan-based-priority state ( disable &#124; enable )</code> | set entry (index) |
| 29 | <code>vlan set entry &lt;UINT:index&gt; vlan-based-priority priority &lt;UINT:priority&gt;</code> | set entry (index, priority) |
| 30 | <code>vlan get protocol-vlan group &lt;UINT:index&gt;</code> | query VLAN (index) |
| 31 | <code>vlan set protocol-vlan group &lt;UINT:index&gt; frame-type ( ethernet &#124; snap &#124; llc-other ) &lt;UINT:frame_type&gt;</code> | set VLAN (index, frame_type) |
| 32 | <code>vlan get protocol-vlan port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 33 | <code>vlan set protocol-vlan port ( &lt;PORT_LIST:ports&gt; &#124; all ) group &lt;UINT:index&gt; state ( enable &#124; disable )</code> | set port (on/off) (ports, index) |
| 34 | <code>vlan set protocol-vlan port ( &lt;PORT_LIST:ports&gt; &#124; all ) group &lt;UINT:index&gt; vid &lt;UINT:vid&gt; priority &lt;UINT:priority&gt;</code> | set port (ports, index, vid) |
| 35 | <code>vlan set protocol-vlan ext &lt;PORT_LIST:ext&gt; group &lt;UINT:index&gt; vid &lt;UINT:vid&gt;</code> | set VLAN (ext, index, vid) |
| 36 | <code>vlan set protocol-vlan ext &lt;PORT_LIST:ext&gt; group &lt;UINT:index&gt; state ( enable &#124; disable )</code> | set VLAN (on/off) (ext, index) |
| 37 | <code>vlan get protocol-vlan ext ( &lt;PORT_LIST:ext&gt; &#124; all )</code> | query VLAN (ext) |
| 38 | <code>vlan get pvid port ( &lt;PORT_LIST:ports&gt; &#124; all ) vlan-index</code> | query port (ports) |
| 39 | <code>vlan set pvid port ( &lt;PORT_LIST:ports&gt; &#124; all ) vlan-index &lt;UINT:index&gt;</code> | set port (ports, index) |
| 40 | <code>vlan get ext-pvid port &lt;PORT_LIST:ports&gt; vlan-index</code> | query port (ports) |
| 41 | <code>vlan set ext-pvid port &lt;PORT_LIST:ports&gt; vlan-index &lt;UINT:index&gt;</code> | set port (ports, index) |
| 42 | <code>vlan get ext-pvid port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 43 | <code>vlan set ext-pvid port ( &lt;PORT_LIST:ports&gt; &#124; all ) &lt;UINT:vid&gt;</code> | set port (ports, vid) |
| 44 | <code>vlan get pvid port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 45 | <code>vlan set pvid port ( &lt;PORT_LIST:ports&gt; &#124; all ) &lt;UINT:vid&gt;</code> | set port (ports, vid) |
| 46 | <code>vlan get tag-mode port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query mode (ports) |
| 47 | <code>vlan set tag-mode port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( original &#124; keep-format &#124; priority-tag )</code> | set format (ports) |
| 48 | <code>vlan get vlan-table vid &lt;UINT:vid&gt;</code> | query table (vid) |
| 49 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; hash-mode ( ivl &#124; svl )</code> | set table (vid) |
| 50 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set table (vid, ports) |
| 51 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; tag-member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set table (vid, ports) |
| 52 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; untag-member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set table (vid, ports) |
| 53 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; svlan-hash  state ( disable &#124; enable )</code> | set table (vid) |
| 54 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; fid-msti &lt;UINT:fid_msti&gt;</code> | set table (vid, fid_msti) |
| 55 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; ext-member ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | set table (vid, ext) |
| 56 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; vlan-based-policing state ( disable &#124; enable )</code> | set table (vid) |
| 57 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; meter &lt;UINT:meter&gt;</code> | set table (vid, meter) |
| 58 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; vlan-based-priority state ( disable &#124; enable )</code> | set table (vid) |
| 59 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; vlan-based-priority priority &lt;UINT:priority&gt;</code> | set table (vid, priority) |
| 60 | <code>vlan set vlan-table vid &lt;UINT:vid&gt; ext-member-index &lt;UINT:index&gt;</code> | set table (vid, index) |
| 61 | <code>vlan set ext-member entry &lt;UINT:index&gt; member ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | set entry (index, ext) |
| 62 | <code>vlan get ext-member entry &lt;UINT:index&gt;</code> | query entry (index) |
| 63 | <code>vlan get cfi-keep</code> | query configuration |
| 64 | <code>vlan set cfi-keep ( cfi-to-0 &#124; keep-cfi )</code> | set configuration |
| 65 | <code>vlan set keep-format ( cdp &#124; csstp ) state ( enable &#124; disable )</code> | set format (on/off) |
| 66 | <code>vlan get keep-format ( cdp &#124; csstp ) state</code> | query format |
| 67 | <code>vlan set keep-format rma &lt;UINT:rma_tail&gt; state ( disable &#124; enable )</code> | set format (rma_tail) |
| 68 | <code>vlan get keep-format rma &lt;UINT:rma_tail&gt; state</code> | query format (rma_tail) |
| 69 | <code>vlan set port-based-fid port ( &lt;PORT_LIST:ports&gt; &#124; all ) filter-id &lt;UINT:fid&gt;</code> | set port (ports, fid) |
| 70 | <code>vlan set port-based-fid port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set port (ports) |
| 71 | <code>vlan get port-based-fid port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 72 | <code>vlan get port-based-pri port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 73 | <code>vlan set port-based-pri port ( &lt;PORT_LIST:ports&gt; &#124; all ) priority &lt;UINT:priority&gt;</code> | set port (ports, priority) |
| 74 | <code>vlan set leaky ip-mcast port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | set IP multicast entry (on/off) (ports) |
| 75 | <code>vlan get leaky ip-mcast port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query IP multicast entry (ports) |
| 76 | <code>vlan set leaky ( cdp &#124; csstp &#124; igmp-mld ) state ( enable &#124; disable )</code> | set isolation leaky (on/off) |
| 77 | <code>vlan get leaky ( cdp &#124; csstp &#124; igmp-mld ) state</code> | query isolation leaky |
| 78 | <code>vlan set leaky rma &lt;UINT:rma_tail&gt; state ( disable &#124; enable )</code> | set isolation leaky (rma_tail) |
| 79 | <code>vlan get leaky rma &lt;UINT:rma_tail&gt; state</code> | query isolation leaky (rma_tail) |
| 80 | <code>vlan get tag-mode ( ip4mc &#124; ip6mc ) port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query mode (ports) |
| 81 | <code>vlan set tag-mode ( ip4mc &#124; ip6mc ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( original &#124; keep-format &#124; priority-tag &#124; default )</code> | set format (ports) |

示例：

```
vlan set vid 100 state enable             # 建 VLAN 100
vlan set member port 2 vid 100 state enable  # 端口 2 加入
```

## svlan（94 条）

SVLAN (outer VLAN) table and VLAN conversion rules for QinQ.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>svlan init</code> | init configuration |
| 2 | <code>svlan create svlan-table svid &lt;UINT:svid&gt;</code> | 执行 svlan create svlan-table svid <UINT:svid> |
| 3 | <code>svlan destroy svlan-table all</code> | 执行 svlan destroy svlan-table all |
| 4 | <code>svlan destroy svlan-table svid &lt;UINT:svid&gt;</code> | 执行 svlan destroy svlan-table svid <UINT:svid> |
| 5 | <code>svlan get priority-source</code> | query configuration |
| 6 | <code>svlan set priority-source ( internal-priority &#124; dot1q-priority &#124; svlan-member-config &#124; port-based-priority &#124; outer-tag-priority )</code> | set port |
| 7 | <code>svlan get service-port</code> | query port |
| 8 | <code>svlan set service-port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set port (ports) |
| 9 | <code>svlan get port ( &lt;PORT_LIST:ports&gt; &#124; all ) svid</code> | query port (ports) |
| 10 | <code>svlan set port ( &lt;PORT_LIST:ports&gt; &#124; all ) svid &lt;UINT:svid&gt;</code> | set port (ports, svid) |
| 11 | <code>svlan set port ( &lt;PORT_LIST:ports&gt; &#124; all ) svlan-index &lt;UINT:svidx&gt;</code> | set port (ports, svidx) |
| 12 | <code>svlan get port ( &lt;PORT_LIST:ports&gt; &#124; all ) svlan-index</code> | query port (ports) |
| 13 | <code>svlan set entry &lt;UINT:index&gt; svid &lt;UINT:svid&gt;</code> | set entry (index, svid) |
| 14 | <code>svlan set entry &lt;UINT:index&gt; member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set entry (index, ports) |
| 15 | <code>svlan set entry &lt;UINT:index&gt; ( tag-member &#124; untag-member ) ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set entry (index, ports) |
| 16 | <code>svlan set entry &lt;UINT:index&gt; priority &lt;UINT:priority&gt;</code> | set entry (index, priority) |
| 17 | <code>svlan set entry &lt;UINT:index&gt; fid-msti state ( disable &#124; enable )</code> | set entry (index) |
| 18 | <code>svlan set entry &lt;UINT:index&gt; fid-msti &lt;UINT:fid_msti&gt;</code> | set entry (index, fid_msti) |
| 19 | <code>svlan set entry &lt;UINT:index&gt; enhanced-fid state ( disable &#124; enable )</code> | set enhanced FID (index) |
| 20 | <code>svlan set entry &lt;UINT:index&gt; enhanced-fid &lt;UINT:efid&gt;</code> | set enhanced FID (index, efid) |
| 21 | <code>svlan get entry &lt;UINT:index&gt;</code> | query entry (index) |
| 22 | <code>svlan get entry all</code> | query entry |
| 23 | <code>svlan get vlan-conversion c2s entry &lt;UINT:index&gt;</code> | query entry (index) |
| 24 | <code>svlan get vlan-conversion c2s entry all</code> | query entry |
| 25 | <code>svlan set vlan-conversion c2s entry &lt;UINT:index&gt; enhanced-vid &lt;UINT:evid&gt;</code> | set entry (index, evid) |
| 26 | <code>svlan set vlan-conversion c2s entry &lt;UINT:index&gt; member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set entry (index, ports) |
| 27 | <code>svlan set vlan-conversion c2s entry &lt;UINT:index&gt; svlan-index &lt;UINT:svidx&gt;</code> | set entry (index, svidx) |
| 28 | <code>svlan del vlan-conversion c2s vid &lt;UINT:vid&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all ) svid &lt;UINT:svid&gt;</code> | delete version (vid, ports, svid) |
| 29 | <code>svlan add vlan-conversion c2s vid &lt;UINT:vid&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all ) svid &lt;UINT:svid&gt;</code> | add version (vid, ports, svid) |
| 30 | <code>svlan get vlan-conversion c2s vid &lt;UINT:vid&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query version (vid, ports) |
| 31 | <code>svlan get vlan-conversion mc2s entry &lt;UINT:index&gt;</code> | query entry (index) |
| 32 | <code>svlan get vlan-conversion mc2s entry all</code> | query entry |
| 33 | <code>svlan set vlan-conversion mc2s entry &lt;UINT:index&gt; state ( invalid &#124; valid )</code> | set entry (index) |
| 34 | <code>svlan set vlan-conversion mc2s entry &lt;UINT:index&gt; format ( dip &#124; dmac )</code> | set entry (index) |
| 35 | <code>svlan set vlan-conversion mc2s entry &lt;UINT:index&gt; ip &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:ip_mask&gt;</code> | set entry (index, ip, ip_mask) |
| 36 | <code>svlan set vlan-conversion mc2s entry &lt;UINT:index&gt; mac-address &lt;MACADDR:mac&gt; mac-mask &lt;MACADDR:mac_mask&gt;</code> | set MAC address (index, mac, mac_mask) |
| 37 | <code>svlan set vlan-conversion mc2s entry &lt;UINT:index&gt; svlan-index &lt;UINT:svidx&gt;</code> | set entry (index, svidx) |
| 38 | <code>svlan add vlan-conversion mc2s ip &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:ip_mask&gt; svid &lt;UINT:svid&gt;</code> | add version (ip, ip_mask, svid) |
| 39 | <code>svlan del vlan-conversion mc2s ip &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:ip_mask&gt;</code> | delete version (ip, ip_mask) |
| 40 | <code>svlan get vlan-conversion mc2s ip &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:ip_mask&gt;</code> | query version (ip, ip_mask) |
| 41 | <code>svlan add vlan-conversion mc2s mac-address &lt;MACADDR:mac&gt; mac-mask &lt;MACADDR:mac_mask&gt; svid &lt;UINT:svid&gt;</code> | add MAC address (mac, mac_mask, svid) |
| 42 | <code>svlan del vlan-conversion mc2s mac-address &lt;MACADDR:mac&gt; mac-mask &lt;MACADDR:mac_mask&gt;</code> | delete MAC address (mac, mac_mask) |
| 43 | <code>svlan get vlan-conversion mc2s mac-address &lt;MACADDR:mac&gt; mac-mask &lt;MACADDR:mac_mask&gt;</code> | query MAC address (mac, mac_mask) |
| 44 | <code>svlan get vlan-conversion sp2c entry &lt;UINT:index&gt;</code> | query entry (index) |
| 45 | <code>svlan get vlan-conversion sp2c entry all</code> | query entry |
| 46 | <code>svlan set vlan-conversion sp2c entry &lt;UINT:index&gt; state ( invalid &#124; valid )</code> | set entry (index) |
| 47 | <code>svlan set vlan-conversion sp2c entry &lt;UINT:index&gt; svlan-index &lt;UINT:svidx&gt;</code> | set entry (index, svidx) |
| 48 | <code>svlan set vlan-conversion sp2c entry &lt;UINT:index&gt; port &lt;UINT:port&gt;</code> | set entry (index, port) |
| 49 | <code>svlan set vlan-conversion sp2c entry &lt;UINT:index&gt; vid &lt;UINT:vid&gt;</code> | set entry (index, vid) |
| 50 | <code>svlan add vlan-conversion sp2c svid &lt;UINT:svid&gt; port &lt;UINT:port&gt; vid &lt;UINT:vid&gt;</code> | add version (svid, port, vid) |
| 51 | <code>svlan del vlan-conversion sp2c svid &lt;UINT:svid&gt; port &lt;UINT:port&gt;</code> | delete version (svid, port) |
| 52 | <code>svlan get vlan-conversion sp2c svid &lt;UINT:svid&gt; port &lt;UINT:port&gt;</code> | query version (svid, port) |
| 53 | <code>svlan add vlan-conversion sp2c svid &lt;UINT:svid&gt; port &lt;UINT:port&gt; priority &lt;UINT:priority&gt;</code> | add version (svid, port, priority) |
| 54 | <code>svlan get svlan-table svid &lt;UINT:svid&gt;</code> | query table (svid) |
| 55 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set table (svid, ports) |
| 56 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; tag-member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set table (svid, ports) |
| 57 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; untag-member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set table (svid, ports) |
| 58 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; priority &lt;UINT:priority&gt;</code> | set table (svid, priority) |
| 59 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; fid-msti state ( disable &#124; enable )</code> | set table (svid) |
| 60 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; fid-msti &lt;UINT:fid_msti&gt;</code> | set table (svid, fid_msti) |
| 61 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; enhanced-fid state ( disable &#124; enable )</code> | set enhanced FID (svid) |
| 62 | <code>svlan set svlan-table svid &lt;UINT:svid&gt; enhanced-fid &lt;UINT:efid&gt;</code> | set enhanced FID (svid, efid) |
| 63 | <code>svlan get tpid</code> | query configuration |
| 64 | <code>svlan get tpid entry &lt;UINT:index&gt; tpid</code> | query entry (index) |
| 65 | <code>svlan get tpid entry &lt;UINT:index&gt; state</code> | query entry (index) |
| 66 | <code>svlan set tpid &lt;UINT:tpid&gt;</code> | set configuration (tpid) |
| 67 | <code>svlan set tpid entry &lt;UINT:index&gt; tpid &lt;UINT:tpid&gt;</code> | set entry (index, tpid) |
| 68 | <code>svlan set tpid entry &lt;UINT:index&gt; state ( disable &#124; enable )</code> | set entry (index) |
| 69 | <code>svlan get trap-priority</code> | query trap priority |
| 70 | <code>svlan set trap-priority &lt;UINT:priority&gt;</code> | set trap priority (priority) |
| 71 | <code>svlan get state</code> | query configuration |
| 72 | <code>svlan set state ( enable &#124; disable )</code> | set configuration (on/off) |
| 73 | <code>svlan set dei-keep state ( disable &#124; enable )</code> | set configuration |
| 74 | <code>svlan get dei-keep state</code> | query configuration |
| 75 | <code>svlan get untag</code> | query configuration |
| 76 | <code>svlan set untag ( drop &#124; trap-to-cpu &#124; port-based-svid )</code> | set port |
| 77 | <code>svlan set untag assign-svlan svid &lt;UINT:svid&gt;</code> | set SVLAN (svid) |
| 78 | <code>svlan get unmatch</code> | query configuration |
| 79 | <code>svlan set unmatch ( drop &#124; trap-to-cpu )</code> | set trap |
| 80 | <code>svlan set unmatch assign-svlan svid &lt;UINT:svid&gt;</code> | set SVLAN (svid) |
| 81 | <code>svlan get vlan-aggregation port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query port (ports) |
| 82 | <code>svlan set vlan-aggregation port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set port (ports) |
| 83 | <code>svlan set lookup-type ( svlan-table &#124; vlan-4k-table )</code> | set table |
| 84 | <code>svlan get lookup-type</code> | query configuration |
| 85 | <code>svlan get vlan-conversion sp2c unmatch-action</code> | query action |
| 86 | <code>svlan set vlan-conversion sp2c unmatch-action ( untag &#124; ctag )</code> | set action |
| 87 | <code>svlan get vlan-aggregation forced-state</code> | query VLAN |
| 88 | <code>svlan set vlan-aggregation forced-state ( disable &#124; enable )</code> | set VLAN |
| 89 | <code>svlan get vlan-aggregation vlan-type</code> | query VLAN |
| 90 | <code>svlan set vlan-aggregation vlan-type ( svl-only &#124; ivl-and-svl )</code> | set VLAN |
| 91 | <code>svlan get ds-unctag-cvid</code> | query configuration |
| 92 | <code>svlan set ds-unctag-cvid ( no-cvlan &#124; ingress-cvid )</code> | set ingress |
| 93 | <code>svlan get ext-pvid port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 94 | <code>svlan set ext-pvid port ( &lt;PORT_LIST:ports&gt; &#124; all ) svid &lt;UINT:svid&gt;</code> | set port (ports, svid) |

示例：

```
svlan set vid 200 state enable
svlan get vid 200
```

## l2（217 条）

L2 forwarding tables: unicast/multicast/IP-multicast entries, learning/aging, flooding and miss actions, hash debug.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>l2-table init</code> | init configuration |
| 2 | <code>l2-table del all { include-static }</code> | delete configuration |
| 3 | <code>l2-table del ip-mcast dip &lt;IPV4ADDR:dip&gt;</code> | delete IP multicast entry (dip) |
| 4 | <code>l2-table get ip-mcast dip &lt;IPV4ADDR:dip&gt;</code> | query IP multicast entry (dip) |
| 5 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | add IP multicast entry (dip, ports) |
| 6 | <code>l2-table del mac-mcast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt;</code> | delete multicast MAC entry (fid, mac) |
| 7 | <code>l2-table add mac-mcast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | add multicast MAC entry (fid, mac, ports) |
| 8 | <code>l2-table get mac-mcast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt;</code> | query multicast MAC entry (fid, mac) |
| 9 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none ) l3-interface &lt;UINT:index&gt;</code> | add IP multicast entry (dip, ports, index) |
| 10 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; priority &lt;UINT:priority&gt;</code> | add IP multicast entry (dip, priority) |
| 11 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; priority state ( disable &#124; enable )</code> | add IP multicast entry (dip) |
| 12 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | add IP multicast entry (dip, ext) |
| 13 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; l3routing state ( disable &#124; enable )</code> | add IP multicast entry (dip) |
| 14 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; forcedl3routing state ( disable &#124; enable )</code> | add IP multicast entry (dip) |
| 15 | <code>l2-table add ip-mcast dip &lt;IPV4ADDR:dip&gt; ext-port-idx &lt;UINT:index&gt;</code> | add IP multicast entry (dip, index) |
| 16 | <code>l2-table del ip-mcast sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt;</code> | delete IP multicast entry (sip, dip) |
| 17 | <code>l2-table add ip-mcast sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | add IP multicast entry (sip, dip, ports) |
| 18 | <code>l2-table add ip-mcast sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt; priority &lt;UINT:priority&gt;</code> | add IP multicast entry (sip, dip, priority) |
| 19 | <code>l2-table add ip-mcast sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt; priority state ( disable &#124; enable )</code> | add IP multicast entry (sip, dip) |
| 20 | <code>l2-table add ip-mcast sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | add IP multicast entry (sip, dip, ext) |
| 21 | <code>l2-table add ip-mcast sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt; ext-port-idx &lt;UINT:index&gt;</code> | add IP multicast entry (sip, dip, index) |
| 22 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | add IP multicast entry (fid, dip, index) |
| 23 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | add IP multicast entry (fid, dip, index) |
| 24 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; l3routing state ( disable &#124; enable )</code> | add IP multicast entry (fid, dip, index) |
| 25 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none ) l3-interface &lt;UINT:l3index&gt;</code> | add IP multicast entry (fid, dip, index) |
| 26 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | add IP multicast entry (fid, dip, ports) |
| 27 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | add IP multicast entry (fid, dip, ext) |
| 28 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; ext-port-idx &lt;UINT:index&gt;</code> | add IP multicast entry (fid, dip, index) |
| 29 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; l3routing state ( disable &#124; enable )</code> | add IP multicast entry (fid, dip) |
| 30 | <code>l2-table add ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none ) l3-interface &lt;UINT:l3index&gt;</code> | add IP multicast entry (fid, dip, ports) |
| 31 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | add IP multicast entry (vid, dip, index) |
| 32 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | add IP multicast entry (vid, dip, index) |
| 33 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; l3routing state ( disable &#124; enable )</code> | add IP multicast entry (vid, dip, index) |
| 34 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none ) l3-interface &lt;UINT:l3index&gt;</code> | add IP multicast entry (vid, dip, index) |
| 35 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; l3routing state ( disable &#124; enable )</code> | add IP multicast entry (vid, dip) |
| 36 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none ) l3-interface &lt;UINT:l3index&gt;</code> | add IP multicast entry (vid, dip, ports) |
| 37 | <code>l2-table get ip-mcast sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt;</code> | query IP multicast entry (sip, dip) |
| 38 | <code>l2-table get ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt;</code> | query IP multicast entry (fid, dip, index) |
| 39 | <code>l2-table get ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt;</code> | query IP multicast entry (fid, dip) |
| 40 | <code>l2-table get ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt;</code> | query IP multicast entry (vid, dip, index) |
| 41 | <code>l2-table del ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt;</code> | delete IP multicast entry (fid, dip, index) |
| 42 | <code>l2-table del ip-mcast filter-id &lt;UINT:fid&gt; dip &lt;IPV4ADDR:dip&gt;</code> | delete IP multicast entry (fid, dip) |
| 43 | <code>l2-table del ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; sip-filter sip-index &lt;UINT:index&gt;</code> | delete IP multicast entry (vid, dip, index) |
| 44 | <code>l2-table add ip-mcast dip6 &lt;IPV6ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | add IP multicast entry (dip, ports) |
| 45 | <code>l2-table add ip-mcast dip6 &lt;IPV6ADDR:dip&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | add IP multicast entry (dip, ext) |
| 46 | <code>l2-table add ip-mcast dip6 &lt;IPV6ADDR:dip&gt; l3routing state ( disable &#124; enable )</code> | add IP multicast entry (dip) |
| 47 | <code>l2-table add ip-mcast dip6 &lt;IPV6ADDR:dip&gt; l3table &lt;UINT:index&gt;</code> | add IP multicast entry (dip, index) |
| 48 | <code>l2-table get ip-mcast dip6 &lt;IPV6ADDR:dip&gt;</code> | query IP multicast entry (dip) |
| 49 | <code>l2-table del ip-mcast dip6 &lt;IPV6ADDR:dip&gt;</code> | delete IP multicast entry (dip) |
| 50 | <code>l2-table del ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt;</code> | delete IP multicast entry (vid, dip) |
| 51 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | add IP multicast entry (vid, dip, ports) |
| 52 | <code>l2-table get ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt;</code> | query IP multicast entry (vid, dip) |
| 53 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; priority &lt;UINT:priority&gt;</code> | add IP multicast entry (vid, dip, priority) |
| 54 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; priority state ( disable &#124; enable )</code> | add IP multicast entry (vid, dip) |
| 55 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | add IP multicast entry (vid, dip, ext) |
| 56 | <code>l2-table add ip-mcast vid &lt;UINT:vid&gt; dip &lt;IPV4ADDR:dip&gt; ext-port-idx &lt;UINT:index&gt;</code> | add IP multicast entry (vid, dip, index) |
| 57 | <code>l2-table add mac-mcast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; priority state ( disable &#124; enable )</code> | add multicast MAC entry (fid, mac) |
| 58 | <code>l2-table add mac-mcast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; priority &lt;UINT:priority&gt;</code> | add multicast MAC entry (fid, mac, priority) |
| 59 | <code>l2-table add mac-mcast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | add multicast MAC entry (fid, mac, ext) |
| 60 | <code>l2-table add mac-mcast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; ext-port-idx &lt;UINT:index&gt;</code> | add multicast MAC entry (fid, mac, index) |
| 61 | <code>l2-table del mac-mcast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt;</code> | delete multicast MAC entry (vid, mac) |
| 62 | <code>l2-table add mac-mcast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | add multicast MAC entry (vid, mac, ports) |
| 63 | <code>l2-table add mac-mcast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; priority state ( disable &#124; enable )</code> | add multicast MAC entry (vid, mac) |
| 64 | <code>l2-table add mac-mcast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; priority &lt;UINT:priority&gt;</code> | add multicast MAC entry (vid, mac, priority) |
| 65 | <code>l2-table add mac-mcast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; ext ( &lt;PORT_LIST:ext&gt; &#124; all &#124; none )</code> | add multicast MAC entry (vid, mac, ext) |
| 66 | <code>l2-table add mac-mcast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; ext-port-idx &lt;UINT:index&gt;</code> | add multicast MAC entry (vid, mac, index) |
| 67 | <code>l2-table add mac-mcast mac-address &lt;MACADDR:mac&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | add multicast MAC entry (mac, ports) |
| 68 | <code>l2-table add mac-mcast mac-address &lt;MACADDR:mac&gt; ext-port-idx &lt;UINT:index&gt;</code> | add multicast MAC entry (mac, index) |
| 69 | <code>l2-table get mac-mcast mac-address &lt;MACADDR:mac&gt;</code> | query multicast MAC entry (mac) |
| 70 | <code>l2-table del mac-mcast mac-address &lt;MACADDR:mac&gt;</code> | delete multicast MAC entry (mac) |
| 71 | <code>l2-table get mac-mcast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt;</code> | query multicast MAC entry (vid, mac) |
| 72 | <code>l2-table del mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt;</code> | delete unicast MAC entry (vid, mac) |
| 73 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; spn &lt;UINT:port&gt;</code> | add unicast MAC entry (vid, mac, port) |
| 74 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; age &lt;UINT:age&gt;</code> | add unicast MAC entry (vid, mac, age) |
| 75 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; static state ( disable &#124; enable )</code> | add unicast MAC entry (vid, mac) |
| 76 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; filter-id &lt;UINT:fid&gt;</code> | add unicast MAC entry (vid, mac, fid) |
| 77 | <code>l2-table set mac-ucast enhanced-filter-id &lt;UINT:efid&gt;</code> | set unicast MAC entry (efid) |
| 78 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; priority state ( disable &#124; enable )</code> | add unicast MAC entry (vid, mac) |
| 79 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; sa-priority state ( disable &#124; enable )</code> | add unicast MAC entry (vid, mac) |
| 80 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; priority &lt;UINT:priority&gt;</code> | add unicast MAC entry (vid, mac, priority) |
| 81 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; arp-usage state ( disable &#124; enable )</code> | add unicast MAC entry (vid, mac) |
| 82 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; auth state ( disable &#124; enable )</code> | add unicast MAC entry (vid, mac) |
| 83 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; da-block state ( disable &#124; enable )</code> | add unicast MAC entry (vid, mac) |
| 84 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; sa-block state ( disable &#124; enable )</code> | add unicast MAC entry (vid, mac) |
| 85 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; ext-spn &lt;UINT:port&gt;</code> | add unicast MAC entry (vid, mac, port) |
| 86 | <code>l2-table del mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt;</code> | delete unicast MAC entry (fid, mac) |
| 87 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; spn &lt;UINT:port&gt;</code> | add unicast MAC entry (fid, mac, port) |
| 88 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; vid &lt;UINT:vid&gt;</code> | add unicast MAC entry (fid, mac, vid) |
| 89 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; age &lt;UINT:age&gt;</code> | add unicast MAC entry (fid, mac, age) |
| 90 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; static state ( disable &#124; enable )</code> | add unicast MAC entry (fid, mac) |
| 91 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; priority state ( disable &#124; enable )</code> | add unicast MAC entry (fid, mac) |
| 92 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; sa-priority state ( disable &#124; enable )</code> | add unicast MAC entry (fid, mac) |
| 93 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; priority &lt;UINT:priority&gt;</code> | add unicast MAC entry (fid, mac, priority) |
| 94 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; arp-usage state ( disable &#124; enable )</code> | add unicast MAC entry (fid, mac) |
| 95 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; auth state ( disable &#124; enable )</code> | add unicast MAC entry (fid, mac) |
| 96 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; da-block state ( disable &#124; enable )</code> | add unicast MAC entry (fid, mac) |
| 97 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; sa-block state ( disable &#124; enable )</code> | add unicast MAC entry (fid, mac) |
| 98 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; ext-spn &lt;UINT:port&gt;</code> | add unicast MAC entry (fid, mac, port) |
| 99 | <code>l2-table get mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; enhanced-filter-id &lt;UINT:efid&gt;</code> | query unicast MAC entry (fid, mac, efid) |
| 100 | <code>l2-table get mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; enhanced-filter-id &lt;UINT:efid&gt;</code> | query unicast MAC entry (vid, mac, efid) |
| 101 | <code>l2-table get mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt;</code> | query unicast MAC entry (fid, mac) |
| 102 | <code>l2-table get mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt;</code> | query unicast MAC entry (vid, mac) |
| 103 | <code>l2-table get aging-out port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query aging (ports) |
| 104 | <code>l2-table set aging-out port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set aging (ports) |
| 105 | <code>l2-table get aging-time</code> | query aging time |
| 106 | <code>l2-table set aging-time &lt;UINT:time&gt;</code> | set aging time (time) |
| 107 | <code>l2-table get cam state</code> | query configuration |
| 108 | <code>l2-table set cam state ( disable &#124; enable )</code> | set configuration |
| 109 | <code>l2-table get cam full-act</code> | query configuration |
| 110 | <code>l2-table set cam full-act ( forward &#124; trap-to-cpu )</code> | set trap |
| 111 | <code>l2-table get limit-learning action</code> | query learning limit |
| 112 | <code>l2-table set limit-learning action ( copy-to-cpu &#124; drop &#124; forward &#124; trap-to-cpu )</code> | set learning limit |
| 113 | <code>l2-table get limit-learning count</code> | query learning limit |
| 114 | <code>l2-table set limit-learning count &lt;UINT:count&gt;</code> | set learning limit (count) |
| 115 | <code>l2-table set limit-learning count unlimited</code> | set learning limit |
| 116 | <code>l2-table get limit-learning entry action</code> | query learning limit |
| 117 | <code>l2-table set limit-learning entry action ( forward &#124; trap-to-cpu )</code> | set learning limit |
| 118 | <code>l2-table get limit-learning include</code> | query learning limit |
| 119 | <code>l2-table set limit-learning include ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set learning limit (ports) |
| 120 | <code>l2-table get limit-learning port ( &lt;PORT_LIST:ports&gt; &#124; all ) action</code> | query learning limit (ports) |
| 121 | <code>l2-table get learning-count</code> | query configuration |
| 122 | <code>l2-table get learning-count port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 123 | <code>l2-table set limit-learning port ( &lt;PORT_LIST:ports&gt; &#124; all ) action ( copy-to-cpu &#124; drop &#124; forward &#124; trap-to-cpu )</code> | set learning limit (ports) |
| 124 | <code>l2-table get limit-learning port ( &lt;PORT_LIST:ports&gt; &#124; all ) count</code> | query learning limit (ports) |
| 125 | <code>l2-table set limit-learning port ( &lt;PORT_LIST:ports&gt; &#124; all ) count &lt;UINT:count&gt;</code> | set learning limit (ports, count) |
| 126 | <code>l2-table set limit-learning port ( &lt;PORT_LIST:ports&gt; &#124; all ) count unlimited</code> | set learning limit (ports) |
| 127 | <code>l2-table get link-down-flush state</code> | query link-down flush |
| 128 | <code>l2-table set link-down-flush state ( disable &#124; enable )</code> | set link-down flush |
| 129 | <code>l2-table get lookup-miss multicast trap-priority</code> | query lookup miss |
| 130 | <code>l2-table set lookup-miss multicast trap-priority &lt;UINT:priority&gt;</code> | set lookup miss (priority) |
| 131 | <code>l2-table get lookup-miss multicast reserved-flooding</code> | query lookup miss |
| 132 | <code>l2-table set lookup-miss multicast reserved-flooding ( disable &#124; enable )</code> | set lookup miss |
| 133 | <code>l2-table get lookup-miss multicast reserved-action ( ipv4 &#124; ipv6 ) action</code> | query lookup miss |
| 134 | <code>l2-table set lookup-miss multicast reserved-action ( ipv4 &#124; ipv6 ) action ( normal-uknown-mc &#124; flood-in-vlan &#124; trap-to-cpu )</code> | set lookup miss |
| 135 | <code>l2-table get lookup-miss multicast reserved-addr ipv6</code> | query lookup miss |
| 136 | <code>l2-table set lookup-miss multicast reserved-addr ipv6 ( 1 &#124; 2 &#124; 5 &#124; 8 &#124; e &#124; solicited-node ) state ( enable &#124; disable )</code> | set lookup miss (on/off) |
| 137 | <code>l2-table get lookup-miss multicast trap ( icmpv6 &#124; dhcpv6 ) state</code> | query lookup miss |
| 138 | <code>l2-table set lookup-miss multicast trap ( icmpv6 &#124; dhcpv6 ) state ( enable &#124; disable )</code> | set lookup miss (on/off) |
| 139 | <code>l2-table get lookup-miss ( broadcast &#124; unicast &#124; multicast ) flood-ports</code> | query lookup miss |
| 140 | <code>l2-table set lookup-miss ( broadcast &#124; unicast &#124; multicast ) flood-ports ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set lookup miss (ports) |
| 141 | <code>l2-table get lookup-miss port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( multicast &#124; ip-mcast &#124; ip6-mcast &#124; unicast &#124; broadcast ) action</code> | query IP multicast entry (ports) |
| 142 | <code>l2-table set lookup-miss port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( ip-mcast &#124; ip6-mcast ) action ( drop &#124; flood-in-vlan &#124; trap-to-cpu )</code> | set IP multicast entry (ports) |
| 143 | <code>l2-table set lookup-miss port ( &lt;PORT_LIST:ports&gt; &#124; all ) multicast action ( drop &#124; drop-exclude-rma &#124; flood-in-vlan &#124; trap-to-cpu )</code> | set lookup miss (ports) |
| 144 | <code>l2-table set lookup-miss port ( &lt;PORT_LIST:ports&gt; &#124; all ) unicast action ( drop &#124; flood-in-vlan &#124; trap-to-cpu )</code> | set lookup miss (ports) |
| 145 | <code>l2-table set lookup-miss port ( &lt;PORT_LIST:ports&gt; &#124; all ) broadcast action ( flood-in-vlan &#124; trap-to-cpu &#124; follow-fb )</code> | set lookup miss (ports) |
| 146 | <code>l2-table get lookup-hit unicast forwarding</code> | query lookup hit |
| 147 | <code>l2-table set lookup-hit unicast forwarding ( lut &#124; fb &#124; fb-lut )</code> | set lookup hit |
| 148 | <code>l2-table get lookup-hit wan-ports</code> | query lookup hit |
| 149 | <code>l2-table set lookup-hit wan-port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set lookup hit (ports) |
| 150 | <code>l2-table set ip-mcast-mode ( dip &#124; dip-and-sip &#124; dip-and-vid &#124; vid-and-mac &#124; dip-and-cvid &#124; dip-and-fid-vid )</code> | set IP multicast entry |
| 151 | <code>l2-table get ip-mcast-mode</code> | query IP multicast entry |
| 152 | <code>l2-table set ip-mcast-vlan-mode ( ivl-svl &#124; no-vlan &#124; always-vlan )</code> | set IP multicast entry |
| 153 | <code>l2-table get ip-mcast-vlan-mode</code> | query IP multicast entry |
| 154 | <code>l2-table set ipv6-mcast-mode ( mac-and-fid-vid &#124; dip )</code> | set IPv6 multicast entry |
| 155 | <code>l2-table get ipv6-mcast-mode</code> | query IPv6 multicast entry |
| 156 | <code>l2-table set ext-mbr-cfg ext-port-idx &lt;UINT:index&gt; ext ( &lt;PORT_LIST:exts&gt; &#124; all &#124; none )</code> | set extension member config (index, exts) |
| 157 | <code>l2-table get ext-mbr-cfg ext-port-idx &lt;UINT:index&gt;</code> | query extension member config (index) |
| 158 | <code>l2-table get vid-unmatch port ( &lt;PORT_LIST:ports&gt; &#124; all ) action</code> | query VID unmatch (ports) |
| 159 | <code>l2-table set vid-unmatch port ( &lt;PORT_LIST:ports&gt; &#124; all ) action ( forward &#124; trap-to-cpu )</code> | set VID unmatch (ports) |
| 160 | <code>l2-table get ( port-move &#124; unknown-sa ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) action</code> | query unknown SA (ports) |
| 161 | <code>l2-table set port-move port ( &lt;PORT_LIST:ports&gt; &#124; all ) action forward-disable-learn</code> | set port move (ports) |
| 162 | <code>l2-table set ( port-move &#124; unknown-sa ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) action ( copy-to-cpu &#124; drop &#124; forward &#124; trap-to-cpu )</code> | set unknown SA (ports) |
| 163 | <code>l2-table set flush mac-ucast</code> | set unicast MAC entry |
| 164 | <code>l2-table set flush mac-ucast include-static</code> | set unicast MAC entry |
| 165 | <code>l2-table set flush mac-ucast static-only</code> | set unicast MAC entry |
| 166 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) filter-id &lt;UINT:fid&gt;</code> | set unicast MAC entry (ports, fid) |
| 167 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) filter-id &lt;UINT:fid&gt; include-static</code> | set unicast MAC entry (ports, fid) |
| 168 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) filter-id &lt;UINT:fid&gt; static-only</code> | set unicast MAC entry (ports, fid) |
| 169 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) vid &lt;UINT:vid&gt;</code> | set unicast MAC entry (ports, vid) |
| 170 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) vid &lt;UINT:vid&gt; include-static</code> | set unicast MAC entry (ports, vid) |
| 171 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) vid &lt;UINT:vid&gt; static-only</code> | set unicast MAC entry (ports, vid) |
| 172 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | set unicast MAC entry (ports) |
| 173 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) include-static</code> | set unicast MAC entry (ports) |
| 174 | <code>l2-table set flush mac-ucast port ( &lt;PORT_LIST:ports&gt; &#124; all ) static-only</code> | set unicast MAC entry (ports) |
| 175 | <code>l2-table set ip-mcast-data port ( &lt;PORT_LIST:ports&gt; &#124; all ) action ( forward &#124; drop )</code> | set IP multicast entry (ports) |
| 176 | <code>l2-table get ip-mcast-data port ( &lt;PORT_LIST:ports&gt; &#124; all ) action</code> | query IP multicast entry (ports) |
| 177 | <code>l2-table get entry address &lt;UINT:address&gt;</code> | query entry (address) |
| 178 | <code>l2-table get next-entry address &lt;UINT:address&gt;</code> | query entry (address) |
| 179 | <code>l2-table get next-entry mac-ucast address &lt;UINT:address&gt;</code> | query unicast MAC entry (address) |
| 180 | <code>l2-table get next-entry mac-ucast address &lt;UINT:address&gt; spn &lt;UINT:port&gt;</code> | query unicast MAC entry (address, port) |
| 181 | <code>l2-table get next-entry l2-mcast address &lt;UINT:address&gt;</code> | query entry (address) |
| 182 | <code>l2-table get next-entry ip-mcast address &lt;UINT:address&gt;</code> | query IP multicast entry (address) |
| 183 | <code>l2-table get next-entry l2-ip-mcast address &lt;UINT:address&gt;</code> | query IP multicast entry (address) |
| 184 | <code>l2-table get src-port-egress-filter port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query source port egress filter (ports) |
| 185 | <code>l2-table set src-port-egress-filter port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set source port egress filter (ports) |
| 186 | <code>l2-table get src-port-egress-filter ext &lt;PORT_LIST:exts&gt; state</code> | query source port egress filter (exts) |
| 187 | <code>l2-table set src-port-egress-filter ext &lt;PORT_LIST:exts&gt; state ( disable &#124; enable )</code> | set source port egress filter (exts) |
| 188 | <code>l2-table get learning-exceed</code> | query configuration |
| 189 | <code>l2-table get learning-exceed port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 190 | <code>l2-table clear learning-exceed</code> | clear configuration |
| 191 | <code>l2-table clear l2-table</code> | clear table |
| 192 | <code>l2-table clear learning-exceed port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | clear port (ports) |
| 193 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; ctag-if state ( disable &#124; enable )</code> | add unicast MAC entry (vid, mac) |
| 194 | <code>l2-table add mac-ucast vid &lt;UINT:vid&gt; mac-address &lt;MACADDR:mac&gt; ctag-if vid &lt;UINT:cvid&gt;</code> | add unicast MAC entry (vid, mac, cvid) |
| 195 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; ctag-if state ( disable &#124; enable )</code> | add unicast MAC entry (fid, mac) |
| 196 | <code>l2-table add mac-ucast filter-id &lt;UINT:fid&gt; mac-address &lt;MACADDR:mac&gt; ctag-if vid &lt;UINT:cvid&gt;</code> | add unicast MAC entry (fid, mac, cvid) |
| 197 | <code>l2-table get nolearn-aging state</code> | query no-learn aging |
| 198 | <code>l2-table set nolearn-aging state ( disable &#124; enable )</code> | set no-learn aging |
| 199 | <code>l2-table get svl-untag-vid-learn</code> | query SVL untag VID learning |
| 200 | <code>l2-table set svl-untag-vid-learn ( ingress-vid &#124; vid0 )</code> | set SVL untag VID learning |
| 201 | <code>l2-table get entry address valid</code> | query entry |
| 202 | <code>l2-table set arp-usage-as-known ( follow-age &#124; always-known )</code> | set ARP usage |
| 203 | <code>l2-table get arp-usage-as-known</code> | query ARP usage |
| 204 | <code>l2-table set trap-priority &lt;UINT:priority&gt;</code> | set trap priority (priority) |
| 205 | <code>l2-table get trap-priority</code> | query trap priority |
| 206 | <code>l2-table clear hash</code> | clear configuration |
| 207 | <code>l2-table set hash dmac-address &lt;MACADDR:dmac&gt;</code> | set MAC address (dmac) |
| 208 | <code>l2-table set hash filter-id &lt;UINT:fid&gt;</code> | set configuration (fid) |
| 209 | <code>l2-table set hash enhanced-filter-id &lt;UINT:efid&gt;</code> | set configuration (efid) |
| 210 | <code>l2-table set hash vid &lt;UINT:vid&gt;</code> | set configuration (vid) |
| 211 | <code>l2-table set hash gip &lt;IPV4ADDR:gip&gt;</code> | set configuration (gip) |
| 212 | <code>l2-table set hash sip &lt;IPV4ADDR:sip&gt;</code> | set configuration (sip) |
| 213 | <code>l2-table set hash dip6 &lt;IPV6ADDR:dip&gt;</code> | set configuration (dip) |
| 214 | <code>l2-table set hash sip-filter ( enable &#124; disable )</code> | set configuration (on/off) |
| 215 | <code>l2-table set hash sip-index &lt;UINT:index&gt;</code> | set configuration (index) |
| 216 | <code>l2-table get hash ( uc-svl &#124; uc-ivl &#124; mc-svl &#124; mc-ivl &#124; mc-only &#124; sip-gip &#124; gip-fid &#124; gip-vid &#124; gip-only &#124; gip-fid-sipfilter &#124; gip-vid-sipfilter &#124; dip6 )</code> | query configuration |
| 217 | <code>l2-table show hash</code> | show configuration |

示例：

```
l2-table get mac-ucast vid 100 mac-address 00:11:22:33:44:55  # 查表项
l2-table set flush mac-ucast             # 清空动态表
l2-table set aging-time 300              # 老化 300 秒
l2-table get lookup-miss port 1 unicast action  # 未命中单播动作
```

## acl（151 条）

ACL: rule fields, actions (permit/drop/trap/mirror/redirect/meter), templates and range tables.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>acl init</code> | init configuration |
| 2 | <code>acl show</code> | show configuration |
| 3 | <code>acl clear</code> | clear configuration |
| 4 | <code>acl show rule</code> | show rule |
| 5 | <code>acl add entry &lt;UINT:index&gt;</code> | add entry (index) |
| 6 | <code>acl del entry &lt;UINT:index&gt;</code> | delete entry (index) |
| 7 | <code>acl del entry all</code> | delete entry |
| 8 | <code>acl get entry &lt;UINT:index&gt;</code> | query entry (index) |
| 9 | <code>acl set rule ( dmac &#124; smac ) data &lt;MACADDR:mac&gt; mask &lt;MACADDR:mac_mask&gt;</code> | set rule (mac, mac_mask) |
| 10 | <code>acl set rule ( dmac &#124; smac ) data &lt;MACADDR:mac&gt;</code> | set rule (mac) |
| 11 | <code>acl set rule ( sip &#124; dip ) data &lt;IPV4ADDR:ip&gt; mask &lt;IPV4ADDR:ip_mask&gt;</code> | set rule (ip, ip_mask) |
| 12 | <code>acl set rule ( sip &#124; dip ) data &lt;IPV4ADDR:ip&gt;</code> | set rule (ip) |
| 13 | <code>acl set rule ( sip6 &#124; dip6 ) data &lt;IPV6ADDR:ip6&gt;</code> | set rule (ip6) |
| 14 | <code>acl set rule ( sip6 &#124; dip6 ) data &lt;IPV6ADDR:ip6&gt; mask &lt;IPV6ADDR:ip6_mask&gt;</code> | set rule (ip6, ip6_mask) |
| 15 | <code>acl set rule ( ethertype &#124; gemport-llid &#124; next-header &#124; ip-proto ) data &lt;UINT:data&gt;</code> | set rule (data) |
| 16 | <code>acl set rule ( ethertype &#124; gemport-llid &#124; next-header &#124; ip-proto ) data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 17 | <code>acl set rule ( tcp-sport &#124; tcp-dport &#124; udp-sport &#124; udp-dport ) data &lt;UINT:data&gt;</code> | set rule (data) |
| 18 | <code>acl set rule ( tcp-sport &#124; tcp-dport &#124; udp-sport &#124; udp-dport ) data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 19 | <code>acl set rule ( sip-inner &#124; dip-inner ) data &lt;IPV4ADDR:ip&gt; mask &lt;IPV4ADDR:ip_mask&gt;</code> | set rule (ip, ip_mask) |
| 20 | <code>acl set rule ( sip-inner &#124; dip-inner ) data &lt;IPV4ADDR:ip&gt;</code> | set rule (ip) |
| 21 | <code>acl set rule ( ip-proto-inner &#124; frame-type-tags ) data &lt;UINT:data&gt;</code> | set rule (data) |
| 22 | <code>acl set rule ( ip-proto-inner &#124; frame-type-tags ) data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 23 | <code>acl set rule ( range-l4port-0 &#124; range-l4port-1 &#124; range-ip-0 &#124; range-ip-1 ) data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set L4 port range (data, mask) |
| 24 | <code>acl set rule range-l4port care-range &lt;MASK_LIST:list&gt;</code> | set L4 port range (list) |
| 25 | <code>acl set rule ( range-vid &#124; range-ip &#124; range-length ) care-range &lt;MASK_LIST:list&gt;</code> | set VID range (list) |
| 26 | <code>acl set rule range-l4port care-range ( &lt;MASK_LIST:list&gt; &#124; none ) mask-range &lt;MASK_LIST:mask&gt;</code> | set L4 port range (list, mask) |
| 27 | <code>acl set rule ( range-vid &#124; range-ip &#124; range-length ) care-range ( &lt;MASK_LIST:list&gt; &#124; none ) mask-range &lt;MASK_LIST:mask&gt;</code> | set VID range (list, mask) |
| 28 | <code>acl set rule ctag data vid &lt;UINT:vid&gt; priority &lt;UINT:priority&gt; cfi &lt;UINT:cfi&gt;</code> | set rule (vid, priority, cfi) |
| 29 | <code>acl set rule ctag data vid &lt;UINT:vid&gt; priority &lt;UINT:priority&gt; cfi &lt;UINT:cfi&gt; mask vid &lt;UINT:vid_mask&gt; priority &lt;UINT:priority_mask&gt; cfi &lt;UINT:cfi_mask&gt;</code> | set rule (vid, priority, cfi) |
| 30 | <code>acl set rule stag data vid &lt;UINT:vid&gt; priority &lt;UINT:priority&gt; dei &lt;UINT:dei&gt;</code> | set rule (vid, priority, dei) |
| 31 | <code>acl set rule stag data vid &lt;UINT:vid&gt; priority &lt;UINT:priority&gt; dei &lt;UINT:dei&gt; mask vid &lt;UINT:vid_mask&gt; priority &lt;UINT:priority_mask&gt; dei &lt;UINT:dei_mask&gt;</code> | set rule (vid, priority, dei) |
| 32 | <code>acl set rule user-field &lt;UINT:index&gt; data &lt;UINT:data&gt;</code> | set rule (index, data) |
| 33 | <code>acl set rule user-field &lt;UINT:index&gt; data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (index, data, mask) |
| 34 | <code>acl set rule pattern field-index &lt;UINT:index&gt; data &lt;UINT:data&gt;</code> | set rule (index, data) |
| 35 | <code>acl set rule pattern field-index &lt;UINT:index&gt; data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (index, data, mask) |
| 36 | <code>acl set rule field-valid care-field &lt;MASK_LIST:list&gt;</code> | set rule (list) |
| 37 | <code>acl set rule field-valid care-field &lt;MASK_LIST:list&gt; mask-field &lt;MASK_LIST:mask&gt;</code> | set rule (list, mask) |
| 38 | <code>acl set rule ext data &lt;UINT:data&gt;</code> | set rule (data) |
| 39 | <code>acl set rule ext data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 40 | <code>acl set rule care-tags { ctag } { ip } { ipv6 } { pppoe } { stag } { tcp } { udp } { no-ctag } { no-stag }</code> | set rule |
| 41 | <code>acl set rule port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set rule (ports) |
| 42 | <code>acl set rule template entry &lt;UINT:index&gt;</code> | set template (index) |
| 43 | <code>acl set rule operation reverse-state ( disable &#124; enable )</code> | set rule |
| 44 | <code>acl set rule state ( valid &#124; invalid )</code> | set rule |
| 45 | <code>acl get entry &lt;UINT:index&gt; action</code> | query action (index) |
| 46 | <code>acl get range-vid entry &lt;UINT:index&gt;</code> | query VID range (index) |
| 47 | <code>acl set range-vid entry &lt;UINT:index&gt; state ( invalid &#124; valid )</code> | set VID range (index) |
| 48 | <code>acl set range-vid entry &lt;UINT:index&gt; type ( svid &#124; cvid )</code> | set VID range (index) |
| 49 | <code>acl set range-vid entry &lt;UINT:index&gt; low-bound &lt;UINT:vid&gt;</code> | set VID range (index, vid) |
| 50 | <code>acl set range-vid entry &lt;UINT:index&gt; up-bound &lt;UINT:vid&gt;</code> | set VID range (index, vid) |
| 51 | <code>acl get range-ip entry &lt;UINT:index&gt;</code> | query IP range (index) |
| 52 | <code>acl set range-ip entry &lt;UINT:index&gt; state ( invalid &#124; valid )</code> | set IP range (index) |
| 53 | <code>acl set range-ip entry &lt;UINT:index&gt; type ( sip &#124; dip &#124; sip6 &#124; dip6 &#124; sip-inner &#124; dip-inner )</code> | set IP range (index) |
| 54 | <code>acl set range-ip entry &lt;UINT:index&gt; low-bound &lt;IPV4ADDR:low_bound_ip&gt; up-bound &lt;IPV4ADDR:up_bound_ip&gt;</code> | set IP range (index, low_bound_ip, up_bound_ip) |
| 55 | <code>acl set range-ip entry &lt;UINT:index&gt; low-bound-ip6 &lt;IPV6ADDR:low_ip&gt; up-bound-ip6 &lt;IPV6ADDR:up_ip&gt;</code> | set IP range (index, low_ip, up_ip) |
| 56 | <code>acl get range-l4port entry &lt;UINT:index&gt;</code> | query L4 port range (index) |
| 57 | <code>acl set range-l4port entry &lt;UINT:index&gt; state ( invalid &#124; valid )</code> | set L4 port range (index) |
| 58 | <code>acl set range-l4port entry &lt;UINT:index&gt; type ( src-port &#124; dst-port )</code> | set L4 port range (index) |
| 59 | <code>acl set range-l4port entry &lt;UINT:index&gt; low-bound &lt;UINT:l4port&gt;</code> | set L4 port range (index, l4port) |
| 60 | <code>acl set range-l4port entry &lt;UINT:index&gt; up-bound &lt;UINT:l4port&gt;</code> | set L4 port range (index, l4port) |
| 61 | <code>acl get range-length entry &lt;UINT:index&gt;</code> | query frame length range (index) |
| 62 | <code>acl set range-length entry &lt;UINT:index&gt; low-bound &lt;UINT:length&gt;</code> | set frame length range (index, length) |
| 63 | <code>acl set range-length entry &lt;UINT:index&gt; up-bound &lt;UINT:length&gt;</code> | set frame length range (index, length) |
| 64 | <code>acl set range-length entry &lt;UINT:index&gt; reverse-state ( disable &#124; enable )</code> | set frame length range (index) |
| 65 | <code>acl get port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query port (ports) |
| 66 | <code>acl set port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | set port (on/off) (ports) |
| 67 | <code>acl get port ( &lt;PORT_LIST:ports&gt; &#124; all ) permit</code> | query port (ports) |
| 68 | <code>acl set port ( &lt;PORT_LIST:ports&gt; &#124; all ) permit ( enable &#124; disable )</code> | set port (on/off) (ports) |
| 69 | <code>acl set action cvlan ingress vid &lt;UINT:vid&gt;</code> | set action (vid) |
| 70 | <code>acl set action cvlan egress vid &lt;UINT:vid&gt;</code> | set action (vid) |
| 71 | <code>acl set action cvlan using-svid</code> | set action |
| 72 | <code>acl set action cvlan meter &lt;UINT:index&gt;</code> | set action (index) |
| 73 | <code>acl set action cvlan statistic &lt;UINT:index&gt;</code> | set action (index) |
| 74 | <code>acl set action cvlan remarking dot1p &lt;UINT:priority&gt;</code> | set remarking (priority) |
| 75 | <code>acl set action cvlan bandwidth-metering &lt;UINT:index&gt;</code> | set action (index) |
| 76 | <code>acl set action svlan ingress svid &lt;UINT:svid&gt;</code> | set action (svid) |
| 77 | <code>acl set action svlan egress svid &lt;UINT:svid&gt;</code> | set action (svid) |
| 78 | <code>acl set action svlan using-cvid</code> | set action |
| 79 | <code>acl set action svlan meter &lt;UINT:index&gt;</code> | set action (index) |
| 80 | <code>acl set action svlan statistic &lt;UINT:index&gt;</code> | set action (index) |
| 81 | <code>acl set action svlan remarking dscp &lt;UINT:dscp&gt;</code> | set remarking (dscp) |
| 82 | <code>acl set action svlan remarking dot1p &lt;UINT:priority&gt;</code> | set remarking (priority) |
| 83 | <code>acl set action svlan route nexthop &lt;UINT:index&gt;</code> | set action (index) |
| 84 | <code>acl set action svlan bandwidth-metering &lt;UINT:index&gt;</code> | set action (index) |
| 85 | <code>acl set action priority assign-priority &lt;UINT:priority&gt;</code> | set action (priority) |
| 86 | <code>acl set action priority remarking dscp &lt;UINT:dscp&gt;</code> | set remarking (dscp) |
| 87 | <code>acl set action priority remarking dot1p &lt;UINT:priority&gt;</code> | set remarking (priority) |
| 88 | <code>acl set action priority remarking tos-tc &lt;UINT:tos&gt; mask &lt;UINT:mask&gt;</code> | set remarking (tos, mask) |
| 89 | <code>acl set action priority meter &lt;UINT:index&gt;</code> | set action (index) |
| 90 | <code>acl set action priority statistic &lt;UINT:index&gt;</code> | set action (index) |
| 91 | <code>acl set action priority route nexthop &lt;UINT:index&gt;</code> | set action (index) |
| 92 | <code>acl set action priority bandwidth-metering &lt;UINT:index&gt;</code> | set action (index) |
| 93 | <code>acl set action remarking dscp &lt;UINT:dscp&gt;</code> | set remarking (dscp) |
| 94 | <code>acl set action remarking dot1p &lt;UINT:priority&gt;</code> | set remarking (priority) |
| 95 | <code>acl set action meter &lt;UINT:index&gt;</code> | set action (index) |
| 96 | <code>acl set action statistic &lt;UINT:index&gt;</code> | set action (index) |
| 97 | <code>acl set action bandwidth-metering &lt;UINT:index&gt;</code> | set action (index) |
| 98 | <code>acl set action police remarking dot1p &lt;UINT:priority&gt;</code> | set remarking (priority) |
| 99 | <code>acl set action trap-to-cpu</code> | set action |
| 100 | <code>acl set action drop</code> | set action |
| 101 | <code>acl set action copy-to-cpu</code> | set action |
| 102 | <code>acl set action forward-nop</code> | set action |
| 103 | <code>acl set action trap-to-slave-cpu</code> | set action |
| 104 | <code>acl set action copy port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set action (ports) |
| 105 | <code>acl set action redirect port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set action (ports) |
| 106 | <code>acl set action mirror port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | set action (ports) |
| 107 | <code>acl set action egressmember port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set action (ports) |
| 108 | <code>acl set action interrupt</code> | set action |
| 109 | <code>acl set action latch-index</code> | set action |
| 110 | <code>acl set action classf none</code> | set action |
| 111 | <code>acl set action classf sid &lt;UINT:sid&gt;</code> | set action (sid) |
| 112 | <code>acl set action classf llid &lt;UINT:llid&gt;</code> | set action (llid) |
| 113 | <code>acl set action classf ext-member ( &lt;PORT_LIST:ext&gt; &#124; all )</code> | set action (ext) |
| 114 | <code>acl set action classf remarking dot1p &lt;UINT:priority&gt;</code> | set remarking (priority) |
| 115 | <code>acl set action route nexthop &lt;UINT:index&gt;</code> | set action (index) |
| 116 | <code>acl set action route remarking dot1p &lt;UINT:priority&gt;</code> | set remarking (priority) |
| 117 | <code>acl set action none</code> | set action |
| 118 | <code>acl show action</code> | show action |
| 119 | <code>acl clear action</code> | clear action |
| 120 | <code>acl show template</code> | show template |
| 121 | <code>acl clear template</code> | clear template |
| 122 | <code>acl set template ( stag &#124; ctag &#124; ethertype &#124; gem-llid &#124; ipv6-next-header &#124; unknown &#124; range-ip )</code> | set IP range |
| 123 | <code>acl set template ( dip &#124; sip &#124; range-length )</code> | set frame length range |
| 124 | <code>acl set template ( smac &#124; dmac &#124; range-l4port )</code> | set L4 port range |
| 125 | <code>acl set template ( sip6 &#124; dip6 &#124; range-vid )</code> | set VID range |
| 126 | <code>acl set template ( sip-15-0 &#124; sip-31-16 &#124; dip-15-0 &#124; dip-31-16 &#124; ipv4-protocol )</code> | set template |
| 127 | <code>acl set template ( sip6-15-0 &#124; sip6-31-16 &#124; dip6-15-0 &#124; dip6-31-16 )</code> | set template |
| 128 | <code>acl set template ( sip-inner &#124; dip-inner &#124; ip-proto-inner &#124; frame-type-tags )</code> | set template |
| 129 | <code>acl set template ( tcp-sport &#124; tcp-dport )</code> | set template |
| 130 | <code>acl set template ( udp-sport &#124; udp-dport )</code> | set template |
| 131 | <code>acl set template ( sip6-47-32 &#124; sip6-63-48 &#124; dip6-47-32 &#124; dip6-63-48 )</code> | set template |
| 132 | <code>acl set template ( sip6-79-64 &#124; sip6-95-80 &#124; sip6-111-96 &#124; sip6-127-112 )</code> | set template |
| 133 | <code>acl set template ( dip6-79-64 &#124; dip6-95-80 &#124; dip6-111-96 &#124; dip6-127-112 )</code> | set template |
| 134 | <code>acl set template ( smac-15-0 &#124; smac-31-16 &#124; smac-47-32 &#124; dmac-15-0 &#124; dmac-31-16 &#124; dmac-47-32 )</code> | set template |
| 135 | <code>acl set template user-field &lt;UINT:index&gt;</code> | set template (index) |
| 136 | <code>acl set template ( field-valid &#124; ext-pmask )</code> | set template |
| 137 | <code>acl add template entry &lt;UINT:index&gt;</code> | add template (index) |
| 138 | <code>acl del template entry &lt;UINT:index&gt;</code> | delete template (index) |
| 139 | <code>acl get template entry &lt;UINT:index&gt;</code> | query template (index) |
| 140 | <code>acl set mode ( 64-entries &#124; 128-entries )</code> | set mode |
| 141 | <code>acl get mode</code> | query mode |
| 142 | <code>field-selector set index &lt;UINT:index&gt; format ( inner-ipv4-header &#124; inner-ipv6-header &#124; inner-ip-payload ) offset &lt;UINT:offset&gt;</code> | set format (index, offset) |
| 143 | <code>field-selector set index &lt;UINT:index&gt; format ( outer-ipv4-header &#124; outer-ipv6-header &#124; outer-ip-payload ) offset &lt;UINT:offset&gt;</code> | set format (index, offset) |
| 144 | <code>field-selector set index &lt;UINT:index&gt; format ( default &#124; raw &#124; llc &#124; pppoe &#124; arp &#124; ipv4-header &#124; ipv6-header &#124; ip-payload &#124; l4-payload ) offset &lt;UINT:offset&gt;</code> | set format (index, offset) |
| 145 | <code>field-selector get index &lt;UINT:index&gt;</code> | query configuration (index) |
| 146 | <code>acl get reason</code> | query configuration |
| 147 | <code>acl get reason ( all &#124; cvlan &#124; svlan &#124; priority &#124; policing &#124; forward &#124; extend &#124; route )</code> | query SVLAN |
| 148 | <code>acl set meter-mode ( policing-only &#124; bandwidth-occupy )</code> | set mode |
| 149 | <code>acl get meter-mode</code> | query mode |
| 150 | <code>acl get entry valid</code> | query entry |
| 151 | <code>acl dump debug counter</code> | dump configuration |

示例：

```
acl init
acl set rule dmac data 00:11:22:33:44:55 mask ff:ff:ff:ff:ff:00
acl set action drop
acl set port 1 state enable
```

## classf（108 条）

Classifier: match VLAN/priority/ethertype/protocol bits and apply upstream/downstream actions.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>classf show</code> | show configuration |
| 2 | <code>classf clear</code> | clear configuration |
| 3 | <code>classf init</code> | init configuration |
| 4 | <code>classf add entry &lt;UINT:index&gt;</code> | add entry (index) |
| 5 | <code>classf del entry &lt;UINT:index&gt;</code> | delete entry (index) |
| 6 | <code>classf del entry all</code> | delete entry |
| 7 | <code>classf get entry &lt;UINT:index&gt;</code> | query entry (index) |
| 8 | <code>classf get entry valid</code> | query entry |
| 9 | <code>classf set rule direction ( upstream &#124; downstream )</code> | set rule |
| 10 | <code>classf set rule tos-sid data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 11 | <code>classf set rule tag-vid data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 12 | <code>classf set rule tag-priority data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 13 | <code>classf set rule internal-priority data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 14 | <code>classf set rule svlan-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 15 | <code>classf set rule cvlan-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 16 | <code>classf set rule uni data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 17 | <code>classf set rule ether-type data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 18 | <code>classf set rule hit-acl data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 19 | <code>classf set rule inner-vlan data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 20 | <code>classf set rule range-l4port data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set L4 port range (data, mask) |
| 21 | <code>classf set rule range-ip data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set IP range (data, mask) |
| 22 | <code>classf set rule wan-if data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 23 | <code>classf set rule ipmc-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 24 | <code>classf set rule ip6mc-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 25 | <code>classf set rule ipmc-ip6mc-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 26 | <code>classf set rule igmp-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 27 | <code>classf set rule mld-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 28 | <code>classf set rule igmp-mld-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 29 | <code>classf set rule dei-cfi data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 30 | <code>classf set rule pppoe-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 31 | <code>classf set rule ipv4-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 32 | <code>classf set rule ipv6-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 33 | <code>classf set rule intVidTagIf-bit data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 34 | <code>classf set rule hit-cf-acl data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 35 | <code>classf set rule stpid-sel data &lt;UINT:data&gt; mask &lt;UINT:mask&gt;</code> | set rule (data, mask) |
| 36 | <code>classf set rule template entry &lt;UINT:entry&gt;</code> | set template (entry) |
| 37 | <code>classf set operation entry &lt;UINT:index&gt; ( upstream &#124; downstream ) ( hit &#124; not )</code> | set entry (index) |
| 38 | <code>classf set upstream-action svlan-act ( nop &#124; vs-tpid &#124; c-tpid &#124; del &#124; transparent &#124; stag-tpid &#124; act-disable &#124; vs-tpid2 )</code> | set action |
| 39 | <code>classf set upstream-action cvlan-act ( nop &#124; c-tag &#124; c2s &#124; del &#124; transparent &#124; act-disable )</code> | set action |
| 40 | <code>classf set upstream-action svlan-id-act assign &lt;UINT:vid&gt;</code> | set action (vid) |
| 41 | <code>classf set upstream-action svlan-id-act ( copy-outer &#124; copy-inner ) { &lt;UINT:vid&gt; }</code> | set action (vid) |
| 42 | <code>classf set upstream-action svlan-id-act nop</code> | set action |
| 43 | <code>classf set upstream-action svlan-priority-act assign &lt;UINT:priority&gt;</code> | set action (priority) |
| 44 | <code>classf set upstream-action svlan-priority-act ( copy-outer &#124; copy-inner &#124; internal-priority &#124; dscp-priority ) { &lt;UINT:priority&gt; }</code> | set action (priority) |
| 45 | <code>classf set upstream-action svlan-priority-act nop</code> | set action |
| 46 | <code>classf set upstream-action cvlan-id-act assign &lt;UINT:vid&gt;</code> | set action (vid) |
| 47 | <code>classf set upstream-action cvlan-id-act ( copy-outer &#124; copy-inner &#124; internal-vid ) { &lt;UINT:vid&gt; }</code> | set action (vid) |
| 48 | <code>classf set upstream-action cvlan-id-act nop</code> | set action |
| 49 | <code>classf set upstream-action cvlan-priority-act assign &lt;UINT:priority&gt;</code> | set action (priority) |
| 50 | <code>classf set upstream-action cvlan-priority-act ( copy-outer &#124; copy-inner &#124; internal-priority &#124; dscp-priority ) { &lt;UINT:priority&gt; }</code> | set action (priority) |
| 51 | <code>classf set upstream-action cvlan-priority-act nop</code> | set action |
| 52 | <code>classf set upstream-action sid-act ( sid &#124; qid ) &lt;UINT:id&gt;</code> | set action (id) |
| 53 | <code>classf set upstream-action sid-act ( nop &#124; act-disable )</code> | set action |
| 54 | <code>classf set upstream-action priority-act ( follow-swcore &#124; act-disable )</code> | set action |
| 55 | <code>classf set upstream-action priority-act assign &lt;UINT:priority&gt;</code> | set action (priority) |
| 56 | <code>classf set upstream-action remark-dscp ( enable &#124; disable &#124; act-disable )</code> | set action (on/off) |
| 57 | <code>classf set upstream-action remark-dscp &lt;UINT:dscp&gt;</code> | set action (dscp) |
| 58 | <code>classf set upstream-action drop  ( enable &#124; disable &#124; act-disable )</code> | set action (on/off) |
| 59 | <code>classf set upstream-action ( trap &#124; drop-pon )</code> | set action |
| 60 | <code>classf set upstream-action statistic &lt;UINT:index&gt;</code> | set action (index) |
| 61 | <code>classf set downstream-action svlan-act ( nop &#124; vs-tpid &#124; c-tpid &#124; del &#124; transparent &#124; sp2c &#124; stag-tpid &#124; act-disable &#124; vs-tpid2 )</code> | set action |
| 62 | <code>classf set downstream-action svlan-id-act assign &lt;UINT:vid&gt;</code> | set action (vid) |
| 63 | <code>classf set downstream-action svlan-id-act ( copy-outer &#124; copy-inner ) { &lt;UINT:vid&gt; }</code> | set action (vid) |
| 64 | <code>classf set downstream-action svlan-id-act ( sp2c &#124; nop )</code> | set action |
| 65 | <code>classf set downstream-action svlan-priority-act assign &lt;UINT:priority&gt;</code> | set action (priority) |
| 66 | <code>classf set downstream-action svlan-priority-act ( copy-outer &#124; copy-inner &#124; internal-priority &#124; dscp-priority ) { &lt;UINT:priority&gt; }</code> | set action (priority) |
| 67 | <code>classf set downstream-action svlan-priority-act ( sp2c &#124; nop )</code> | set action |
| 68 | <code>classf set downstream-action cvlan-act ( nop &#124; c-tag &#124; sp2c &#124; del &#124; transparent &#124; act-disable )</code> | set action |
| 69 | <code>classf set downstream-action cvlan-id-act ( copy-outer &#124; copy-inner &#124; lookup-table )  { &lt;UINT:vid&gt; }</code> | set action (vid) |
| 70 | <code>classf set downstream-action cvlan-id-act ( nop &#124; sp2c )</code> | set action |
| 71 | <code>classf set downstream-action cvlan-id-act assign &lt;UINT:cvid&gt;</code> | set action (cvid) |
| 72 | <code>classf set downstream-action cvlan-priority-act ( copy-outer &#124; copy-inner &#124; internal-priority &#124; dscp-priority ) { &lt;UINT:priority&gt; }</code> | set action (priority) |
| 73 | <code>classf set downstream-action cvlan-priority-act ( nop &#124; sp2c )</code> | set action |
| 74 | <code>classf set downstream-action cvlan-priority-act assign &lt;UINT:priority&gt;</code> | set action (priority) |
| 75 | <code>classf set downstream-action priority-act ( follow-swcore &#124; act-disable )</code> | set action |
| 76 | <code>classf set downstream-action priority-act assign &lt;UINT:priority&gt;</code> | set action (priority) |
| 77 | <code>classf set downstream-action uni-forward-act ( flood &#124; forced ) port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set action (ports) |
| 78 | <code>classf set downstream-action uni-forward-act ( nop &#124; trap &#124; act-disable )</code> | set action |
| 79 | <code>classf set downstream-action remark-dscp ( enable &#124; disable &#124; act-disable )</code> | set action (on/off) |
| 80 | <code>classf set downstream-action remark-dscp &lt;UINT:dscp&gt;</code> | set action (dscp) |
| 81 | <code>classf set upstream-unmatch-act ( drop &#124; permit &#124; permit-without-pon )</code> | set unmatch action |
| 82 | <code>classf get upstream-unmatch-act</code> | query unmatch action |
| 83 | <code>classf set downstream-unmatch-act ( drop &#124; permit )</code> | set unmatch action |
| 84 | <code>classf get downstream-unmatch-act</code> | query unmatch action |
| 85 | <code>classf set remarking dscp priority &lt;UINT:priority&gt; dscp &lt;UINT:dscp&gt;</code> | set remarking (priority, dscp) |
| 86 | <code>classf get remarking dscp</code> | query remarking |
| 87 | <code>classf set cf-sel-port ( pon &#124; rg ) ( enable &#124; disable )</code> | set classifier select port (on/off) |
| 88 | <code>classf set cf-sel-port port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( enable &#124; disable )</code> | set classifier select port (on/off) (ports) |
| 89 | <code>classf get cf-sel-port</code> | query classifier select port |
| 90 | <code>classf get range-ip entry &lt;UINT:index&gt;</code> | query IP range (index) |
| 91 | <code>classf set range-ip entry &lt;UINT:index&gt; type ( sip &#124; dip )</code> | set IP range (index) |
| 92 | <code>classf set range-ip entry &lt;UINT:index&gt; low-bound &lt;IPV4ADDR:low_bound_ip&gt; up-bound &lt;IPV4ADDR:up_bound_ip&gt;</code> | set IP range (index, low_bound_ip, up_bound_ip) |
| 93 | <code>classf get range-l4port entry &lt;UINT:index&gt;</code> | query L4 port range (index) |
| 94 | <code>classf set range-l4port entry &lt;UINT:index&gt; type ( src-port &#124; dst-port )</code> | set L4 port range (index) |
| 95 | <code>classf set range-l4port entry &lt;UINT:index&gt; low-bound &lt;UINT:l4lport&gt; up-bound &lt;UINT:l4uport&gt;</code> | set L4 port range (index, l4lport, l4uport) |
| 96 | <code>classf set permit-sel-range ( 0to511 &#124; 64to511 )</code> | set permit select range |
| 97 | <code>classf get permit-sel-range</code> | query permit select range |
| 98 | <code>classf set us-1p-remark-prior ( cf &#124; acl )</code> | set US 1p remark priority |
| 99 | <code>classf get us-1p-remark-prior</code> | query US 1p remark priority |
| 100 | <code>classf set template-pattern0 ( us &#124; ds ) &lt;UINT:index&gt; vid-cfg ( ingress-cvid &#124; ingress-outer-vid &#124; internal-cvid ) pri-cfg ( ingress-cpri &#124; internal-pri &#124; remark-cpri )</code> | set template (index) |
| 101 | <code>classf get template-pattern0 ( us &#124; ds ) &lt;UINT:index&gt;</code> | query template (index) |
| 102 | <code>classf set num-pattern1 &lt;UINT:num&gt;</code> | set pattern 1 count (num) |
| 103 | <code>classf get num-pattern1</code> | query pattern 1 count |
| 104 | <code>classf set default-wan-if l2 &lt;UINT:l2wan&gt;</code> | set default WAN interface (l2wan) |
| 105 | <code>classf set default-wan-if mcast &lt;UINT:mcastwan&gt;</code> | set default WAN interface (mcastwan) |
| 106 | <code>classf get default-wan-if</code> | query default WAN interface |
| 107 | <code>classf set trap-pri &lt;UINT:pri&gt;</code> | set trap priority (pri) |
| 108 | <code>classf get trap-pri</code> | query trap priority |

示例：

```
classf init
classf set rule tag-vid data 100 mask fff
classf set upstream-action drop enable
```

## qos（49 条）

QoS: priority selectors, priority-to-queue mapping, scheduling (strict/wfq/wrr), weights, DSCP/802.1p remarking.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>qos init</code> | init configuration |
| 2 | <code>qos get priority-selector group-id &lt;UINT:index&gt;</code> | query priority selector (index) |
| 3 | <code>qos set priority-selector group-id &lt;UINT:index&gt; port &lt;UINT:weight&gt;</code> | set priority selector (index, weight) |
| 4 | <code>qos set priority-selector group-id &lt;UINT:index&gt; dot1q &lt;UINT:weight&gt;</code> | set priority selector (index, weight) |
| 5 | <code>qos set priority-selector group-id &lt;UINT:index&gt; dscp &lt;UINT:weight&gt;</code> | set priority selector (index, weight) |
| 6 | <code>qos set priority-selector group-id &lt;UINT:index&gt; acl &lt;UINT:weight&gt;</code> | set priority selector (index, weight) |
| 7 | <code>qos set priority-selector group-id &lt;UINT:index&gt; lookup-table &lt;UINT:weight&gt;</code> | set priority selector (index, weight) |
| 8 | <code>qos set priority-selector group-id &lt;UINT:index&gt; smac &lt;UINT:weight&gt;</code> | set priority selector (index, weight) |
| 9 | <code>qos set priority-selector group-id &lt;UINT:index&gt; svlan &lt;UINT:weight&gt;</code> | set priority selector (index, weight) |
| 10 | <code>qos set priority-selector group-id &lt;UINT:index&gt; vlan &lt;UINT:weight&gt;</code> | set priority selector (index, weight) |
| 11 | <code>qos set priority-selector group-id &lt;UINT:index&gt; l4 &lt;UINT:weight&gt;</code> | set priority selector (index, weight) |
| 12 | <code>qos set priority-selector port ( &lt;PORT_LIST:ports&gt; &#124; all ) group-id &lt;UINT:index&gt;</code> | set priority selector (ports, index) |
| 13 | <code>qos get priority-selector port ( &lt;PORT_LIST:ports&gt; &#124; all ) group-id</code> | query priority selector (ports) |
| 14 | <code>qos get priority-to-queue port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query priority-to-queue map (ports) |
| 15 | <code>qos set priority-to-queue port ( &lt;PORT_LIST:ports&gt; &#124; all ) table &lt;UINT:index&gt;</code> | set priority-to-queue map (ports, index) |
| 16 | <code>qos get priority-to-queue</code> | query priority-to-queue map |
| 17 | <code>qos get priority-to-queue table &lt;UINT:index&gt;</code> | query priority-to-queue map (index) |
| 18 | <code>qos set priority-to-queue table &lt;UINT:index&gt; priority &lt;MASK_LIST:priority&gt; queue-id &lt;UINT:qid&gt;</code> | set priority-to-queue map (index, priority, qid) |
| 19 | <code>qos get remarking port ( &lt;PORT_LIST:ports&gt; &#124; all ) dscp source</code> | query remarking (ports) |
| 20 | <code>qos set remarking port ( &lt;PORT_LIST:ports&gt; &#124; all ) dscp source ( internal-priority &#124; user-priority &#124; dscp )</code> | set remarking (ports) |
| 21 | <code>qos get remarking dscp ( inter-priority &#124; original-dscp )</code> | query remarking |
| 22 | <code>qos set remarking dscp inter-priority &lt;UINT:priority&gt; remarking-dscp &lt;UINT:dscp&gt;</code> | set remarking (priority, dscp) |
| 23 | <code>qos set remarking dscp original-dscp &lt;MASK_LIST:original_dscp&gt; remarking-dscp &lt;UINT:remarking_dscp&gt;</code> | set remarking (original_dscp, remarking_dscp) |
| 24 | <code>qos get remapping dot1p</code> | query remapping |
| 25 | <code>qos set remapping dot1p dot1p-priority &lt;UINT:dot1p_priority&gt; internal-priority &lt;UINT:internal_priority&gt;</code> | set remapping (dot1p_priority, internal_priority) |
| 26 | <code>qos get remapping dscp</code> | query remapping |
| 27 | <code>qos set remapping dscp dscp &lt;MASK_LIST:dscp&gt; internal-priority &lt;UINT:priority&gt;</code> | set remapping (dscp, priority) |
| 28 | <code>qos get avb remapping</code> | query remapping |
| 29 | <code>qos get avb remapping internal-priority &lt;UINT:priority&gt;</code> | query remapping (priority) |
| 30 | <code>qos set avb remapping internal-priority &lt;UINT:priority&gt; user-priority &lt;UINT:user_priority&gt;</code> | set remapping (priority, user_priority) |
| 31 | <code>qos get avb remapping port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query remapping (ports) |
| 32 | <code>qos set avb remapping port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | set remapping (on/off) (ports) |
| 33 | <code>qos get remapping forward-to-cpu</code> | query remapping |
| 34 | <code>qos get remapping forward-to-cpu internal-priority &lt;UINT:priority&gt;</code> | query remapping (priority) |
| 35 | <code>qos set remapping forward-to-cpu internal-priority &lt;UINT:priority&gt; remapping-priority &lt;UINT:remapping_priority&gt;</code> | set remapping (priority, remapping_priority) |
| 36 | <code>qos get remapping port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query remapping (ports) |
| 37 | <code>qos set remapping port ( &lt;PORT_LIST:ports&gt; &#124; all ) internal-priority &lt;UINT:priority&gt;</code> | set remapping (ports, priority) |
| 38 | <code>qos get remarking ( dot1p &#124; dscp ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query remarking (ports) |
| 39 | <code>qos set remarking ( dot1p &#124; dscp ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set remarking (ports) |
| 40 | <code>qos get remarking dot1p</code> | query remarking |
| 41 | <code>qos set remarking dot1p user-priority &lt;UINT:priority&gt; dot1p-priority &lt;UINT:dot1p_priority&gt;</code> | set remarking (priority, dot1p_priority) |
| 42 | <code>qos get scheduling algorithm port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id &lt;UINT:qid&gt;</code> | query scheduling (ports, qid) |
| 43 | <code>qos set scheduling algorithm port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id &lt;UINT:qid&gt; ( strict &#124; wfq )</code> | set scheduling (ports, qid) |
| 44 | <code>qos get scheduling queue-weight port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id &lt;UINT:qid&gt;</code> | query scheduling (ports, qid) |
| 45 | <code>qos set scheduling queue-weight port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id &lt;UINT:qid&gt; weight &lt;UINT:weight&gt;</code> | set scheduling (ports, qid, weight) |
| 46 | <code>qos set scheduling type ( wrr &#124; wfq )</code> | set scheduling |
| 47 | <code>qos get scheduling type</code> | query scheduling |
| 48 | <code>qos get remarking port ( &lt;PORT_LIST:ports&gt; &#124; all ) dot1p source</code> | query remarking (ports) |
| 49 | <code>qos set remarking port ( &lt;PORT_LIST:ports&gt; &#124; all ) dot1p source ( original-ctag-priority &#124; user-priority )</code> | set remarking (ports) |

示例：

```
qos init
qos get priority-to-queue port 1
qos set scheduling algorithm port 1 queue-id 0 strict
```

## meter（16 条）

Meters: token-bucket parameters (CIR/CBS/EBS) referenced by ACL/QoS.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>meter init</code> | init configuration |
| 2 | <code>meter get entry &lt;MASK_LIST:index&gt;</code> | query entry (index) |
| 3 | <code>meter get entry &lt;MASK_LIST:index&gt; burst-size</code> | query entry (index) |
| 4 | <code>meter set entry &lt;MASK_LIST:index&gt; burst-size &lt;UINT:size&gt;</code> | set entry (index, size) |
| 5 | <code>meter get entry &lt;MASK_LIST:index&gt; ifg</code> | query entry (index) |
| 6 | <code>meter set entry &lt;MASK_LIST:index&gt; ifg ( exclude &#124; include )</code> | set entry (index) |
| 7 | <code>meter get entry &lt;MASK_LIST:index&gt; meter-exceed</code> | query entry (index) |
| 8 | <code>meter reset entry &lt;MASK_LIST:index&gt; meter-exceed</code> | reset entry (index) |
| 9 | <code>meter get tick-token</code> | query configuration |
| 10 | <code>meter set tick-token tick-period &lt;UINT:period&gt; token &lt;UINT:token&gt;</code> | set configuration (period, token) |
| 11 | <code>meter get pon-tick-token</code> | query PON |
| 12 | <code>meter set pon-tick-token tick-period &lt;UINT:period&gt; token &lt;UINT:token&gt;</code> | set PON (period, token) |
| 13 | <code>meter get entry &lt;MASK_LIST:index&gt; rate</code> | query entry (index) |
| 14 | <code>meter set entry &lt;MASK_LIST:index&gt; rate &lt;UINT:rate&gt;</code> | set entry (index, rate) |
| 15 | <code>meter get entry &lt;MASK_LIST:index&gt; meter-mode</code> | query entry (index) |
| 16 | <code>meter set entry &lt;MASK_LIST:index&gt; meter-mode ( bit-rate &#124; packet-rate )</code> | set entry (index) |

示例：

```
meter init
meter get entry 0
```

## bandwidth（26 条）

Bandwidth: port/queue rate limiting, ingress flow control, IFG accounting, host bandwidth table.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>bandwidth init</code> | init configuration |
| 2 | <code>bandwidth get egress ifg</code> | query egress |
| 3 | <code>bandwidth set egress ifg ( exclude &#124; include )</code> | set egress |
| 4 | <code>bandwidth get egress ifg port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query egress (ports) |
| 5 | <code>bandwidth set egress ifg port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( exclude &#124; include )</code> | set egress (ports) |
| 6 | <code>bandwidth get egress port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query egress (ports) |
| 7 | <code>bandwidth get egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all )</code> | query egress (ports, qid) |
| 8 | <code>bandwidth set egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id &lt;UINT:qid&gt; apr-index &lt;UINT:index&gt;</code> | set egress (ports, qid, index) |
| 9 | <code>bandwidth set egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id &lt;UINT:qid&gt; share-bandwidth state ( disable &#124; enable )</code> | set egress (ports, qid) |
| 10 | <code>bandwidth set egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) rate &lt;UINT:rate&gt;</code> | set egress (ports, rate) |
| 11 | <code>bandwidth get ingress bypass-packet state</code> | query ingress |
| 12 | <code>bandwidth set ingress bypass-packet state ( disable &#124; enable )</code> | set ingress |
| 13 | <code>bandwidth get ingress flow-control port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query flow control (ports) |
| 14 | <code>bandwidth set ingress flow-control port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set flow control (ports) |
| 15 | <code>bandwidth get ingress ifg port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query ingress (ports) |
| 16 | <code>bandwidth set ingress ifg port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( exclude &#124; include )</code> | set ingress (ports) |
| 17 | <code>bandwidth get ingress port ( &lt;PORT_LIST:ports&gt; &#124; all ) rate</code> | query ingress (ports) |
| 18 | <code>bandwidth set ingress port ( &lt;PORT_LIST:ports&gt; &#124; all ) rate &lt;UINT:rate&gt;</code> | set ingress (ports, rate) |
| 19 | <code>bandwidth get host entry &lt;UINT:index&gt; ( ingress &#124; egress ) state</code> | query entry (index) |
| 20 | <code>bandwidth set host entry &lt;UINT:index&gt; ( ingress &#124; egress ) state ( disable &#124; enable )</code> | set entry (index) |
| 21 | <code>bandwidth get host entry &lt;UINT:index&gt; mac-address</code> | query MAC address (index) |
| 22 | <code>bandwidth set host entry &lt;UINT:index&gt; mac-address &lt;MACADDR:mac&gt;</code> | set MAC address (index, mac) |
| 23 | <code>bandwidth get host entry &lt;UINT:index&gt; meter-index</code> | query entry (index) |
| 24 | <code>bandwidth set host entry &lt;UINT:index&gt; meter-index &lt;UINT:meter_index&gt;</code> | set entry (index, meter_index) |
| 25 | <code>bandwidth get host entry &lt;UINT:index&gt; ( ingress &#124; egress ) meter-index</code> | query entry (index) |
| 26 | <code>bandwidth set host entry &lt;UINT:index&gt; ( ingress &#124; egress ) meter-index &lt;UINT:meter_index&gt;</code> | set entry (index, meter_index) |

示例：

```
bandwidth set ingress port 1 rate 100000   # 入向 100Mbps（单位见正文）
bandwidth get egress port all
```

## flowctrl（94 条）

Flow control: pause frames, watermarks, drop policy, congestion management.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>flowctrl dump threshold ( switch &#124; pon &#124; swpbo )</code> | dump switch global |
| 2 | <code>flowctrl dump used-page ( switch &#124; pon )</code> | dump switch global |
| 3 | <code>flowctrl dump used-page</code> | dump configuration |
| 4 | <code>flowctrl set type ( ingress &#124; egress )</code> | set ingress |
| 5 | <code>flowctrl get type</code> | query configuration |
| 6 | <code>flowctrl set drop-all threshold &lt;UINT:threshold&gt;</code> | set configuration (threshold) |
| 7 | <code>flowctrl get drop-all threshold</code> | query configuration |
| 8 | <code>flowctrl set pause-all threshold &lt;UINT:threshold&gt;</code> | set configuration (threshold) |
| 9 | <code>flowctrl get pause-all threshold</code> | query configuration |
| 10 | <code>flowctrl set ingress system ( flowctrl-threshold &#124; drop-threshold ) ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold &lt;UINT:threshold&gt;</code> | set flow control (threshold) |
| 11 | <code>flowctrl get ingress system (  flowctrl-threshold &#124; drop-threshold ) ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold</code> | query flow control |
| 12 | <code>flowctrl set ingress port ( flowctrl-threshold &#124; drop-threshold ) ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold &lt;UINT:threshold&gt;</code> | set flow control (threshold) |
| 13 | <code>flowctrl get ingress port ( flowctrl-threshold &#124; drop-threshold ) ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold</code> | query flow control |
| 14 | <code>flowctrl set ingress egress-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) threshold &lt;UINT:threshold&gt;</code> | set ingress (ports, threshold) |
| 15 | <code>flowctrl get ingress egress-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) threshold</code> | query ingress (ports) |
| 16 | <code>flowctrl set ingress egress-drop queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) threshold &lt;UINT:threshold&gt;</code> | set ingress (qid, threshold) |
| 17 | <code>flowctrl get ingress egress-drop queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) threshold</code> | query ingress (qid) |
| 18 | <code>flowctrl set ingress egress-drop ( port-gap &#124; queue-gap ) threshold &lt;UINT:threshold&gt;</code> | set ingress (threshold) |
| 19 | <code>flowctrl get ingress egress-drop ( port-gap &#124; queue-gap ) threshold</code> | query ingress |
| 20 | <code>flowctrl set ingress egress-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) drop ( enable &#124; disable )</code> | set ingress (on/off) (ports, qid) |
| 21 | <code>flowctrl get ingress egress-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) drop</code> | query ingress (ports, qid) |
| 22 | <code>flowctrl set ingress pon system ( high-off &#124; high-on &#124; low-off &#124; low-on &#124; drop-high-off &#124; drop-high-on &#124; drop-low-off &#124; drop-low-on ) threshold &lt;UINT:threshold&gt;</code> | set ingress (threshold) |
| 23 | <code>flowctrl get ingress pon system ( high-off &#124; high-on &#124; low-off &#124; low-on &#124; drop-high-off &#124; drop-high-on &#124; drop-low-off &#124; drop-low-on ) threshold</code> | query ingress |
| 24 | <code>flowctrl set ingress pon port ( high-off &#124; high-on &#124; low-off &#124; low-on &#124; drop-high-off &#124; drop-high-on &#124; drop-low-off &#124; drop-low-on ) threshold &lt;UINT:threshold&gt;</code> | set ingress (threshold) |
| 25 | <code>flowctrl get ingress pon port ( high-off &#124; high-on &#124; low-off &#124; low-on &#124; drop-high-off &#124; drop-high-on &#124; drop-low-off &#124; drop-low-on ) threshold</code> | query ingress |
| 26 | <code>flowctrl set ingress pon sid &lt;UINT:sid&gt; state ( enable &#124; disable )</code> | set ingress (on/off) (sid) |
| 27 | <code>flowctrl get ingress pon sid &lt;UINT:sid&gt; state</code> | query ingress (sid) |
| 28 | <code>flowctrl set max-page-clear</code> | set configuration |
| 29 | <code>flowctrl set max-page-clear switch</code> | set switch global |
| 30 | <code>flowctrl set max-page-clear egress-port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | set egress (ports) |
| 31 | <code>flowctrl set total-pktcnt-clear</code> | set configuration |
| 32 | <code>flowctrl set max-page-clear used-page</code> | set configuration |
| 33 | <code>flowctrl set max-page-clear egress-queue port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all )</code> | set egress (ports, qid) |
| 34 | <code>flowctrl get used-page-cnt ( ingress &#124; egress ) port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo )</code> | query ingress (ports) |
| 35 | <code>flowctrl get used-page-cnt egress-queue port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all )</code> | query egress (ports, qid) |
| 36 | <code>flowctrl get total-page-cnt</code> | query configuration |
| 37 | <code>flowctrl get used-page-cnt ( total &#124; public &#124; public-off &#124; public-jumbo )</code> | query configuration |
| 38 | <code>flowctrl get used-page-cnt packet ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 39 | <code>flowctrl get used-page-cnt pon queue-id ( &lt;MASK_LIST:qid&gt; &#124; all )</code> | query queue (qid) |
| 40 | <code>flowctrl set max-page-clear pon queue-id &lt;UINT:qid&gt;</code> | set queue (qid) |
| 41 | <code>flowctrl set prefetch threshold &lt;UINT:threshold&gt;</code> | set configuration (threshold) |
| 42 | <code>flowctrl get prefetch threshold</code> | query configuration |
| 43 | <code>flowctrl set jumbo state ( enable &#124; disable )</code> | set configuration (on/off) |
| 44 | <code>flowctrl get jumbo state</code> | query configuration |
| 45 | <code>flowctrl set jumbo size ( 3k &#124; 4k &#124; 6k &#124; max )</code> | set configuration |
| 46 | <code>flowctrl get jumbo size</code> | query configuration |
| 47 | <code>flowctrl set ingress jumbo-global ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold &lt;UINT:threshold&gt;</code> | set ingress (threshold) |
| 48 | <code>flowctrl get ingress jumbo-global ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold</code> | query ingress |
| 49 | <code>flowctrl set ingress jumbo-port ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold &lt;UINT:threshold&gt;</code> | set ingress (threshold) |
| 50 | <code>flowctrl get ingress jumbo-port ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold</code> | query ingress |
| 51 | <code>flowctrl set low-queue threshold &lt;UINT:threshold&gt;</code> | set configuration (threshold) |
| 52 | <code>flowctrl get low-queue threshold</code> | query configuration |
| 53 | <code>flowctrl set egress system ( flowctrl-threshold &#124; drop-threshold ) ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold &lt;UINT:threshold&gt;</code> | set flow control (threshold) |
| 54 | <code>flowctrl get egress system ( flowctrl-threshold &#124; drop-threshold ) ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold</code> | query flow control |
| 55 | <code>flowctrl set egress queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) threshold &lt;UINT:threshold&gt;</code> | set egress (qid, threshold) |
| 56 | <code>flowctrl get egress queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) threshold</code> | query egress (qid) |
| 57 | <code>flowctrl set egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) threshold &lt;UINT:threshold&gt;</code> | set egress (ports, threshold) |
| 58 | <code>flowctrl get egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) threshold</code> | query egress (ports) |
| 59 | <code>flowctrl set egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) queue-drop state ( enable &#124; disable )</code> | set egress (on/off) (ports, qid) |
| 60 | <code>flowctrl get egress port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) queue-drop state</code> | query egress (ports, qid) |
| 61 | <code>flowctrl set egress port-gap-threshold &lt;UINT:threshold&gt;</code> | set egress (threshold) |
| 62 | <code>flowctrl get egress port-gap-threshold</code> | query egress |
| 63 | <code>flowctrl set egress queue-gap-threshold &lt;UINT:threshold&gt;</code> | set egress (threshold) |
| 64 | <code>flowctrl get egress queue-gap-threshold</code> | query egress |
| 65 | <code>flowctrl set high-queue port ( &lt;PORT_LIST:port&gt; &#124; all ) queue-mask ( &lt;PORT_LIST:queue&gt; &#124; all )</code> | set port (port, queue) |
| 66 | <code>flowctrl get high-queue port ( &lt;PORT_LIST:port&gt; &#124; all )</code> | query port (port) |
| 67 | <code>flowctrl set patch ( gpon-35m &#124; fiber-35m &#124; 20m )</code> | set PON |
| 68 | <code>flowctrl set pon max-page-cnt latch ( enable &#124; disable )</code> | set PON (on/off) |
| 69 | <code>flowctrl get pon max-page-cnt latch</code> | query PON |
| 70 | <code>flowctrl set ingress pon egress-drop queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) threshold-index &lt;UINT:index&gt;</code> | set ingress (qid, index) |
| 71 | <code>flowctrl get ingress pon egress-drop queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) threshold-index</code> | query ingress (qid) |
| 72 | <code>flowctrl set ingress pon egress-drop queue-threshold-index ( &lt;MASK_LIST:index&gt; &#124; all ) threshold &lt;UINT:threshold&gt;</code> | set ingress (index, threshold) |
| 73 | <code>flowctrl get ingress pon egress-drop queue-threshold-index ( &lt;MASK_LIST:idx&gt; &#124; all ) threshold</code> | query ingress (idx) |
| 74 | <code>flowctrl set ingress pon egress-drop queue-gap threshold &lt;UINT:threshold&gt;</code> | set ingress (threshold) |
| 75 | <code>flowctrl get ingress pon egress-drop queue-gap threshold</code> | query ingress |
| 76 | <code>flowctrl set ingress pon egress-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) drop ( enable &#124; disable )</code> | set ingress (on/off) (ports, qid) |
| 77 | <code>flowctrl get ingress pon egress-drop port ( &lt;PORT_LIST:ports&gt; &#124; all ) queue-id ( &lt;MASK_LIST:qid&gt; &#124; all ) drop</code> | query ingress (ports, qid) |
| 78 | <code>flowctrl set egress-drop port ( &lt;PORT_LIST:port&gt; &#124; all ) state ( enable &#124; disable )</code> | set egress (on/off) (port) |
| 79 | <code>flowctrl set egress-drop ( broadcast &#124; multicast &#124; unknown-unicast ) ( select &#124; not )</code> | set egress |
| 80 | <code>flowctrl dump egress-drop</code> | dump egress |
| 81 | <code>flowctrl set ingress port ( &lt;PORT_LIST:port&gt; &#124; all ) back-pressure state ( enable &#124; disable )</code> | set back pressure (on/off) (port) |
| 82 | <code>flowctrl get ingress port ( &lt;PORT_LIST:port&gt; &#124; all ) back-pressure state</code> | query back pressure (port) |
| 83 | <code>flowctrl set ingress extra-reserve threshold &lt;UINT:threshold&gt;</code> | set ingress (threshold) |
| 84 | <code>flowctrl get ingress extra-reserve threshold</code> | query ingress |
| 85 | <code>flowctrl set change-duplex-ctrl state ( enable &#124; disable )</code> | set duplex change (on/off) |
| 86 | <code>flowctrl get change-duplex-ctrl state</code> | query duplex change |
| 87 | <code>flowctrl set ingress swpbo system ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold &lt;UINT:threshold&gt;</code> | set ingress (threshold) |
| 88 | <code>flowctrl get ingress swpbo system ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold</code> | query ingress |
| 89 | <code>flowctrl set ingress swpbo port ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold &lt;UINT:threshold&gt;</code> | set ingress (threshold) |
| 90 | <code>flowctrl get ingress swpbo port ( high-off &#124; high-on &#124; low-off &#124; low-on ) threshold</code> | query ingress |
| 91 | <code>flowctrl set ingress egress-drop swpbo threshold &lt;UINT:threshold&gt;</code> | set ingress (threshold) |
| 92 | <code>flowctrl get ingress egress-drop swpbo threshold</code> | query ingress |
| 93 | <code>flowctrl set ingress port ( &lt;PORT_LIST:port&gt; &#124; all ) fc-drop-ctrl state ( enable &#124; disable )</code> | set ingress (on/off) (port) |
| 94 | <code>flowctrl get ingress port ( &lt;PORT_LIST:port&gt; &#124; all ) fc-drop-ctrl state</code> | query ingress (port) |

## storm_control（11 条）

Storm control: rate limits and actions for broadcast/multicast/unknown unicast.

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

Port mirroring: copy ingress/egress traffic of ports to a monitor port.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>mirror init</code> | init configuration |
| 2 | <code>mirror dump</code> | dump configuration |
| 3 | <code>mirror set egress-mode ( all-pkt &#124; mirrored-only )</code> | set egress |
| 4 | <code>mirror get egress-mode</code> | query egress |
| 5 | <code>mirror set mirroring-port &lt;UINT:port&gt; mirrored-port ( &lt;PORT_LIST:ports&gt; &#124; none ) { rx-mirror } { tx-mirror }</code> | set mirror (port, ports) |

示例：

```
mirror set state enable
mirror set source port 1 direction ingress
```

## stp（3 条）

Spanning tree: per-port STP state (forwarding/blocking).

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>stp init</code> | init configuration |
| 2 | <code>stp get stp-table instance &lt;UINT:instance&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query table (instance, ports) |
| 3 | <code>stp set stp-table instance &lt;UINT:instance&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( blocking &#124; disable &#124; forwarding &#124; learning )</code> | set table (instance, ports) |

示例：

```
stp set port 1 state forwarding
```

## trunk（15 条）

Trunking: member ports and load-balancing mode.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>trunk init</code> | init configuration |
| 2 | <code>trunk dump</code> | dump configuration |
| 3 | <code>trunk get distribute-algorithm</code> | query configuration |
| 4 | <code>trunk set distribute-algorithm { dst-ip } { dst-l4-port } { dst-mac } { src-ip } { src-l4-port } { src-mac } { src-port }</code> | set port |
| 5 | <code>trunk get queue-empty</code> | query configuration |
| 6 | <code>trunk get flow-control state</code> | query flow control |
| 7 | <code>trunk set flow-control state ( disable &#124; enable )</code> | set flow control |
| 8 | <code>trunk get hash-mapping hash-value all</code> | query configuration |
| 9 | <code>trunk set hash-mapping hash-value &lt;UINT:value&gt; port &lt;UINT:port&gt;</code> | set port (value, port) |
| 10 | <code>trunk set member-port ( &lt;PORT_LIST:ports&gt; &#124; none )</code> | set port (ports) |
| 11 | <code>trunk get member-port</code> | query port |
| 12 | <code>trunk set mode ( dumb &#124; normal )</code> | set mode |
| 13 | <code>trunk get mode</code> | query mode |
| 14 | <code>trunk get traffic-separation flooding state</code> | query configuration |
| 15 | <code>trunk set traffic-separation flooding state ( disable &#124; enable )</code> | set configuration |

示例：

```
trunk set port 2,3,4 state enable
```

## igmp（18 条）

IGMP/MLD snooping: membership, fast leave, query parameters.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>igmp get ip-mcast-lookup-mode</code> | query IP multicast entry |
| 2 | <code>igmp set ip-mcast-lookup-mode ( dip-and-sip &#124; dip-only )</code> | set IP multicast entry |
| 3 | <code>igmp set ( igmpv1 &#124; igmpv2 &#124; igmpv3 &#124; mldv1 &#124; mldv2 ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) action ( drop &#124; forward &#124; trap-to-cpu )</code> | set action (ports) |
| 4 | <code>igmp get ( igmpv1 &#124; igmpv2 &#124; igmpv3 &#124; mldv1 &#124; mldv2 ) port ( &lt;PORT_LIST:ports&gt; &#124; all ) action</code> | query action (ports) |
| 5 | <code>igmp set ip-mcast-table index &lt;UINT:index&gt; group-ip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set IP multicast entry (index, dip, ports) |
| 6 | <code>igmp get ip-mcast-table index &lt;UINT:index&gt;</code> | query IP multicast entry (index) |
| 7 | <code>igmp set ip-mcast-table group-ip &lt;IPV4ADDR:dip&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set IP multicast entry (dip, ports) |
| 8 | <code>igmp set ip-mcast-table group-ip &lt;IPV4ADDR:dip&gt; ext-port-idx &lt;UINT:index&gt;</code> | set IP multicast entry (dip, index) |
| 9 | <code>igmp get ip-mcast-table group-ip &lt;IPV4ADDR:dip&gt;</code> | query IP multicast entry (dip) |
| 10 | <code>igmp del ip-mcast-table group-ip &lt;IPV4ADDR:dip&gt;</code> | delete IP multicast entry (dip) |
| 11 | <code>igmp set ip-mcast-sip-table index &lt;UINT:index&gt; sip &lt;IPV4ADDR:dip&gt;</code> | set IP multicast entry (index, dip) |
| 12 | <code>igmp get ip-mcast-sip-table index &lt;UINT:index&gt;</code> | query IP multicast entry (index) |
| 13 | <code>igmp set igmp-mld ( vlan-leaky &#124; isolation-leaky ) state ( disable &#124; enable )</code> | set port isolation |
| 14 | <code>igmp get igmp-mld ( vlan-leaky &#124; isolation-leaky ) state</code> | query port isolation |
| 15 | <code>igmp set igmp-mld checksum-error action ( drop &#124; trap-to-cpu &#124; forward )</code> | set action |
| 16 | <code>igmp get igmp-mld checksum-error action</code> | query action |
| 17 | <code>igmp set igmp-mld priority &lt;UINT:priority&gt;</code> | set IGMP (priority) |
| 18 | <code>igmp get igmp-mld priority</code> | query IGMP |

## dot1x（16 条）

802.1X: port authentication state and guest VLAN.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>dot1x init</code> | init configuration |
| 2 | <code>dot1x get guest-vlan</code> | query VLAN |
| 3 | <code>dot1x set guest-vlan to-auth-da ( allow &#124; disallow )</code> | set authentication |
| 4 | <code>dot1x set guest-vlan vid &lt;UINT:vid&gt;</code> | set VLAN (vid) |
| 5 | <code>dot1x get mac-based direction</code> | query configuration |
| 6 | <code>dot1x set mac-based direction ( both &#124; in )</code> | set configuration |
| 7 | <code>dot1x get mac-based port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query port (ports) |
| 8 | <code>dot1x set mac-based port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set port (ports) |
| 9 | <code>dot1x get port-based port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 10 | <code>dot1x set port-based port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set port (ports) |
| 11 | <code>dot1x set port-based port ( &lt;PORT_LIST:ports&gt; &#124; all ) ( auth &#124; unauth )</code> | set authentication (ports) |
| 12 | <code>dot1x set port-based port ( &lt;PORT_LIST:ports&gt; &#124; all ) direction ( both &#124; in )</code> | set port (ports) |
| 13 | <code>dot1x get trap-priority</code> | query trap priority |
| 14 | <code>dot1x set trap-priority &lt;UINT:priority&gt;</code> | set trap priority (priority) |
| 15 | <code>dot1x set unauth-packet port ( &lt;PORT_LIST:ports&gt; &#124; all ) action ( drop &#124; guest-vlan &#124; trap-to-cpu )</code> | set action (ports) |
| 16 | <code>dot1x get unauth-packet port ( &lt;PORT_LIST:ports&gt; &#124; all ) action</code> | query action (ports) |

## sec（13 条）

Security: MAC limits, port security, illegal frame handling.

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

RLDP: loop detection and per-port action.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>rldp init</code> | init configuration |
| 2 | <code>rldp set state ( disable &#124; enable )</code> | set configuration |
| 3 | <code>rldp get state</code> | query configuration |
| 4 | <code>rldp set bypass-flow-control state ( disable &#124; enable )</code> | set flow control |
| 5 | <code>rldp get bypass-flow-control state</code> | query flow control |
| 6 | <code>rldp set mode ( sa-moving &#124; periodic )</code> | set mode |
| 7 | <code>rldp get mode</code> | query mode |
| 8 | <code>rldp set magic &lt;MACADDR:mac&gt;</code> | set configuration (mac) |
| 9 | <code>rldp get magic</code> | query configuration |
| 10 | <code>rldp get identifier</code> | query configuration |
| 11 | <code>rldp set compare-type ( magic-and-identifier &#124; magic-only )</code> | set configuration |
| 12 | <code>rldp get compare-type</code> | query configuration |
| 13 | <code>rldp set handle ( hardware &#124; software )</code> | set configuration |
| 14 | <code>rldp get handle</code> | query configuration |
| 15 | <code>rldp set re-generate-identifier</code> | set configuration |
| 16 | <code>rldp set ( check &#124; loop ) period &lt;UINT:time&gt;</code> | set time (time) |
| 17 | <code>rldp get ( check &#124; loop ) period</code> | query configuration |
| 18 | <code>rldp set ( check &#124; loop ) number &lt;UINT:count&gt;</code> | set configuration (count) |
| 19 | <code>rldp get ( check &#124; loop ) number</code> | query configuration |
| 20 | <code>rldp set port ( &lt;PORT_LIST:port&gt; &#124; all ) state ( disable &#124; enable )</code> | set port (port) |
| 21 | <code>rldp get port ( &lt;PORT_LIST:port&gt; &#124; all ) state</code> | query port (port) |
| 22 | <code>rldp clear port ( &lt;PORT_LIST:port&gt; &#124; all ) status ( entering &#124; leaving &#124; all )</code> | clear port (port) |
| 23 | <code>rldp get port ( &lt;PORT_LIST:port&gt; &#124; all ) status</code> | query port (port) |
| 24 | <code>rldp set port ( &lt;PORT_LIST:port&gt; &#124; all ) control-state ( none-looping &#124; looping )</code> | set port (port) |
| 25 | <code>rldp get port ( &lt;PORT_LIST:port&gt; &#124; all ) control-state</code> | query port (port) |
| 26 | <code>rldp get port ( &lt;PORT_LIST:port&gt; &#124; all ) looped-port-id</code> | query port (port) |
| 27 | <code>rlpp set trap state ( disable &#124; enable )</code> | 执行 rlpp set trap state ( disable | enable ) |
| 28 | <code>rlpp get trap state</code> | 执行 rlpp get trap state |

## auto_fallback（19 条）

Auto fallback: downshift or reset a port when error counters exceed thresholds.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>auto-fallback get ignore-timeout state</code> | query time |
| 2 | <code>auto-fallback set ignore-timeout state ( disable &#124; enable )</code> | set time |
| 3 | <code>auto-fallback set error-count ( 1 &#124; 2 &#124; 4 &#124; 8 &#124; 16 &#124; 32 &#124; 64 &#124; 128 )</code> | set error count |
| 4 | <code>auto-fallback get error-count</code> | query error count |
| 5 | <code>auto-fallback get monitor-count</code> | query monitor count |
| 6 | <code>auto-fallback set monitor-count ( 8K &#124; 16K &#124; 32K &#124; 64K &#124; 128K &#124; 256K &#124; 512K &#124; 1M )</code> | set monitor count |
| 7 | <code>auto-fallback get port &lt;PORT_LIST:ports&gt; error-counter</code> | query error count (ports) |
| 8 | <code>auto-fallback get port &lt;PORT_LIST:ports&gt; monitor-counter</code> | query monitor count (ports) |
| 9 | <code>auto-fallback get port &lt;PORT_LIST:ports&gt; restore</code> | query port (ports) |
| 10 | <code>auto-fallback get port &lt;PORT_LIST:ports&gt; valid-flow</code> | query valid flow (ports) |
| 11 | <code>auto-fallback get port &lt;PORT_LIST:ports&gt; state</code> | query port (ports) |
| 12 | <code>auto-fallback get port &lt;PORT_LIST:ports&gt; current-power-level</code> | query current power level (ports) |
| 13 | <code>auto-fallback set port &lt;PORT_LIST:ports&gt; state ( disable &#124; enable )</code> | set port (ports) |
| 14 | <code>auto-fallback set reduce-power-level state ( disable &#124; enable )</code> | set reduce power level |
| 15 | <code>auto-fallback get reduce-power-level state</code> | query reduce power level |
| 16 | <code>auto-fallback set timer state ( disable &#124; enable )</code> | set time |
| 17 | <code>auto-fallback get timer state</code> | query time |
| 18 | <code>auto-fallback set timer &lt;UINT:timer&gt;</code> | set time (timer) |
| 19 | <code>auto-fallback get timer</code> | query time |

## counter（33 条）

MIB counters: per-port RMON/IF-MIB counters, reset and count mode.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>mib init</code> | init configuration |
| 2 | <code>mib dump counter dot1dTpLearnedEntryDiscards</code> | dump configuration |
| 3 | <code>mib dump counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo )</code> | dump port (ports) |
| 4 | <code>mib dump counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo ) ( dot1dTpPortInDiscards &#124; dot3ControlInUnknownOpcodes &#124; dot3InPauseFrames &#124; dot3OutPauseFrames &#124; dot3StatsDeferredTransmissions &#124; dot3StatsExcessiveCollisions &#124; dot3StatsLateCollisions &#124; dot3StatsMultipleCollisionFrames &#124; dot3StatsSingleCollisionFrames &#124; dot3StatsSymbolErrors )</code> | dump port (ports) |
| 5 | <code>mib dump counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo ) ( etherStatsCRCAlignErrors &#124; etherStatsCollisions &#124; etherStatsDropEvents &#124; etherStatsFragments &#124; etherStatsJabbers )</code> | dump port (ports) |
| 6 | <code>mib dump counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo ) ( etherStatsPkts64Octets &#124; etherStatsPkts65to127Octets &#124; etherStatsPkts128to255Octets &#124; etherStatsPkts256to511Octets &#124; etherStatsPkts512to1023Octets &#124; etherStatsPkts1024to1518Octets &#124; etherStatsPkts1519toMaxOctets &#124; etherStatsOversizePkts &#124; etherStatsUndersizePkts &#124; etherStatsUndersizeDropPkts ) ( rx &#124; tx )</code> | dump port (ports) |
| 7 | <code>mib dump counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo ) ( etherStatsTxBroadcastPkts &#124; etherStatsTxMulticastPkts &#124; inOamPduPkts &#124; outOamPduPkts )</code> | dump port (ports) |
| 8 | <code>mib dump counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo ) ( ifInOctets &#124; ifInUcastPkts &#124; ifInMulticastPkts &#124; ifInBroadcastPkts &#124; ifOutOctets &#124; ifOutUcastPkts &#124; ifOutMulticastPkts &#124; ifOutBroadcastPkts &#124; ifOutDiscards )</code> | dump port (ports) |
| 9 | <code>mib dump counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo ) nonZero</code> | dump port (ports) |
| 10 | <code>mib get count-mode</code> | query count mode |
| 11 | <code>mib set count-mode by-timer latch-time &lt;UINT:timer&gt;</code> | set count mode (timer) |
| 12 | <code>mib set count-mode freerun</code> | set count mode |
| 13 | <code>mib get ctag-length ( rx-counter &#124; tx-counter )</code> | query C-Tag length |
| 14 | <code>mib set ctag-length ( rx-counter &#124; tx-counter ) ( exclude &#124; include )</code> | set C-Tag length |
| 15 | <code>mib get reset-value</code> | query reset value |
| 16 | <code>mib set reset-value ( 0 &#124; 1 )</code> | set reset value |
| 17 | <code>mib get sync-mode</code> | query sync mode |
| 18 | <code>mib set sync-mode ( freerun &#124; stop )</code> | set sync mode |
| 19 | <code>mib get packet-debug-reason port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query packet debug reason (ports) |
| 20 | <code>mib reset counter global</code> | reset configuration |
| 21 | <code>mib reset counter port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; swpbo )</code> | reset port (ports) |
| 22 | <code>mib dump statistic index &lt;UINT:index&gt;</code> | dump statistic (index) |
| 23 | <code>mib reset statistic index &lt;UINT:index&gt;</code> | reset statistic (index) |
| 24 | <code>mib set statistic mode index &lt;UINT:index&gt; ( bits-32 &#124; bits-64 )</code> | set statistic (index) |
| 25 | <code>mib get statistic mode index &lt;UINT:index&gt;</code> | query statistic (index) |
| 26 | <code>mib get statistic type index &lt;UINT:index&gt;</code> | query statistic (index) |
| 27 | <code>mib set statistic type index &lt;UINT:index&gt; ( byte-count &#124; packet-count )</code> | set statistic (index) |
| 28 | <code>mib dump host index &lt;UINT:index&gt;</code> | dump configuration (index) |
| 29 | <code>mib reset host index &lt;UINT:index&gt;</code> | reset configuration (index) |
| 30 | <code>mib get host entry &lt;UINT:index&gt; state</code> | query entry (index) |
| 31 | <code>mib set host entry &lt;UINT:index&gt; state ( disable &#124; enable )</code> | set entry (index) |
| 32 | <code>mib get host entry &lt;UINT:index&gt; mac-address</code> | query MAC address (index) |
| 33 | <code>mib set host entry &lt;UINT:index&gt; mac-address &lt;MACADDR:mac&gt;</code> | set MAC address (index, mac) |

示例：

```
mib dump counter port 1
mib reset counter port 1
```

## cpu（13 条）

CPU port: aware ports, CPU tag format, trap tagging.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>cpu init</code> | init configuration |
| 2 | <code>cpu set aware-port ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set aware port (ports) |
| 3 | <code>cpu get aware-port</code> | query aware port |
| 4 | <code>cpu set tag-format ( apollo &#124; normal )</code> | set tag format |
| 5 | <code>cpu get tag-format</code> | query tag format |
| 6 | <code>cpu set trap-insert-tag state ( disable &#124; enable )</code> | set trap insert tag |
| 7 | <code>cpu get trap-insert-tag state</code> | query trap insert tag |
| 8 | <code>cpu set tag-aware state ( disable &#124; enable )</code> | set tag aware |
| 9 | <code>cpu get tag-aware state</code> | query tag aware |
| 10 | <code>cpu set trap-insert-tag port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set trap insert tag (ports) |
| 11 | <code>cpu get trap-insert-tag port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query trap insert tag (ports) |
| 12 | <code>cpu set tag-aware port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set tag aware (ports) |
| 13 | <code>cpu get tag-aware port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query tag aware (ports) |

示例：

```
cpu get aware-port
cpu set tag-format apollo
```

## trap（19 条）

Traps to CPU: per-protocol trap enable and priority.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>trap init</code> | init configuration |
| 2 | <code>trap set ( cdp &#124; csstp ) action ( drop &#124; forward &#124; forward-exclude-cpu &#124; trap-to-cpu )</code> | set action |
| 3 | <code>trap get ( cdp &#124; csstp ) action</code> | query action |
| 4 | <code>trap set uni-trap-priority state ( disable &#124; enable )</code> | set trap priority |
| 5 | <code>trap get uni-trap-priority state</code> | query trap priority |
| 6 | <code>trap set uni-trap-priority priority &lt;UINT:priority&gt;</code> | set trap priority (priority) |
| 7 | <code>trap get uni-trap-priority priority</code> | query trap priority |
| 8 | <code>trap set hash select ( spa &#124; smac &#124; dmac &#124; sip &#124; dip &#124; sport &#124; dport ) state ( disable &#124; enable )</code> | set port |
| 9 | <code>trap get hash select ( spa &#124; smac &#124; dmac &#124; sip &#124; dip &#124; sport &#124; dport ) state</code> | query port |
| 10 | <code>trap dump hash select</code> | dump configuration |
| 11 | <code>trap set hash result &lt;UINT:value&gt; port &lt;UINT:port&gt;</code> | set port (value, port) |
| 12 | <code>trap get hash result &lt;UINT:value&gt; port</code> | query port (value) |
| 13 | <code>trap dump hash result</code> | dump configuration |
| 14 | <code>trap set hash state ( disable &#124; enable )</code> | set configuration |
| 15 | <code>trap get hash state</code> | query configuration |
| 16 | <code>trap set hash inic state ( disable &#124; enable )</code> | set configuration |
| 17 | <code>trap get hash inic state</code> | query configuration |
| 18 | <code>trap set hash inic select &lt;UINT:value&gt;</code> | set configuration (value) |
| 19 | <code>trap get hash inic select</code> | query configuration |

## led（20 条）

LED: per-port LED definition and blink mode.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>led init</code> | init configuration |
| 2 | <code>led set mode ( serial &#124; parallel )</code> | set mode |
| 3 | <code>led get mode</code> | query mode |
| 4 | <code>led set group &lt;UINT:index&gt; type utp-port &lt;UINT:port&gt;</code> | set port (index, port) |
| 5 | <code>led set group &lt;UINT:index&gt; type ( fiber &#124; pon &#124; usb0 &#124; usb1 &#124; sata &#124; fiber-0 &#124; fiber-1 &#124; none )</code> | set PON (index) |
| 6 | <code>led set group &lt;UINT:index&gt; source ( collision &#124; duplex &#124; tx-act &#124; rx-act &#124; force &#124; pon-link &#124; soc-link-act &#124; pon-alarm &#124; pon-warning ) state ( enable &#124; disable )</code> | set PON (on/off) (index) |
| 7 | <code>led set group &lt;UINT:index&gt; source speed ( 10M &#124; 100M &#124; 500M &#124; 1000M ) mode ( link &#124; act ) state ( enable &#124; disable )</code> | set mode (on/off) (index) |
| 8 | <code>led get group &lt;UINT:index&gt; config</code> | query configuration (index) |
| 9 | <code>led set group &lt;UINT:index&gt; force ( on &#124; off &#124; blinking &#124; blinking-g2 )</code> | set configuration (index) |
| 10 | <code>led get group &lt;UINT:index&gt; force</code> | query configuration (index) |
| 11 | <code>led set group &lt;UINT:index&gt; parallel-state ( enable &#124; disable )</code> | set configuration (on/off) (index) |
| 12 | <code>led get group &lt;UINT:index&gt; parallel-state</code> | query configuration (index) |
| 13 | <code>led get blinking</code> | query configuration |
| 14 | <code>led set blinking ( port &#124; force &#124; usb &#124; sata &#124; force-g2 ) rate ( blink-32 &#124; blink-48 &#124; blink-64 &#124; blink-96 &#124; blink-128 &#124; blink-256 &#124; blink-512 &#124; blink-1024 )</code> | set port |
| 15 | <code>led set serial ( active-high &#124; active-low )</code> | set configuration |
| 16 | <code>led get serial</code> | query configuration |
| 17 | <code>led set pon ( alarm &#124; warning ) state ( enable &#124; disable )</code> | set PON (on/off) |
| 18 | <code>led get pon ( alarm &#124; warning ) state</code> | query PON |
| 19 | <code>led set group &lt;UINT:index&gt; parallel ( active-high &#124; active-low )</code> | set configuration (index) |
| 20 | <code>led get group &lt;UINT:index&gt; parallel</code> | query configuration (index) |

## intr（12 条）

Interrupts: inspect and enable switch interrupt sources.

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

I2C: access external devices (EEPROM, optical module).

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>i2c init port &lt;UINT:port&gt;</code> | init port (port) |
| 2 | <code>i2c set state port &lt;UINT:port&gt; ( enable &#124; disable )</code> | set port (on/off) (port) |
| 3 | <code>i2c get state port &lt;UINT:port&gt;</code> | query port (port) |
| 4 | <code>i2c set width port &lt;UINT:port&gt; ( 8-bit &#124; 16-bit &#124; 24-bit &#124; 32-bit )</code> | set port (port) |
| 5 | <code>i2c get width port &lt;UINT:port&gt;</code> | query port (port) |
| 6 | <code>i2c set port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt; reg &lt;UINT:register&gt; data &lt;UINT:data&gt;</code> | set port (port, dev_id, register) |
| 7 | <code>i2c set port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt; reg &lt;UINT:register&gt; write-buffer count &lt;UINT:count&gt;</code> | set port (port, dev_id, register) |
| 8 | <code>i2c set write-buffer pos &lt;UINT:pos&gt; data &lt;STRING:data&gt;</code> | set configuration (pos, data) |
| 9 | <code>i2c clear write-buffer</code> | clear configuration |
| 10 | <code>i2c show write-buffer</code> | show configuration |
| 11 | <code>i2c get port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt; reg &lt;UINT:register&gt;</code> | query port (port, dev_id, register) |
| 12 | <code>i2c get port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt; reg &lt;UINT:register&gt; count &lt;UINT:count&gt;</code> | query port (port, dev_id, register) |
| 13 | <code>i2c get port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt;</code> | query port (port, dev_id) |
| 14 | <code>i2c get port &lt;UINT:port&gt; dev &lt;UINT:dev_id&gt; count &lt;UINT:count&gt;</code> | query port (port, dev_id, count) |
| 15 | <code>i2c set clock port &lt;UINT:port&gt; &lt;UINT:khz&gt;</code> | set port (port, khz) |
| 16 | <code>i2c get clock port &lt;UINT:port&gt;</code> | query port (port) |
| 17 | <code>i2c set eeprom-mirror dev &lt;UINT:dev_id&gt; addr-width ( 8-bit &#124; 16-bit &#124; 24-bit &#124; 32-bit ) addr-ext-mode ( mode0 &#124; mode1 &#124; mode2 &#124; mode3 )</code> | set mode (dev_id) |
| 18 | <code>i2c get eeprom-mirror</code> | query mirror |
| 19 | <code>i2c set eeprom-mirror-reg &lt;UINT:register&gt; data &lt;UINT:data&gt;</code> | set mirror (register, data) |
| 20 | <code>i2c get eeprom-mirror-reg &lt;UINT:register&gt;</code> | query mirror (register) |
| 21 | <code>i2c set data-width port &lt;UINT:port&gt; ( 8-bit &#124; 16-bit &#124; 24-bit &#124; 32-bit )</code> | set port (port) |
| 22 | <code>i2c get data-width port &lt;UINT:port&gt;</code> | query port (port) |
| 23 | <code>i2c set addr-width port &lt;UINT:port&gt; ( 8-bit &#124; 16-bit &#124; 24-bit &#124; 32-bit )</code> | set port (port) |
| 24 | <code>i2c get addr-width port &lt;UINT:port&gt;</code> | query port (port) |

## time（27 条）

Time: chip clock and timestamp access.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>time init</code> | init configuration |
| 2 | <code>time get ptp ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query port (ports) |
| 3 | <code>time set ptp ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( enable &#124; disable )</code> | set port (on/off) (ports) |
| 4 | <code>time get cur-time</code> | query time |
| 5 | <code>time latch cur-time</code> | 执行 time latch cur-time |
| 6 | <code>time get ref-time</code> | query time |
| 7 | <code>time set ref-time ( increase &#124; decrease ) &lt;UINT64:second&gt; &lt;UINT:nanosecond&gt;</code> | set security (second, nanosecond) |
| 8 | <code>time get frequency</code> | query configuration |
| 9 | <code>time set frequency &lt;UINT:frequency&gt;</code> | set configuration (frequency) |
| 10 | <code>time get ptp ( &lt;PORT_LIST:ports&gt; &#124; all ) transparent state</code> | query port (ports) |
| 11 | <code>time set ptp ( &lt;PORT_LIST:ports&gt; &#124; all ) transparent state ( enable &#124; disable )</code> | set port (on/off) (ports) |
| 12 | <code>time set ingress type ( sync &#124; delay-req &#124; pdelay-req &#124; pdelay-resp &#124; follow-up &#124; delay-resp &#124; pdelay-resp-follow-up &#124; announce-signaling &#124; sync-one-step &#124; pdelay-req-one-step ) action ( nop &#124; trap-to-cpu &#124; forward-to-trans &#124; forward-to-trans-and-mirror-to-cpu )</code> | set action |
| 13 | <code>time get ingress type ( sync &#124; delay-req &#124; pdelay-req &#124; pdelay-resp &#124; follow-up &#124; delay-resp &#124; pdelay-resp-follow-up &#124; announce-signaling &#124; sync-one-step &#124; pdelay-req-one-step ) action</code> | query action |
| 14 | <code>time set egress type ( sync &#124; delay-req &#124; pdelay-req &#124; pdelay-resp &#124; follow-up &#124; delay-resp &#124; pdelay-resp-follow-up &#124; announce-signaling &#124; sync-one-step &#124; pdelay-req-one-step ) action ( nop &#124; latch-time &#124; latch-time-and-mirror-to-cpu &#124; modify-correction )</code> | set action |
| 15 | <code>time get egress type ( sync &#124; delay-req &#124; pdelay-req &#124; pdelay-resp &#124; follow-up &#124; delay-resp &#124; pdelay-resp-follow-up &#124; announce-signaling &#124; sync-one-step &#124; pdelay-req-one-step ) action</code> | query action |
| 16 | <code>time get mean-path-delay</code> | query configuration |
| 17 | <code>time set mean-path-delay &lt;UINT:nanosecond&gt;</code> | set security (nanosecond) |
| 18 | <code>time get rxtime</code> | query time |
| 19 | <code>time set rxtime &lt;UINT64:second&gt; &lt;UINT:nanosecond&gt;</code> | set security (second, nanosecond) |
| 20 | <code>time get ptp ( &lt;PORT_LIST:ports&gt; &#124; all ) tx-indicator</code> | query port (ports) |
| 21 | <code>time get tod state</code> | query configuration |
| 22 | <code>time set pps state ( disable &#124; enable )</code> | set configuration |
| 23 | <code>time get pps state</code> | query configuration |
| 24 | <code>time set pps mode ( pon &#124; ptp )</code> | set mode |
| 25 | <code>time get pps mode</code> | query mode |
| 26 | <code>time set ponmode ( gpon &#124; epon ) startpoint &lt;UINT:cnt&gt; pon-tod-time &lt;UINT64:second&gt; &lt;UINT:nanosecond&gt; state ( disable &#124; enable )</code> | set mode (cnt, second, nanosecond) |
| 27 | <code>time get free-time</code> | query time |

## debug（275 条）

Debug plane: logs, direct register/memory/PHY access, HSB/HSD/FB headers, packet RX/TX, GPIO, Europa.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>debug batch a &lt;UINT:loop&gt;</code> | batch configuration (loop) |
| 2 | <code>debug batch A &lt;UINT:loop&gt;</code> | batch configuration (loop) |
| 3 | <code>debug batch w &lt;UINT:reg&gt; &lt;UINT:msb&gt; &lt;UINT:lsb&gt; &lt;HEX:data&gt;</code> | batch configuration (reg, msb, lsb) |
| 4 | <code>debug batch W &lt;UINT:reg&gt; &lt;UINT:msb&gt; &lt;UINT:lsb&gt; &lt;HEX:data&gt;</code> | batch configuration (reg, msb, lsb) |
| 5 | <code>debug batch r &lt;UINT:reg&gt; &lt;UINT:msb&gt; &lt;UINT:lsb&gt;</code> | batch configuration (reg, msb, lsb) |
| 6 | <code>debug batch R &lt;UINT:reg&gt; &lt;UINT:msb&gt; &lt;UINT:lsb&gt;</code> | batch configuration (reg, msb, lsb) |
| 7 | <code>debug batch phy &lt;UINT:phyid&gt;</code> | batch configuration (phyid) |
| 8 | <code>debug batch list</code> | batch configuration |
| 9 | <code>debug batch execute { debug }</code> | batch configuration |
| 10 | <code>debug dump ( hsa &#124; hsb ) snapshot</code> | dump HSB header |
| 11 | <code>debug dump ( fb &#124; hsa &#124; hsb &#124; hsd )</code> | dump HSB header |
| 12 | <code>debug dump hsd port &lt;UINT:port&gt;</code> | dump HSD header (port) |
| 13 | <code>debug dump hsd latest</code> | dump HSD header |
| 14 | <code>debug get log</code> | query log |
| 15 | <code>debug set log state ( disable &#124; enable )</code> | set log |
| 16 | <code>debug set log level &lt;UINT:value&gt;</code> | set log (value) |
| 17 | <code>debug set log level-mask &lt;UINT:bitmask&gt;</code> | set log (bitmask) |
| 18 | <code>debug set log level-type ( level &#124; level-mask )</code> | set log |
| 19 | <code>debug set log format ( normal &#124; detail )</code> | set log |
| 20 | <code>debug set log module &lt;UINT64:bitmask&gt;</code> | set log (bitmask) |
| 21 | <code>debug set memory &lt;UINT:address&gt; &lt;UINT:value&gt;</code> | set memory (address, value) |
| 22 | <code>debug get memory &lt;UINT:address&gt; { &lt;UINT:words&gt; }</code> | query memory (address, words) |
| 23 | <code>debug set soc-memory &lt;UINT:address&gt; &lt;UINT:value&gt;</code> | set memory (address, value) |
| 24 | <code>debug get soc-memory &lt;UINT:address&gt; { &lt;UINT:words&gt; }</code> | query memory (address, words) |
| 25 | <code>debug set pon-nic &lt;UINT:address&gt; &lt;UINT:value&gt;</code> | set PON NIC (address, value) |
| 26 | <code>debug get pon-nic &lt;UINT:address&gt; { &lt;UINT:words&gt; }</code> | query PON NIC (address, words) |
| 27 | <code>debug get table &lt;UINT:table_idx&gt; &lt;UINT:address&gt;</code> | query table (table_idx, address) |
| 28 | <code>debug rtk-init</code> | 执行 debug rtk-init |
| 29 | <code>debug fpga-init</code> | 执行 debug fpga-init |
| 30 | <code>debug set phy &lt;UINT:phy_id&gt; &lt;UINT:reg_address&gt; &lt;UINT:value&gt;</code> | set configuration (phy_id, reg_address, value) |
| 31 | <code>debug get phy &lt;UINT:phy_id&gt; &lt;UINT:reg_address&gt;</code> | query configuration (phy_id, reg_address) |
| 32 | <code>debug set register dump ( enable &#124; disable )</code> | set register (on/off) |
| 33 | <code>debug get version { detail }</code> | query version |
| 34 | <code>debug register-rw-test register &lt;UINT:address&gt; data &lt;UINT:value&gt; count &lt;UINT:count&gt;</code> | 执行 debug register-rw-test register <UINT:address> data <UINT:value> count <UINT:count> |
| 35 | <code>debug set ( dbgo_wrap_gphy &#124; dbgo_sys_gen &#124; dbgo_ctrlckt &#124; dbgo_misc &#124; dbg_rrcp_o &#124; dbg_rldp_o )</code> | set debug output |
| 36 | <code>debug set ( dbg_led_o &#124; dbg_rtct_o &#124; dbg_mib_o &#124; dbg_phy_sts_o &#124; dbg_intrpt_o &#124; dbg_afbk_o &#124; dbg_diag_o &#124; dbgo_hwpkt &#124; dbgo_efuse )</code> | set debug output |
| 37 | <code>debug set ( dbgo_wrap_sds &#124; dbgo_chip_clk_gen_0 &#124; dbgo_chip_clk_gen_1 &#124; dbgo_chip_clk_gen_2 &#124; dbgo_chip_rst_gen )</code> | set debug output |
| 38 | <code>debug set ( dbgo_chip_misc &#124; dbgo_cfgif &#124; dbgo_soc &#124; dbgo_ssc &#124; dbgo_pll_root &#124; dbgo_ponctrl &#124; dbgo_clkctrl )</code> | set debug output |
| 39 | <code>debug set ( dbgo_rstgen &#124; dbgo_clkgen &#124; dbgo_sw_lxslv &#124; PLLTOUT )</code> | set debug output |
| 40 | <code>debug set dbgo_regctrl</code> | set debug output |
| 41 | <code>debug set dbgo_regctrl ( dbgo_swarb &#124; dbgo_gphyarb &#124; dbgo_smimst &#124; dbgo_iicmst &#124; dbgo_iicmst_1 ) bits-3-0 &lt;UINT:bits_3_0&gt;</code> | set debug output (bits_3_0) |
| 42 | <code>debug set dbgo_fctrl</code> | set debug output |
| 43 | <code>debug set dbgo_fctrl ( dbgo_ingress &#124; dbgo_egress ) bits-3-0 &lt;UINT:bits_3_0&gt;</code> | set ingress (bits_3_0) |
| 44 | <code>debug set dbgo_swcore_cen</code> | set debug output |
| 45 | <code>debug set dbgo_swcore_cen ( dbgo_sel_sch &#124; dbgo_sel_outq &#124; dbgo_sel_mtr &#124; dbgo_sel_hsactrl &#124; dbgo_sel_inq &#124; dbgo_sel_out_drp ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | set debug output (bits_7_0) |
| 46 | <code>debug set dbgo_swcore_cen ( dbgo_sel_sch_pon &#124; dbg_dpm_o &#124; dbg_l2_o &#124; dbg_acl_o &#124; dbg_misc_o ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | set debug output (bits_7_0) |
| 47 | <code>debug set dbgo_mac</code> | set debug output |
| 48 | <code>debug set dbgo_mac ( p0_dbgo_tx &#124; p0_dbgo_rx &#124; p0_dbgo_eee ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | set debug output (bits_7_0) |
| 49 | <code>debug set dbgo_mac ( p1_dbgo_tx &#124; p1_dbgo_rx &#124; p1_dbgo_eee ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | set debug output (bits_7_0) |
| 50 | <code>debug set dbgo_mac ( p2_dbgo_tx &#124; p2_dbgo_rx &#124; p2_dbgo_eee ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | set debug output (bits_7_0) |
| 51 | <code>debug set dbgo_mac ( p3_dbgo_tx &#124; p3_dbgo_rx &#124; p3_dbgo_eee ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | set debug output (bits_7_0) |
| 52 | <code>debug set dbgo_mac ( p4_dbgo_tx &#124; p4_dbgo_rx &#124; p4_dbgo_eee ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | set debug output (bits_7_0) |
| 53 | <code>debug set dbgo_mac ( p5_dbgo_tx &#124; p5_dbgo_rx &#124; p5_dbgo_eee ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | set debug output (bits_7_0) |
| 54 | <code>debug set dbgo_mac ( p6_dbgo_tx &#124; p6_dbgo_rx &#124; p6_dbgo_eee ) bits-7-0 &lt;UINT:bits_7_0&gt;</code> | set debug output (bits_7_0) |
| 55 | <code>debug set ( dbgo_m1_0 &#124; dbgo_m1_1 &#124; dbgo_m1_2 &#124; dbgo_m1_3 &#124; dbgo_m1_4 )</code> | set debug output |
| 56 | <code>debug set hsb latch-mode ( all &#124; none &#124; first-drop &#124; first-pass &#124; first-trap &#124; drop &#124; trap &#124; acl &#124; reason )</code> | set HSB header |
| 57 | <code>debug set hsb source ( user-data &#124; mac-parser )</code> | set HSB header |
| 58 | <code>debug get hsb valid</code> | query HSB header |
| 59 | <code>debug set hsb user-data send-to-ale</code> | set HSB header |
| 60 | <code>debug show hsb user-data</code> | show HSB header |
| 61 | <code>debug clear hsb user-data</code> | clear HSB header |
| 62 | <code>debug set hsb user-data ( spa &#124; user-valid &#124; tos &#124; ip-type &#124; ether-type &#124; pkt-len &#124; l4-type ) &lt;UINT:data&gt;</code> | set HSB header (data) |
| 63 | <code>debug set hsb user-data ( stag &#124; ctag &#124; pon-idx &#124; len-of-nhs &#124; ip-pro-nh &#124; tc ) &lt;UINT:data&gt;</code> | set HSB header (data) |
| 64 | <code>debug set hsb user-data ( stag-if &#124; ctag-if &#124; igmp &#124; udp &#124; tcp &#124; llc &#124; pppoe )</code> | set C-Tag interface |
| 65 | <code>debug set hsb user-data ( snap &#124; oam &#124; ip-rsv-mc-addr &#124; cpu-tag &#124; nh-rg &#124; l3-chk-ok &#124; ttl-gt5 &#124; rlpp &#124; ip6 )</code> | set HSB header |
| 66 | <code>debug set hsb user-data ( l4-chk-ok &#124; ttl-gt1 &#124; rldp &#124; ptp &#124; ip4 )</code> | set HSB header |
| 67 | <code>debug set hsb cpu-tag ( txportmask &#124; priority &#124; sb &#124; extspa &#124; pppoeact &#124; pppoeidx &#124; pon-sid &#124; efid ) &lt;UINT:data&gt;</code> | set HSB header (data) |
| 68 | <code>debug set hsb cpu-tag ( psel &#124; dislrn &#124; prisel &#124; keep &#124; l3c &#124; l4c &#124; l2br &#124; l34keep &#124; vsel &#124; efiden )</code> | set HSB header |
| 69 | <code>debug set hsb user-data user-field &lt;UINT:index&gt; &lt;UINT:data&gt;</code> | set HSB header (index, data) |
| 70 | <code>debug set hsb user-data ( dmac &#124; smac ) &lt;MACADDR:mac&gt;</code> | set HSB header (mac) |
| 71 | <code>debug set hsb user-data ( sip &#124; dip ) &lt;IPV4ADDR:ip&gt;</code> | set HSB header (ip) |
| 72 | <code>debug set config</code> | set configuration |
| 73 | <code>debug get config</code> | query configuration |
| 74 | <code>debug set hsb user-data ( pppoe-session &#124; tpid ) &lt;UINT:data&gt;</code> | set HSB header (data) |
| 75 | <code>debug set hsb user-data ( sip6 &#124; dip6 ) &lt;IPV6ADDR:ip6&gt;</code> | set HSB header (ip6) |
| 76 | <code>debug set hsb egress port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | set egress (ports) |
| 77 | <code>debug set hsb ingress port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | set ingress (ports) |
| 78 | <code>debug set hsb ingress port pbo ( exclude &#124; include )</code> | set ingress |
| 79 | <code>debug set hsb reason &lt;UINT:reason&gt;</code> | set HSB header (reason) |
| 80 | <code>debug set fb egress port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | set egress (ports) |
| 81 | <code>debug set fb ingress port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | set ingress (ports) |
| 82 | <code>debug set fb reason &lt;UINT:reason&gt;</code> | set FB header (reason) |
| 83 | <code>debug set fb latch-mode ( all &#124; none &#124; first-drop &#124; first-pass &#124; first-trap &#124; reason )</code> | set FB header |
| 84 | <code>debug set hsd latch-mode ( all &#124; none &#124; first-pass &#124; reason )</code> | set HSD header |
| 85 | <code>debug set hsd egress port &lt;UINT:port&gt;</code> | set egress (port) |
| 86 | <code>debug set hsd ingress port &lt;UINT:port&gt;</code> | set ingress (port) |
| 87 | <code>debug set hsd reason &lt;UINT:reason&gt;</code> | set HSD header (reason) |
| 88 | <code>debug get hsd valid</code> | query HSD header |
| 89 | <code>debug set hsb invalid-ip-type ( forward &#124; trap-to-cpu )</code> | set HSB header |
| 90 | <code>debug get hsb invalid-ip-type</code> | query HSB header |
| 91 | <code>debug set hsb l2tp-udp-sport &lt;UINT:sport&gt;</code> | set HSB header (sport) |
| 92 | <code>debug get hsb l2tp-udp-sport</code> | query HSB header |
| 93 | <code>debug test &lt;UINT:index&gt;</code> | test configuration (index) |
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
| 181 | <code>debug set ind-phy &lt;UINT:phy_id&gt; &lt;UINT:reg_address&gt; &lt;UINT:value&gt;</code> | set indirect PHY (phy_id, reg_address, value) |
| 182 | <code>debug get ind-phy &lt;UINT:phy_id&gt; &lt;UINT:reg_address&gt;</code> | query indirect PHY (phy_id, reg_address) |
| 183 | <code>debug set ind-serdes &lt;UINT:idx&gt; &lt;UINT:page&gt; &lt;UINT:reg_addr&gt; &lt;UINT:value&gt;</code> | set indirect SerDes (idx, page, reg_addr) |
| 184 | <code>debug get ind-serdes &lt;UINT:idx&gt; &lt;UINT:page&gt; &lt;UINT:reg_addr&gt;</code> | query indirect SerDes (idx, page, reg_addr) |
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
| 195 | <code>debug set smart-card &lt;UINT:address&gt; &lt;UINT:value&gt;</code> | set smart card (address, value) |
| 196 | <code>debug get smart-card &lt;UINT:address&gt;</code> | query smart card (address) |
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

Register access: read/write switch-core registers by address.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>register set &lt;UINT:address&gt; &lt;UINT:value&gt;</code> | set configuration (address, value) |
| 2 | <code>register get &lt;UINT:address&gt; { &lt;UINT:words&gt; }</code> | query configuration (address, words) |
| 3 | <code>register get &lt;UINT:address&gt; times &lt;UINT:words&gt;</code> | query time (address, words) |
| 4 | <code>register get all</code> | query configuration |

示例：

```
register get 0x1000
register set 0x1000 0x00000001
```

## rg（554 条）

RG engine: L3 routing, NAT, PPPoE and tunnel tables.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>rg get version</code> | query version |
| 2 | <code>rg init</code> | init configuration |
| 3 | <code>rg get init</code> | query configuration |
| 4 | <code>rg show lan-intf</code> | show configuration |
| 5 | <code>rg clear lan-intf</code> | clear configuration |
| 6 | <code>rg add lan-intf entry</code> | add entry |
| 7 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt;</code> | set version (ip_version, gmac, ip) |
| 8 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable disable mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt;</code> | set version (ip_version, gmac, ip) |
| 9 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt; replace-subnet &lt;UINT:replace_subnet&gt;</code> | set version (ip_version, gmac, ip) |
| 10 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable disable mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt; replace-subnet &lt;UINT:replace_subnet&gt;</code> | set version (ip_version, gmac, ip) |
| 11 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt; add-sw-arp &lt;UINT:add_sw_arp&gt;</code> | set version (ip_version, gmac, ip) |
| 12 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable disable mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt; add-sw-arp &lt;UINT:add_sw_arp&gt;</code> | set version (ip_version, gmac, ip) |
| 13 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt; replace-subnet &lt;UINT:replace_subnet&gt; add-sw-arp &lt;UINT:add_sw_arp&gt;</code> | set version (ip_version, gmac, ip) |
| 14 | <code>rg set lan-intf ip-version &lt;UINT:ip_version&gt; gateway-mac &lt;MACADDR:gmac&gt; ip-addr &lt;IPV4ADDR:ip&gt; ip-mask &lt;IPV4ADDR:mask&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_network_mask_length &lt;UINT:ipv6_network_mask_length&gt; port-mask &lt;HEX:port_mask&gt; untag-mask &lt;HEX:untag_mask&gt; intf-vlan_id &lt;UINT:intf_vid&gt; vlan-based-pri-enable disable mtu &lt;UINT:mtu&gt; isIVL &lt;UINT:isIVL&gt; replace-subnet &lt;UINT:replace_subnet&gt; add-sw-arp &lt;UINT:add_sw_arp&gt;</code> | set version (ip_version, gmac, ip) |
| 15 | <code>rg show wan-intf</code> | show configuration |
| 16 | <code>rg clear wan-intf</code> | clear configuration |
| 17 | <code>rg add wan-intf entry</code> | add entry |
| 18 | <code>rg set wan-intf forbiddenUnbindIGMP</code> | set configuration |
| 19 | <code>rg set wan-intf forbiddenUnbindMLD</code> | set configuration |
| 20 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt;</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 21 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 22 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt;</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 23 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 24 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt;</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 25 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt;</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 26 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt;</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 27 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt;</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 28 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 29 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 30 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 31 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 32 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 33 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 34 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 35 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 36 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 37 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 38 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 39 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 40 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 41 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 42 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 43 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt;</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 44 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 45 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 46 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 47 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 48 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 49 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt; isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 50 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 51 | <code>rg set wan-intf wan-type &lt;UINT:wan_type&gt; gateway-mac &lt;MACADDR:gmac&gt; wan-port &lt;UINT:wan_port_idx&gt; port-binding-mask &lt;HEX:port_binding_mask&gt; egress-vlan-tag-on &lt;UINT:tag_on&gt; egress-vlan-id &lt;UINT:vlan_id&gt; vlan-based-pri-enable disable isIVL &lt;UINT:isIVL&gt; none_internet wlan0-binding-mask &lt;HEX:wlan_binding_mask&gt; bridgeToBindingWanByProtocol &lt;UINT:bridBindProto&gt; replaceSame</code> | set WAN port (wan_type, gmac, wan_port_idx) |
| 52 | <code>rg get intf entry &lt;UINT:entry_index&gt;</code> | query entry (entry_index) |
| 53 | <code>rg del intf entry &lt;UINT:entry_index&gt;</code> | delete entry (entry_index) |
| 54 | <code>rg show wan-intf-static-info</code> | show configuration |
| 55 | <code>rg clear wan-intf-static-info</code> | clear configuration |
| 56 | <code>rg add wan-intf-static-info intf-index &lt;UINT:index&gt;</code> | add configuration (index) |
| 57 | <code>rg set wan-intf-static-info ip-version &lt;UINT:ip_version&gt;</code> | set version (ip_version) |
| 58 | <code>rg set wan-intf-static-info ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt;</code> | set version (ip_version, napt_enable, ip_addr) |
| 59 | <code>rg set wan-intf-static-info ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | set version (ip_version, napt_enable, ip_addr) |
| 60 | <code>rg set wan-intf-static-info ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; routing-type &lt;UINT:routing_type&gt;</code> | set version (ip_version, napt_enable, ip_addr) |
| 61 | <code>rg set wan-intf-static-info ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; routing-type &lt;UINT:routing_type&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | set version (ip_version, napt_enable, ip_addr) |
| 62 | <code>rg set wan-intf-static-info-ipv6 ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt;</code> | set configuration (ipv6_addr, ipv6_mask_length, ipv6_default_gateway_on) |
| 63 | <code>rg set wan-intf-static-info-ipv6 ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt;</code> | set configuration (ipv6_addr, ipv6_mask_length, ipv6_default_gateway_on) |
| 64 | <code>rg set wan-intf-static-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 65 | <code>rg set wan-intf-static-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 66 | <code>rg set wan-intf-static-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; nptv6_ipv6_addr &lt;IPV6ADDR:nptv6_ipv6_addr&gt; nptv6_ipv6_mask_length &lt;UINT:nptv6_ipv6_mask_length&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 67 | <code>rg show wan-intf-dslite-info</code> | show configuration |
| 68 | <code>rg clear wan-intf-dslite-info</code> | clear configuration |
| 69 | <code>rg add wan-intf-dslite-info intf-index &lt;UINT:index&gt;</code> | add configuration (index) |
| 70 | <code>rg set wan-intf-dslite-info ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; mtu &lt;UINT:mtu&gt;</code> | set version (ip_version, napt_enable, ip_addr) |
| 71 | <code>rg set wan-intf-dslite-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; b4_ipv6_addr &lt;IPV6ADDR:b4_ipv6_addr&gt; aftr_ipv6_addr &lt;IPV6ADDR:aftr_ipv6_addr&gt; aftr_mac_auto_learn &lt;UINT:aftr_mac_auto_learn&gt; aftr_mac_addr &lt;MACADDR:aftr_mac_addr&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 72 | <code>rg set wan-intf-dslite-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; b4_ipv6_addr &lt;IPV6ADDR:b4_ipv6_addr&gt; aftr_ipv6_addr &lt;IPV6ADDR:aftr_ipv6_addr&gt; aftr_mac_auto_learn &lt;UINT:aftr_mac_auto_learn&gt; aftr_mac_addr &lt;MACADDR:aftr_mac_addr&gt; dslite_hoplimit &lt;UINT:dslite_hoplimit&gt; dslite_flowlabel &lt;HEX:dslite_flowlabel&gt; dslite_tc copy_from_IPv4_TOS</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 73 | <code>rg set wan-intf-dslite-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; b4_ipv6_addr &lt;IPV6ADDR:b4_ipv6_addr&gt; aftr_ipv6_addr &lt;IPV6ADDR:aftr_ipv6_addr&gt; aftr_mac_auto_learn &lt;UINT:aftr_mac_auto_learn&gt; aftr_mac_addr &lt;MACADDR:aftr_mac_addr&gt; dslite_hoplimit &lt;UINT:dslite_hoplimit&gt; dslite_flowlabel &lt;HEX:dslite_flowlabel&gt; dslite_tc &lt;HEX:dslite_tc&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 74 | <code>rg show wan-intf-vxlan-info</code> | show configuration |
| 75 | <code>rg clear wan-intf-vxlan-info</code> | clear configuration |
| 76 | <code>rg add wan-intf-vxlan-info intf-index &lt;UINT:index&gt;</code> | add configuration (index) |
| 77 | <code>rg set wan-intf-vxlan-info vxlan_mode &lt;UINT:vxlan_mode&gt; vxlan_remote_ipv4_addr &lt;IPV4ADDR:vxlan_remote_ipv4_addr&gt; vxlan_remote_ipv4_mac &lt;MACADDR:vxlan_remote_ipv4_mac&gt; vxlan_outer_udp_sport &lt;UINT:vxlan_outer_udp_sport&gt; vxlan_outer_udp_dport &lt;UINT:vxlan_outer_udp_dport&gt; vxlan_VNI &lt;UINT:vxlan_VNI&gt; vxlan_baseIntf_idx &lt;UINT:vxlan_baseIntf_idx&gt;</code> | set mode (vxlan_mode, vxlan_remote_ipv4_addr, vxlan_remote_ipv4_mac) |
| 78 | <code>rg set wan-intf-vxlan-info ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | set version (ip_version, napt_enable, ip_addr) |
| 79 | <code>rg set wan-intf-vxlan-info ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; routing-type &lt;UINT:routing_type&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | set version (ip_version, napt_enable, ip_addr) |
| 80 | <code>rg set wan-intf-vxlan-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 81 | <code>rg set wan-intf-vxlan-info-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; nptv6_ipv6_addr &lt;IPV6ADDR:nptv6_ipv6_addr&gt; nptv6_ipv6_mask_length &lt;UINT:nptv6_ipv6_mask_length&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 82 | <code>rg show mac-entry</code> | show entry |
| 83 | <code>rg clear mac-entry</code> | clear entry |
| 84 | <code>rg add mac-entry entry</code> | add entry |
| 85 | <code>rg get mac-entry entry &lt;UINT:entry_index&gt;</code> | query entry (entry_index) |
| 86 | <code>rg get mac-entry mac-address &lt;MACADDR:mac&gt;</code> | query MAC address (mac) |
| 87 | <code>rg del mac-entry entry &lt;UINT:entry_index&gt;</code> | delete entry (entry_index) |
| 88 | <code>rg set mac-entry mac-address &lt;MACADDR:mac&gt; isIVL &lt;UINT:isIVL&gt; fid &lt;UINT:fid&gt; vlan_id &lt;UINT:vlan_id&gt; port_idx &lt;UINT:port_idx&gt; static_entry &lt;UINT:static_entry&gt;</code> | set MAC address (mac, fid, vlan_id) |
| 89 | <code>rg set mac-entry mac-address &lt;MACADDR:mac&gt; isIVL &lt;UINT:isIVL&gt; fid &lt;UINT:fid&gt; vlan_id &lt;UINT:vlan_id&gt; port_idx &lt;UINT:port_idx&gt; static_entry &lt;UINT:static_entry&gt; auth &lt;UINT:auth&gt;</code> | set MAC address (mac, fid, vlan_id) |
| 90 | <code>rg set mac-entry mac-address &lt;MACADDR:mac&gt; isIVL &lt;UINT:isIVL&gt; fid &lt;UINT:fid&gt; vlan_id &lt;UINT:vlan_id&gt; ctag_if &lt;UINT:ctag_if&gt; port_idx &lt;UINT:port_idx&gt; static_entry &lt;UINT:static_entry&gt;</code> | set MAC address (mac, fid, vlan_id) |
| 91 | <code>rg set mac-entry mac-address &lt;MACADDR:mac&gt; isIVL &lt;UINT:isIVL&gt; fid &lt;UINT:fid&gt; vlan_id &lt;UINT:vlan_id&gt; ctag_if &lt;UINT:ctag_if&gt; port_idx &lt;UINT:port_idx&gt; static_entry &lt;UINT:static_entry&gt; auth &lt;UINT:auth&gt;</code> | set MAC address (mac, fid, vlan_id) |
| 92 | <code>rg set mac-entry mac-address &lt;MACADDR:mac&gt; isIVL &lt;UINT:isIVL&gt; fid &lt;UINT:fid&gt; vlan_id &lt;UINT:vlan_id&gt; ctag_if &lt;UINT:ctag_if&gt; port_idx &lt;UINT:port_idx&gt; wlan_device_idx &lt;INT:wlan_device_idx&gt; static_entry &lt;UINT:static_entry&gt; auth &lt;UINT:auth&gt;</code> | set MAC address (mac, fid, vlan_id) |
| 93 | <code>rg show arp-entry</code> | show entry |
| 94 | <code>rg clear arp-entry</code> | clear entry |
| 95 | <code>rg add arp-entry entry</code> | add entry |
| 96 | <code>rg get arp-entry entry &lt;UINT:entry_index&gt;</code> | query entry (entry_index) |
| 97 | <code>rg del arp-entry entry &lt;UINT:entry_index&gt;</code> | delete entry (entry_index) |
| 98 | <code>rg set arp-entry macEntryIdx &lt;UINT:macEntryIdx&gt; ip_addr &lt;IPV4ADDR:ipv4&gt; static_entry &lt;UINT:static_entry&gt; valid &lt;UINT:valid&gt;</code> | set entry (ipv4, static_entry, valid) |
| 99 | <code>rg show napt-connection</code> | show configuration |
| 100 | <code>rg clear napt-connection</code> | clear configuration |
| 101 | <code>rg add napt-connection entry</code> | add entry |
| 102 | <code>rg get napt-connection entry &lt;UINT:entry_index&gt;</code> | query entry (entry_index) |
| 103 | <code>rg del napt-connection entry &lt;UINT:entry_index&gt;</code> | delete entry (entry_index) |
| 104 | <code>rg set napt-connection is_tcp &lt;UINT:is_tcp&gt; local_ip &lt;IPV4ADDR:local_ip&gt; remote_ip &lt;IPV4ADDR:remote_ip&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; local_port &lt;UINT:local_port&gt; remote_port &lt;UINT:remote_port&gt; external_port &lt;UINT:external_port&gt; outbound_pri_valid &lt;UINT:outbound_pri_valid&gt; outbound_priority &lt;UINT:outbound_priority&gt; inbound_pri_valid &lt;UINT:inbound_pri_valid&gt; inbound_priority &lt;UINT:inbound_priority&gt;</code> | set port (is_tcp, local_ip, remote_ip) |
| 105 | <code>rg add url-priority url &lt;STRING:url&gt; path &lt;STRING:path&gt; path-exactly-match &lt;UINT:match&gt; priority &lt;UINT:priority&gt;</code> | add configuration (url, path, match) |
| 106 | <code>rg del url-priority url-index &lt;UINT:index&gt;</code> | delete configuration (index) |
| 107 | <code>rg clear url-filter entry</code> | clear entry |
| 108 | <code>rg add url-filter entry</code> | add entry |
| 109 | <code>rg set url-filter url &lt;STRING:url&gt; path &lt;STRING:path&gt; path-exactly-match &lt;UINT:match&gt; wan-interface &lt;UINT:wanintf&gt;</code> | set configuration (url, path, match) |
| 110 | <code>rg set url-filter url &lt;STRING:url&gt; path &lt;STRING:path&gt; path-exactly-match &lt;UINT:match&gt; wan-interface &lt;UINT:wanintf&gt; urlfilterSmacCheck &lt;UINT:urlfilterSmacCheck&gt;  urlfilterSamc &lt;MACADDR:urlfilterSamc&gt; urlfilterSmacMode &lt;UINT:urlfilterSmacMode&gt;</code> | set configuration (url, path, match) |
| 111 | <code>rg get url-filter url-index &lt;UINT:index&gt;</code> | query configuration (index) |
| 112 | <code>rg del url-filter url-index &lt;UINT:index&gt;</code> | delete configuration (index) |
| 113 | <code>rg get portMibInfo port &lt;UINT:port&gt;</code> | query port (port) |
| 114 | <code>rg clear portMibInfo port &lt;UINT:port&gt;</code> | clear port (port) |
| 115 | <code>rg add port-isolation port &lt;UINT:port&gt; portmask &lt;HEX:portmask&gt;</code> | add port isolation (port, portmask) |
| 116 | <code>rg get port-isolation port &lt;UINT:port&gt;</code> | query port isolation (port) |
| 117 | <code>rg show callback</code> | show configuration |
| 118 | <code>rg clear callback</code> | clear configuration |
| 119 | <code>rg set callback initByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 120 | <code>rg set callback arpAddByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 121 | <code>rg set callback arpDelByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 122 | <code>rg set callback macAddByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 123 | <code>rg set callback macDelByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 124 | <code>rg set callback naptAddByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 125 | <code>rg set callback naptDelByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 126 | <code>rg set callback routingAddByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 127 | <code>rg set callback routingDelByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 128 | <code>rg set callback bindingAddByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 129 | <code>rg set callback bindingDelByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 130 | <code>rg set callback interfaceAddByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 131 | <code>rg set callback interfaceDelByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 132 | <code>rg set callback pppoeBeforeDiagByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 133 | <code>rg set callback pptpBeforeDialByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 134 | <code>rg set callback l2tpBeforeDialByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 135 | <code>rg set callback pppoeDsliteBeforeDiagByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 136 | <code>rg set callback neighborAddByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 137 | <code>rg set callback neighborDelByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 138 | <code>rg set callback v6RoutingAddByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 139 | <code>rg set callback v6RoutingDelByHwCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 140 | <code>rg set callback softwareNaptInfoAddCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 141 | <code>rg set callback softwareNaptInfoDeleteCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 142 | <code>rg set callback naptPreRouteDPICallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 143 | <code>rg set callback naptForwardDPICallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 144 | <code>rg set callback pppoeLCPStateCallBack &lt;HEX:addr&gt;</code> | set configuration (addr) |
| 145 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt;</code> | init IGMP |
| 146 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt;</code> | init IGMP |
| 147 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 148 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 149 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 150 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 151 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 152 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 153 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 154 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 155 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt;</code> | init IGMP |
| 156 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt;</code> | init IGMP |
| 157 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 158 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 159 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 160 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 161 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 162 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 163 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 164 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 165 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt;</code> | init IGMP |
| 166 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt;</code> | init IGMP |
| 167 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 168 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 169 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 170 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 171 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 172 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 173 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 174 | <code>rg init callback igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 175 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt;</code> | init IGMP |
| 176 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt;</code> | init IGMP |
| 177 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 178 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 179 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 180 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt;</code> | init IGMP |
| 181 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 182 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_CPU_SVLAN &lt;UINT:fwdVlan_CPU_SVLAN&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 183 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 184 | <code>rg init callback default igmpSnoopingEnable &lt;UINT:igmpSnoopingEnable&gt; macBasedTagDecision &lt;UINT:macBasedTagDecision&gt; wanPortGponMode &lt;UINT:wanPortGponMode&gt; hybridMode &lt;UINT:hybridMode&gt; ivlMulticastSupport &lt;UINT:ivlMulticastSupport&gt; fwdVlan_CPU &lt;UINT:fwdVlan_CPU&gt; fwdVlan_Proto_Block &lt;UINT:fwdVlan_Proto_Block&gt; fwdVLAN_BIND_INTERNET &lt;UINT:fwdVLAN_BIND_INTERNET&gt; fwdVLAN_BIND_OTHER &lt;UINT:fwdVLAN_BIND_OTHER&gt;</code> | init IGMP |
| 185 | <code>rg get algApps</code> | query configuration |
| 186 | <code>rg add algApps app_mask &lt;HEX:appmask&gt;</code> | add configuration (appmask) |
| 187 | <code>rg set serverInLanAppsIpAddr algType &lt;UINT:algType&gt; serverAddress &lt;IPV4ADDR:serverAddress&gt;</code> | set configuration |
| 188 | <code>rg add serverInLanAppsIpAddr entry</code> | add entry |
| 189 | <code>rg del serverInLanAppsIpAddr algType &lt;UINT:algType&gt;</code> | delete configuration |
| 190 | <code>rg show pppoeClientInfoAfterDial</code> | show configuration |
| 191 | <code>rg add pppoeClientInfoAfterDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | add configuration (wan_intf_idx) |
| 192 | <code>rg clear pppoeClientInfoAfterDial</code> | clear configuration |
| 193 | <code>rg set pppoeClientInfoAfterDial sessionId &lt;UINT:sessionId&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt;</code> | set version (ip_version, napt_enable, ip_addr) |
| 194 | <code>rg set pppoeClientInfoAfterDial sessionId &lt;UINT:sessionId&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | set version (ip_version, napt_enable, ip_addr) |
| 195 | <code>rg set pppoeClientInfoAfterDial sessionId &lt;UINT:sessionId&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; remote_host_ip_addr &lt;IPV4ADDR:remote_host_ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt;</code> | set version (ip_version, napt_enable, ip_addr) |
| 196 | <code>rg set pppoeClientInfoAfterDial sessionId &lt;UINT:sessionId&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; remote_host_ip_addr &lt;IPV4ADDR:remote_host_ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | set version (ip_version, napt_enable, ip_addr) |
| 197 | <code>rg set pppoeClientInfoAfterDial-ipv6 ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt;</code> | set configuration (ipv6_addr, ipv6_mask_length, ipv6_default_gateway_on) |
| 198 | <code>rg set pppoeClientInfoAfterDial-ipv6 ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt;</code> | set configuration (ipv6_addr, ipv6_mask_length, ipv6_default_gateway_on) |
| 199 | <code>rg set pppoeClientInfoAfterDial-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 200 | <code>rg set pppoeClientInfoAfterDial-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 201 | <code>rg set pppoeClientInfoAfterDial-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; nptv6_ipv6_addr &lt;IPV6ADDR:nptv6_ipv6_addr&gt; nptv6_ipv6_mask_length &lt;UINT:nptv6_ipv6_mask_length&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 202 | <code>rg show pppoeClientInfoBeforeDial</code> | show configuration |
| 203 | <code>rg add pppoeClientInfoBeforeDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | add configuration (wan_intf_idx) |
| 204 | <code>rg clear pppoeClientInfoBeforeDial</code> | clear configuration |
| 205 | <code>rg set pppoeClientInfoBeforeDial username &lt;STRING:username&gt; password &lt;STRING:password&gt; auth_type &lt;UINT:auth_type&gt; pppoe_proxy_enable &lt;UINT:pppoe_proxy_enable&gt; max_pppoe_proxy_num &lt;UINT:max_pppoe_proxy_num&gt; auto_reconnect &lt;UINT:auto_reconnect&gt; dial_on_demond &lt;UINT:dial_on_demond&gt; idle_timeout_secs &lt;UINT:idle_timeout_secs&gt; status &lt;UINT:status&gt; dialOnDemondCallBack &lt;HEX:dialOnDemondCallBack_addr&gt; idleTimeOutCallBack &lt;HEX:idleTimeOutCallBack_addr&gt;</code> | set authentication (username, password, auth_type) |
| 206 | <code>rg show pptpClientInfoBeforeDial</code> | show configuration |
| 207 | <code>rg add pptpClientInfoBeforeDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | add configuration (wan_intf_idx) |
| 208 | <code>rg clear pptpClientInfoBeforeDial</code> | clear configuration |
| 209 | <code>rg set pptpClientInfoBeforeDial username &lt;STRING:username&gt; password &lt;STRING:password&gt; pptp_server_addr_for_ipv4 &lt;IPV4ADDR:pptp_server_addr_for_ipv4&gt;</code> | set configuration (username, password, pptp_server_addr_for_ipv4) |
| 210 | <code>rg show pptpClientInfoAfterDial</code> | show configuration |
| 211 | <code>rg add pptpClientInfoAfterDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | add configuration (wan_intf_idx) |
| 212 | <code>rg clear pptpClientInfoAfterDial</code> | clear configuration |
| 213 | <code>rg set pptpClientInfoAfterDial callId &lt;UINT:callId&gt; gateway_callId &lt;UINT:gateway_callId&gt; ipv4_addr &lt;IPV4ADDR:ipv4_addr&gt; ipv4_network_mask &lt;IPV4ADDR:ipv4_network_mask&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; ipv4_napt_enable &lt;UINT:ipv4_napt_enable&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | set configuration (ipv4_addr, ipv4_network_mask, gateway_ipv4_addr) |
| 214 | <code>rg show l2tpClientInfoBeforeDial</code> | show configuration |
| 215 | <code>rg add l2tpClientInfoBeforeDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | add configuration (wan_intf_idx) |
| 216 | <code>rg clear l2tpClientInfoBeforeDial</code> | clear configuration |
| 217 | <code>rg set l2tpClientInfoBeforeDial username &lt;STRING:username&gt; password &lt;STRING:password&gt; l2tp_server_addr_for_ipv4 &lt;IPV4ADDR:l2tp_server_addr_for_ipv4&gt;</code> | set configuration (username, password, l2tp_server_addr_for_ipv4) |
| 218 | <code>rg show l2tpClientInfoAfterDial</code> | show configuration |
| 219 | <code>rg add l2tpClientInfoAfterDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | add configuration (wan_intf_idx) |
| 220 | <code>rg clear l2tpClientInfoAfterDial</code> | clear configuration |
| 221 | <code>rg set l2tpClientInfoAfterDial outer_port &lt;UINT:outer_port&gt; gateway_outer_port &lt;UINT:gateway_outer_port&gt; tunnelId &lt;UINT:tunnelId&gt; sessionId &lt;UINT:sessionId&gt; gateway_tunnelId &lt;UINT:gateway_tunnelId&gt; gateway_sessionId &lt;UINT:gateway_sessionId&gt; ipv4_addr &lt;IPV4ADDR:ipv4_addr&gt; ipv4_network_mask &lt;IPV4ADDR:ipv4_network_mask&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; ipv4_napt_enable &lt;UINT:ipv4_napt_enable&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | set port (outer_port, gateway_outer_port, ipv4_addr) |
| 222 | <code>rg show pppoeDsliteInfoAfterDial</code> | show configuration |
| 223 | <code>rg add pppoeDsliteInfoAfterDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | add configuration (wan_intf_idx) |
| 224 | <code>rg clear pppoeDsliteInfoAfterDial</code> | clear configuration |
| 225 | <code>rg set pppoeDsliteInfoAfterDial sessionId &lt;UINT:sessionId&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; mtu &lt;UINT:mtu&gt;</code> | set version (ip_version, napt_enable, ip_addr) |
| 226 | <code>rg set pppoeDsliteInfoAfterDial-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; b4_ipv6_addr &lt;IPV6ADDR:b4_ipv6_addr&gt; aftr_ipv6_addr &lt;IPV6ADDR:aftr_ipv6_addr&gt; aftr_mac_auto_learn &lt;UINT:aftr_mac_auto_learn&gt; aftr_mac_addr &lt;MACADDR:aftr_mac_addr&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 227 | <code>rg set pppoeDsliteInfoAfterDial-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; b4_ipv6_addr &lt;IPV6ADDR:b4_ipv6_addr&gt; aftr_ipv6_addr &lt;IPV6ADDR:aftr_ipv6_addr&gt; aftr_mac_auto_learn &lt;UINT:aftr_mac_auto_learn&gt; aftr_mac_addr &lt;MACADDR:aftr_mac_addr&gt; dslite_hoplimit &lt;UINT:dslite_hoplimit&gt; dslite_flowlabel &lt;HEX:dslite_flowlabel&gt; dslite_tc copy_from_IPv4_TOS</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 228 | <code>rg set pppoeDsliteInfoAfterDial-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; b4_ipv6_addr &lt;IPV6ADDR:b4_ipv6_addr&gt; aftr_ipv6_addr &lt;IPV6ADDR:aftr_ipv6_addr&gt; aftr_mac_auto_learn &lt;UINT:aftr_mac_auto_learn&gt; aftr_mac_addr &lt;MACADDR:aftr_mac_addr&gt; dslite_hoplimit &lt;UINT:dslite_hoplimit&gt; dslite_flowlabel &lt;HEX:dslite_flowlabel&gt; dslite_tc &lt;HEX:dslite_tc&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 229 | <code>rg show pppoeDsliteInfoBeforeDial</code> | show configuration |
| 230 | <code>rg add pppoeDsliteInfoBeforeDial wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | add configuration (wan_intf_idx) |
| 231 | <code>rg clear pppoeDsliteInfoBeforeDial</code> | clear configuration |
| 232 | <code>rg set pppoeDsliteInfoBeforeDial username &lt;STRING:username&gt; password &lt;STRING:password&gt; auth_type &lt;UINT:auth_type&gt; pppoe_proxy_enable &lt;UINT:pppoe_proxy_enable&gt; max_pppoe_proxy_num &lt;UINT:max_pppoe_proxy_num&gt; auto_reconnect &lt;UINT:auto_reconnect&gt; dial_on_demond &lt;UINT:dial_on_demond&gt; idle_timeout_secs &lt;UINT:idle_timeout_secs&gt; status &lt;UINT:status&gt; dialOnDemondCallBack &lt;HEX:dialOnDemondCallBack_addr&gt; idleTimeOutCallBack &lt;HEX:idleTimeOutCallBack_addr&gt;</code> | set authentication (username, password, auth_type) |
| 233 | <code>rg show neighbor-entry</code> | show entry |
| 234 | <code>rg clear neighbor-entry</code> | clear entry |
| 235 | <code>rg add neighbor-entry entry</code> | add entry |
| 236 | <code>rg get neighbor-entry entry &lt;UINT:entry_index&gt;</code> | query entry (entry_index) |
| 237 | <code>rg del neighbor-entry entry &lt;UINT:entry_index&gt;</code> | delete entry (entry_index) |
| 238 | <code>rg set neighbor-entry l2Idx &lt;UINT:l2Idx&gt; matchRouteIdx &lt;UINT:matchRouteIdx&gt; interfaceId_up &lt;HEX:ipv6_addr_63_32&gt; interfaceId_low &lt;HEX:ipv6_addr_31_0&gt; staticEntry &lt;UINT:staticEntry&gt;</code> | set entry (ipv6_addr_63_32, ipv6_addr_31_0) |
| 239 | <code>rg set neighbor-entry l2Idx &lt;UINT:l2Idx&gt; matchRouteIdx &lt;UINT:matchRouteIdx&gt; interfaceId &lt;IPV6ADDR:interfaceId&gt; staticEntry &lt;UINT:staticEntry&gt;</code> | set entry |
| 240 | <code>rg add dhcpRequest entry</code> | add entry |
| 241 | <code>rg set dhcpRequest wan-intf-idx &lt;UINT:wan_intf_idx&gt;</code> | set configuration (wan_intf_idx) |
| 242 | <code>rg show dhcpClientInfo</code> | show configuration |
| 243 | <code>rg add dhcpClientInfo wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | add configuration (wan_intf_idx) |
| 244 | <code>rg clear dhcpClientInfo</code> | clear configuration |
| 245 | <code>rg set dhcpClientInfo stauts &lt;UINT:stauts&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt;</code> | set version (stauts, ip_version, napt_enable) |
| 246 | <code>rg set dhcpClientInfo stauts &lt;UINT:stauts&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | set version (stauts, ip_version, napt_enable) |
| 247 | <code>rg set dhcpClientInfo stauts &lt;UINT:stauts&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; routing-type &lt;UINT:routing_type&gt;</code> | set version (stauts, ip_version, napt_enable) |
| 248 | <code>rg set dhcpClientInfo stauts &lt;UINT:stauts&gt; ip-version &lt;UINT:ip_version&gt; napt_enable &lt;UINT:napt_enable&gt; ip_addr &lt;IPV4ADDR:ip_addr&gt; ip_network_mask &lt;IPV4ADDR:ip_network_mask&gt; ipv4_default_gateway_on &lt;UINT:ipv4_default_gateway_on&gt; gateway_ipv4_addr &lt;IPV4ADDR:gateway_ipv4_addr&gt; mtu &lt;UINT:mtu&gt; routing-type &lt;UINT:routing_type&gt; gw_mac_auto_learn_for_ipv4 &lt;UINT:gw_mac_auto_learn_for_ipv4&gt; gateway_mac_addr_for_ipv4 &lt;MACADDR:gateway_mac_addr_for_ipv4&gt;</code> | set version (stauts, ip_version, napt_enable) |
| 249 | <code>rg set dhcpClientInfo-ipv6 ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt;</code> | set configuration (ipv6_addr, ipv6_mask_length, ipv6_default_gateway_on) |
| 250 | <code>rg set dhcpClientInfo-ipv6 ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt;</code> | set configuration (ipv6_addr, ipv6_mask_length, ipv6_default_gateway_on) |
| 251 | <code>rg set dhcpClientInfo-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 252 | <code>rg set dhcpClientInfo-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 253 | <code>rg set dhcpClientInfo-ipv6 ipv6_napt_enable &lt;UINT:ipv6_napt_enable&gt; ipv6_addr &lt;IPV6ADDR:ipv6_addr&gt; ipv6_mask_length &lt;UINT:ipv6_mask_length&gt; ipv6_default_gateway_on &lt;UINT:ipv6_default_gateway_on&gt; gateway_ipv6_addr &lt;IPV6ADDR:gateway_ipv6_addr&gt; gw_mac_auto_learn_for_ipv6 &lt;UINT:gw_mac_auto_learn_for_ipv6&gt; gateway_mac_addr_for_ipv6 &lt;MACADDR:gateway_mac_addr_for_ipv6&gt; nptv6_ipv6_addr &lt;IPV6ADDR:nptv6_ipv6_addr&gt; nptv6_ipv6_mask_length &lt;UINT:nptv6_ipv6_mask_length&gt;</code> | set configuration (ipv6_napt_enable, ipv6_addr, ipv6_mask_length) |
| 254 | <code>rg show binding</code> | show configuration |
| 255 | <code>rg clear binding</code> | clear configuration |
| 256 | <code>rg add binding entry</code> | add entry |
| 257 | <code>rg get binding entry &lt;UINT:entry_index&gt;</code> | query entry (entry_index) |
| 258 | <code>rg del binding entry &lt;UINT:entry_index&gt;</code> | delete entry (entry_index) |
| 259 | <code>rg set binding port_idx &lt;UINT:port_idx&gt; ingress_vid &lt;UINT:ingress_vid&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | set ingress (port_idx, ingress_vid, wan_intf_idx) |
| 260 | <code>rg show macfilter</code> | show configuration |
| 261 | <code>rg clear macfilter</code> | clear configuration |
| 262 | <code>rg add macfilter entry</code> | add entry |
| 263 | <code>rg get macfilter entry &lt;UINT:entry_index&gt;</code> | query entry (entry_index) |
| 264 | <code>rg del macfilter entry &lt;UINT:entry_index&gt;</code> | delete entry (entry_index) |
| 265 | <code>rg set macfilter mac &lt;MACADDR:mac&gt; direct &lt;UINT:direct&gt;</code> | set configuration (mac, direct) |
| 266 | <code>rg set macfilter mac &lt;MACADDR:mac&gt; direct &lt;UINT:direct&gt; ivl_svl &lt;UINT:ivl_svl&gt; vid &lt;UINT:vid&gt;</code> | set configuration (mac, direct, ivl_svl) |
| 267 | <code>rg show virtualServer</code> | show configuration |
| 268 | <code>rg clear virtualServer</code> | clear configuration |
| 269 | <code>rg add virtualServer entry</code> | add entry |
| 270 | <code>rg get virtualServer entry &lt;UINT:entry_index&gt;</code> | query entry (entry_index) |
| 271 | <code>rg del virtualServer entry &lt;UINT:entry_index&gt;</code> | delete entry (entry_index) |
| 272 | <code>rg set virtualServer is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt;</code> | set port (is_tcp, wan_intf_idx, gateway_port_start) |
| 273 | <code>rg set virtualServer is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; remote_ip &lt;IPV4ADDR:remote_ip&gt; local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt;</code> | set port (is_tcp, wan_intf_idx, gateway_port_start) |
| 274 | <code>rg set virtualServer is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; remote_ip &lt;IPV4ADDR:remote_ip&gt; local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt; enable_limit_remote_src_port &lt;UINT:enable_limit_remote_src_port&gt; remote_src_port_start &lt;UINT:remote_src_port_start&gt; remote_src_port_end &lt;UINT:remote_src_port_end&gt;</code> | set port (is_tcp, wan_intf_idx, gateway_port_start) |
| 275 | <code>rg set virtualServer ipversion &lt;UINT:ipversion&gt; is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; local_ipv6 &lt;IPV6ADDR:local_ipv6&gt;  local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt;</code> | set version (ipversion, is_tcp, wan_intf_idx) |
| 276 | <code>rg set virtualServer is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt; hookAlgType &lt;HEX:hookAlgType&gt; disable_wan_check &lt;UINT:disable_wan_check&gt;</code> | set port (is_tcp, wan_intf_idx, gateway_port_start) |
| 277 | <code>rg set virtualServer is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; remote_ip &lt;IPV4ADDR:remote_ip&gt; local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt; hookAlgType &lt;HEX:hookAlgType&gt; disable_wan_check &lt;UINT:disable_wan_check&gt;</code> | set port (is_tcp, wan_intf_idx, gateway_port_start) |
| 278 | <code>rg set virtualServer is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; remote_ip &lt;IPV4ADDR:remote_ip&gt; local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt; enable_limit_remote_src_port &lt;UINT:enable_limit_remote_src_port&gt; remote_src_port_start &lt;UINT:remote_src_port_start&gt; remote_src_port_end &lt;UINT:remote_src_port_end&gt; hookAlgType &lt;HEX:hookAlgType&gt; disable_wan_check &lt;UINT:disable_wan_check&gt;</code> | set port (is_tcp, wan_intf_idx, gateway_port_start) |
| 279 | <code>rg set virtualServer ipversion &lt;UINT:ipversion&gt; is_tcp &lt;UINT:is_tcp&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port_start &lt;UINT:gateway_port_start&gt; local_ip &lt;IPV4ADDR:local_ip&gt; local_ipv6 &lt;IPV6ADDR:local_ipv6&gt;  local_port_start &lt;UINT:local_port_start&gt; mappingPortRangeCnt &lt;UINT:mappingPortRangeCnt&gt; mappingType &lt;UINT:mappingType&gt; valid &lt;UINT:valid&gt; hookAlgType &lt;HEX:hookAlgType&gt; disable_wan_check &lt;UINT:disable_wan_check&gt;</code> | set version (ipversion, is_tcp, wan_intf_idx) |
| 280 | <code>rg add portTrigger is_outgoing &lt;UINT:is_outgoing&gt; match_is_tcp &lt;UINT:match_is_tcp&gt; match_port_start &lt;UINT:match_port_start&gt; match_port_end &lt;UINT:match_port_end&gt; relate_is_tcp &lt;UINT:relate_is_tcp&gt; relate_port_start &lt;UINT:relate_port_start&gt; relate_port_end &lt;UINT:relate_port_end&gt;</code> | add port (is_outgoing, match_is_tcp, match_port_start) |
| 281 | <code>rg del portTrigger is_outgoing &lt;UINT:is_outgoing&gt; match_is_tcp &lt;UINT:match_is_tcp&gt; match_port_start &lt;UINT:match_port_start&gt; match_port_end &lt;UINT:match_port_end&gt; relate_is_tcp &lt;UINT:relate_is_tcp&gt; relate_port_start &lt;UINT:relate_port_start&gt; relate_port_end &lt;UINT:relate_port_end&gt;</code> | delete port (is_outgoing, match_is_tcp, match_port_start) |
| 282 | <code>rg add ipset set_idx &lt;UINT:set_idx&gt; filter_type remote_ipv4_ip ip_address &lt;IPV4ADDR:ip_addr&gt; suffix_len &lt;UINT:suffix_len&gt; action &lt;UINT:action_type&gt;</code> | add action (set_idx, ip_addr, suffix_len) |
| 283 | <code>rg add ipset set_idx &lt;UINT:set_idx&gt; filter_type remote_ipv6_ip ip_address &lt;IPV6ADDR:ip_addr&gt; suffix_len &lt;UINT:suffix_len&gt; action &lt;UINT:action_type&gt;</code> | add action (set_idx, ip_addr, suffix_len) |
| 284 | <code>rg add ipset set_idx &lt;UINT:set_idx&gt; filter_type remote_l4_port is_tcp &lt;UINT:is_tcp&gt; port_start &lt;UINT:port_start&gt; port_end &lt;UINT:port_end&gt; action &lt;UINT:action_type&gt;</code> | add action (set_idx, is_tcp, port_start) |
| 285 | <code>rg del ipset set_idx &lt;UINT:set_idx&gt; entry &lt;INT:index&gt;</code> | delete entry (set_idx, index) |
| 286 | <code>rg set ipsets grp_idx &lt;UINT:grp_idx&gt; operation &lt;INT:operation&gt; priority &lt;INT:priority&gt; target &lt;INT:target&gt; extra_info &lt;INT:extra_info&gt; extra_info2 &lt;INT:extra_info2&gt;</code> | set RG engine (grp_idx, operation, priority) |
| 287 | <code>rg add ipsets grp_idx &lt;UINT:grp_idx&gt; protocol &lt;INT:protocol&gt; direction &lt;INT:direction&gt; set_type &lt;INT:set_type&gt;</code> | add configuration (grp_idx, protocol, direction) |
| 288 | <code>rg add ipsets set_idx &lt;UINT:set_idx&gt; set_type &lt;UINT:set_type&gt; mac &lt;MACADDR:mac&gt; ip-addr &lt;IPV4ADDR:ip&gt; subnet &lt;UINT:subnet&gt; l4_proto &lt;UINT:l4_proto&gt; l4_port_start &lt;UINT:l4_port_start&gt; l4_port_end &lt;UINT:l4_port_end&gt;</code> | add port (set_idx, set_type, mac) |
| 289 | <code>rg add ipsets set_idx &lt;UINT:set_idx&gt; set_type &lt;UINT:set_type&gt; mac &lt;MACADDR:mac&gt; ipv6-addr &lt;IPV6ADDR:ipv6_addr&gt; subnet &lt;UINT:subnet&gt; l4_proto &lt;UINT:l4_proto&gt; l4_port_start &lt;UINT:l4_port_start&gt; l4_port_end &lt;UINT:l4_port_end&gt;</code> | add port (set_idx, set_type, mac) |
| 290 | <code>rg del ipsets set_idx &lt;INT:set_idx&gt; entry &lt;INT:index&gt;</code> | delete entry (set_idx, index) |
| 291 | <code>rg add dosPortMaskEnable portmask &lt;HEX:portmask&gt;</code> | add port (portmask) |
| 292 | <code>rg get dosPortMaskEnable</code> | query configuration |
| 293 | <code>rg add dosType dos_type &lt;UINT:dos_type&gt; dos_enabled &lt;UINT:dos_enabled&gt; dos_action  &lt;UINT:dos_action&gt;</code> | add action (dos_type, dos_enabled, dos_action) |
| 294 | <code>rg get dosType dos_type &lt;UINT:dos_type&gt;</code> | query configuration (dos_type) |
| 295 | <code>rg add dosFloodType dos_type &lt;UINT:dos_type&gt; dos_enabled &lt;UINT:dos_enabled&gt; dos_action  &lt;UINT:dos_action&gt; dos_threshold &lt;UINT:dos_threshold&gt;</code> | add action (dos_type, dos_enabled, dos_action) |
| 296 | <code>rg add dosFloodType dos_type &lt;UINT:dos_type&gt; dos_enabled &lt;UINT:dos_enabled&gt; dos_action  &lt;UINT:dos_action&gt; dos_threshold &lt;UINT:dos_threshold&gt; dos_thresholdUnit &lt;UINT:dos_thresholdUnit&gt;</code> | add action (dos_type, dos_enabled, dos_action) |
| 297 | <code>rg get dosFloodType dos_type &lt;UINT:dos_type&gt;</code> | query configuration (dos_type) |
| 298 | <code>rg show cvlan</code> | show VLAN |
| 299 | <code>rg clear cvlan</code> | clear VLAN |
| 300 | <code>rg add cvlan entry</code> | add entry |
| 301 | <code>rg set cvlan vlanId &lt;UINT:vlanId&gt; isIVL &lt;UINT:isIVL&gt; memberPortMask &lt;HEX:memberPortMask&gt; untagPortMask &lt;HEX:untagPortMask&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt;</code> | set VLAN (vlan_based_pri) |
| 302 | <code>rg set cvlan vlanId &lt;UINT:vlanId&gt; isIVL &lt;UINT:isIVL&gt; memberPortMask &lt;HEX:memberPortMask&gt; untagPortMask &lt;HEX:untagPortMask&gt; vlan-based-pri-enable disable</code> | set VLAN |
| 303 | <code>rg set cvlan vlanId &lt;UINT:vlanId&gt; isIVL &lt;UINT:isIVL&gt; memberPortMask &lt;HEX:memberPortMask&gt; untagPortMask &lt;HEX:untagPortMask&gt; wlan0DevMask &lt;HEX:wlan0DevMask&gt; wlan0UntagMask &lt;HEX:wlan0UntagMask&gt; vlan-based-pri-enable enable vlan-based-pri &lt;UINT:vlan_based_pri&gt;</code> | set VLAN (vlan_based_pri) |
| 304 | <code>rg set cvlan vlanId &lt;UINT:vlanId&gt; isIVL &lt;UINT:isIVL&gt; memberPortMask &lt;HEX:memberPortMask&gt; untagPortMask &lt;HEX:untagPortMask&gt; wlan0DevMask &lt;HEX:wlan0DevMask&gt; wlan0UntagMask &lt;HEX:wlan0UntagMask&gt; vlan-based-pri-enable disable</code> | set VLAN |
| 305 | <code>rg del cvlan vlanId &lt;UINT:vlanId&gt;</code> | delete VLAN |
| 306 | <code>rg get cvlan vlanId &lt;UINT:vlanId&gt;</code> | query VLAN |
| 307 | <code>rg set port-based-vlan port_idx &lt;UINT:port_idx&gt; vlanId &lt;UINT:vlanId&gt;</code> | set port (port_idx) |
| 308 | <code>rg get port-based-vlan port_idx &lt;UINT:port_idx&gt;</code> | query port (port_idx) |
| 309 | <code>rg set wlan-dev-based-vlan wlan_idx &lt;UINT:wlan_idx&gt; dev_idx &lt;UINT:dev_idx&gt; vlanId &lt;UINT:vlanId&gt;</code> | set VLAN (wlan_idx, dev_idx) |
| 310 | <code>rg get wlan-dev-based-vlan wlan_idx &lt;UINT:wlan_idx&gt; dev_idx &lt;UINT:dev_idx&gt;</code> | query VLAN (wlan_idx, dev_idx) |
| 311 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; learningLimitNumber unlimit action &lt;UINT:action&gt; field &lt;UINT:field&gt;</code> | add action (port_mask, action, field) |
| 312 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt; action &lt;UINT:action&gt; field &lt;UINT:field&gt;</code> | add action (port_mask, action, field) |
| 313 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; wlan_idx &lt;UINT:wlan_idx&gt; wlan_dev_mask &lt;HEX:wlan_dev_mask&gt; learningLimitNumber unlimit action &lt;UINT:action&gt; field &lt;UINT:field&gt;</code> | add action (port_mask, wlan_idx, wlan_dev_mask) |
| 314 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; wlan_idx &lt;UINT:wlan_idx&gt; wlan_dev_mask &lt;HEX:wlan_dev_mask&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt; action &lt;UINT:action&gt; field &lt;UINT:field&gt;</code> | add action (port_mask, wlan_idx, wlan_dev_mask) |
| 315 | <code>rg set dot1xAccessCtrl port_mask &lt;HEX:portmask&gt; status ( enable &#124; disable )</code> | set 802.1X (on/off) (portmask) |
| 316 | <code>rg set dot1xAccessCtrl port_idx &lt;UINT:port&gt; status ( enable &#124; disable )</code> | set 802.1X (on/off) (port) |
| 317 | <code>rg set dot1xAccessFilter unblocking-mac-list ( add &#124; del ) mac &lt;MACADDR:mac&gt;</code> | set 802.1X (mac) |
| 318 | <code>rg set dot1xAccessFilter unblocking-mac-list ( del_all &#124; dump )</code> | set 802.1X |
| 319 | <code>rg set softwareIdleTime type &lt;UINT:type&gt; idleTime &lt;UINT:idleTime&gt;</code> | set configuration (type) |
| 320 | <code>rg get softwareIdleTime type &lt;UINT:type&gt;</code> | query configuration (type) |
| 321 | <code>rg set funcbasedMeter type &lt;UINT:type&gt; index &lt;UINT:funcbasedMeter_index&gt; state enable rate &lt;UINT:rate&gt; ifgInclude &lt;UINT:ifgInclude&gt;</code> | set IFG (type, rate) |
| 322 | <code>rg set funcbasedMeter type &lt;UINT:type&gt; index &lt;UINT:funcbasedMeter_index&gt; state disable</code> | set configuration (type) |
| 323 | <code>rg get funcbasedMeter all</code> | query configuration |
| 324 | <code>rg get funcbasedMeter type &lt;UINT:type&gt; all</code> | query configuration (type) |
| 325 | <code>rg get funcbasedMeter type &lt;UINT:type&gt; index &lt;UINT:funcbasedMeter_index&gt;</code> | query configuration (type) |
| 326 | <code>rg add wanAccessLimitUnlimit</code> | add configuration |
| 327 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; learningLimitNumber unlimit action &lt;UINT:action&gt;</code> | add action (port_mask, action) |
| 328 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt; action &lt;UINT:action&gt;</code> | add action (port_mask, action) |
| 329 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; wlan_idx &lt;UINT:wlan_idx&gt; wlan_dev_mask &lt;HEX:wlan_dev_mask&gt; learningLimitNumber unlimit action &lt;UINT:action&gt;</code> | add action (port_mask, wlan_idx, wlan_dev_mask) |
| 330 | <code>rg add wanAccessLimitPortMask port_mask &lt;HEX:port_mask&gt; wlan_idx &lt;UINT:wlan_idx&gt; wlan_dev_mask &lt;HEX:wlan_dev_mask&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt; action &lt;UINT:action&gt;</code> | add action (port_mask, wlan_idx, wlan_dev_mask) |
| 331 | <code>rg add wanAccessLimitCategory category &lt;UINT:category&gt; learningLimitNumber unlimit action &lt;UINT:action&gt;</code> | add action (category, action) |
| 332 | <code>rg add wanAccessLimitCategory category &lt;UINT:category&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt; action &lt;UINT:action&gt;</code> | add action (category, action) |
| 333 | <code>rg set wanAccessLimitCategory mac &lt;MACADDR:mac&gt; category &lt;UINT:category&gt;</code> | set configuration (mac, category) |
| 334 | <code>rg get wanAccessLimitPortMask</code> | query configuration |
| 335 | <code>rg get wanAccessLimitCategory category &lt;UINT:category&gt;</code> | query configuration (category) |
| 336 | <code>rg get wanAccessLimitCategory mac &lt;MACADDR:mac&gt;</code> | query configuration (mac) |
| 337 | <code>rg set softwareSourceAddrLearningLimit learningLimitNumber &lt;UINT:learningLimitNumber&gt; action &lt;UINT:action&gt;</code> | set action (action) |
| 338 | <code>rg set softwareSourceAddrLearningLimit learningLimitNumber unlimit action &lt;UINT:action&gt;</code> | set action (action) |
| 339 | <code>rg add softwareSourceAddrLearningLimit port_idx &lt;UINT:port_idx&gt;</code> | add port (port_idx) |
| 340 | <code>rg add softwareSourceAddrLearningLimit wlan_idx &lt;UINT:wlan_idx&gt; device_idx &lt;UINT:device_idx&gt;</code> | add configuration (wlan_idx, device_idx) |
| 341 | <code>rg get softwareSourceAddrLearningLimit port_idx &lt;UINT:port_idx&gt;</code> | query port (port_idx) |
| 342 | <code>rg get softwareSourceAddrLearningLimit wlan_idx &lt;UINT:wlan_idx&gt; device_idx &lt;UINT:device_idx&gt;</code> | query configuration (wlan_idx, device_idx) |
| 343 | <code>rg get softwareSourceAddrLearningLimit port_idx all</code> | query port |
| 344 | <code>rg set phyPortForceAbility force_disable_phy &lt;UINT:force_disable_phy&gt; valid &lt;UINT:valid&gt; speed &lt;UINT:speed&gt; duplex &lt;UINT:duplex&gt; flowCtrl &lt;UINT:flowCtrl&gt;</code> | set configuration (force_disable_phy, valid, speed) |
| 345 | <code>rg set phyPortForceAbility force_disable_phy &lt;UINT:force_disable_phy&gt; valid &lt;UINT:valid&gt; speed &lt;UINT:speed&gt; duplex &lt;UINT:duplex&gt; flowCtrl &lt;UINT:flowCtrl&gt; fc &lt;UINT:fc&gt; asym_fc &lt;UINT:asym_fc&gt;</code> | set configuration (force_disable_phy, valid, speed) |
| 346 | <code>rg add phyPortForceAbility port_idx &lt;UINT:port_idx&gt;</code> | add port (port_idx) |
| 347 | <code>rg get phyPortForceAbility port_idx &lt;UINT:port&gt;</code> | query port (port) |
| 348 | <code>rg add cpuPortForceTrafficCtrl tx_fc_state &lt;UINT:tx_fc_state&gt; rx_fc_state &lt;UINT:rx_fc_state&gt;</code> | add configuration (tx_fc_state, rx_fc_state) |
| 349 | <code>rg get cpuPortForceTrafficCtrl</code> | query configuration |
| 350 | <code>rg set portMirror monitorPort &lt;UINT:monitorPort&gt; enabledPortMask &lt;HEX:enabledPortMask&gt; direct &lt;UINT:direct&gt;</code> | set LED (direct) |
| 351 | <code>rg add portMirror entry</code> | add entry |
| 352 | <code>rg get portMirror port &lt;UINT:port&gt;</code> | query port (port) |
| 353 | <code>rg add portEgrBandwidthCtrlRate port &lt;UINT:port&gt; rate &lt;UINT:rate&gt;</code> | add port (port, rate) |
| 354 | <code>rg add portIgrBandwidthCtrlRate port &lt;UINT:port&gt; rate &lt;UINT:rate&gt;</code> | add port (port, rate) |
| 355 | <code>rg get portEgrBandwidthCtrlRate port &lt;UINT:port&gt;</code> | query port (port) |
| 356 | <code>rg get portIgrBandwidthCtrlRate port &lt;UINT:port&gt;</code> | query port (port) |
| 357 | <code>rg show upnpConnection</code> | show configuration |
| 358 | <code>rg clear upnpConnection</code> | clear configuration |
| 359 | <code>rg add upnpConnection entry</code> | add entry |
| 360 | <code>rg get upnpConnection entry &lt;UINT:entry_index&gt;</code> | query entry (entry_index) |
| 361 | <code>rg del upnpConnection entry &lt;UINT:entry_index&gt;</code> | delete entry (entry_index) |
| 362 | <code>rg set upnpConnection is_tcp &lt;UINT:is_tcp&gt; valid &lt;UINT:valid&gt; wan_intf_idx &lt;UINT:wan_intf_idx&gt; gateway_port &lt;UINT:gateway_port&gt; local_ip &lt;IPV4ADDR:local_ip&gt; local_port &lt;UINT:local_port&gt; limit_remote_ip &lt;UINT:limit_remote_ip&gt; limit_remote_port &lt;UINT:limit_remote_port&gt; remote_ip &lt;IPV4ADDR:remote_ip&gt; remote_port &lt;UINT:remote_port&gt; type &lt;UINT:type&gt; timeout &lt;UINT:timeout&gt;</code> | set port (is_tcp, valid, wan_intf_idx) |
| 363 | <code>rg set dmzHost enabled &lt;UINT:enabled&gt; private_ip &lt;IPV4ADDR:private_ip&gt;</code> | set LED (enabled, private_ip) |
| 364 | <code>rg set dmzHost enabled &lt;UINT:enabled&gt; ipversion &lt;UINT:ipversion&gt; private_ip &lt;IPV4ADDR:private_ip&gt; private_ipv6 &lt;IPV6ADDR:private_ipv6&gt;</code> | set version (enabled, ipversion, private_ip) |
| 365 | <code>rg add dmzHost wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | add configuration (wan_intf_idx) |
| 366 | <code>rg get dmzHost wan_intf_idx &lt;UINT:wan_intf_idx&gt;</code> | query configuration (wan_intf_idx) |
| 367 | <code>rg show stormControl</code> | show storm |
| 368 | <code>rg clear stormControl</code> | clear storm |
| 369 | <code>rg add stormControl entry</code> | add storm |
| 370 | <code>rg get stormControl entry &lt;UINT:entry_index&gt;</code> | query storm (entry_index) |
| 371 | <code>rg del stormControl entry &lt;UINT:entry_index&gt;</code> | delete storm (entry_index) |
| 372 | <code>rg set stormControl valid &lt;UINT:valid&gt; port &lt;UINT:port&gt; stormType &lt;UINT:stormType&gt; meterIdx &lt;UINT:meterIdx&gt;</code> | set storm (valid, port) |
| 373 | <code>rg add shareMeter index &lt;UINT:index&gt; rate &lt;UINT:rate&gt; ifgInclude &lt;UINT:ifgInclude&gt;</code> | add IFG (index, rate) |
| 374 | <code>rg add shareMeter index &lt;UINT:index&gt; rate &lt;UINT:rate&gt; ifgInclude &lt;UINT:ifgInclude&gt; meterMode &lt;UINT:meterMode&gt;</code> | add IFG (index, rate) |
| 375 | <code>rg get shareMeter index &lt;UINT:index&gt;</code> | query configuration (index) |
| 376 | <code>rg add aclLogCounter index &lt;UINT:index&gt; type &lt;UINT:type&gt; mode &lt;UINT:mode&gt;</code> | add mode (index, type, mode) |
| 377 | <code>rg get aclLogCounter index &lt;UINT:index&gt;</code> | query configuration (index) |
| 378 | <code>rg show logCounter index &lt;UINT:index&gt;</code> | show log (index) |
| 379 | <code>rg clear logCounter index &lt;UINT:index&gt;</code> | clear log (index) |
| 380 | <code>rg get flowMibCounter index &lt;UINT:index&gt;</code> | query configuration (index) |
| 381 | <code>rg clear flowMibCounter index &lt;UINT:index&gt;</code> | clear configuration (index) |
| 382 | <code>rg add qosStrictPriorityOrWeightFairQueue q_weight_0 &lt;UINT:q_weight_0&gt; q_weight_1 &lt;UINT:q_weight_1&gt; q_weight_2 &lt;UINT:q_weight_2&gt; q_weight_3 &lt;UINT:q_weight_3&gt; q_weight_4 &lt;UINT:q_weight_4&gt; q_weight_5 &lt;UINT:q_weight_5&gt; q_weight_6 &lt;UINT:q_weight_6&gt; q_weight_7 &lt;UINT:q_weight_7&gt; port &lt;UINT:port&gt;</code> | add port (q_weight_0, q_weight_1, q_weight_2) |
| 383 | <code>rg get qosStrictPriorityOrWeightFairQueue port &lt;UINT:port&gt;</code> | query port (port) |
| 384 | <code>rg add qosInternalPriMapToQueueId intPri &lt;UINT:intPri&gt; queueId &lt;UINT:queueId&gt;</code> | add QoS |
| 385 | <code>rg get qosInternalPriMapToQueueId</code> | query QoS |
| 386 | <code>rg add qosInternalPriDecisionByWeight weight_of_portBased &lt;UINT:weight_of_portBased&gt; weight_of_dot1q &lt;UINT:weight_of_dot1q&gt; weight_of_dscp &lt;UINT:weight_of_dscp&gt; weight_of_acl &lt;UINT:weight_of_acl&gt; weight_of_lutFwd &lt;UINT:weight_of_lutFwd&gt;  weight_of_saBaed &lt;UINT:weight_of_saBaed&gt; weight_of_vlanBased &lt;UINT:weight_of_vlanBased&gt; weight_of_svlanBased &lt;UINT:weight_of_svlanBased&gt; weight_of_l4Based &lt;UINT:weight_of_l4Based&gt;</code> | add port (weight_of_dot1q, weight_of_dscp, weight_of_acl) |
| 387 | <code>rg get qosInternalPriDecisionByWeight</code> | query QoS |
| 388 | <code>rg add qosDscpRemapToInternalPri dscp &lt;UINT:dscp&gt; intPri &lt;UINT:intPri&gt;</code> | add QoS (dscp) |
| 389 | <code>rg get qosDscpRemapToInternalPri</code> | query QoS |
| 390 | <code>rg add qosPortBasedPriority port &lt;UINT:port&gt; intPri &lt;UINT:intPri&gt;</code> | add port (port) |
| 391 | <code>rg get qosPortBasedPriority</code> | query QoS |
| 392 | <code>rg add qosDot1pPriRemapToInternalPri dot1p &lt;UINT:dot1p&gt; intPri &lt;UINT:intPri&gt;</code> | add QoS (dot1p) |
| 393 | <code>rg get qosDot1pPriRemapToInternalPri</code> | query QoS |
| 394 | <code>rg add qosDscpRemarkEgressPortEnableAndSrcSelect port &lt;UINT:port&gt; enabled &lt;UINT:enabled&gt; source_select &lt;UINT:source_select&gt;</code> | add LED (port, enabled, source_select) |
| 395 | <code>rg get qosDscpRemarkEgressPortEnableAndSrcSelect</code> | query QoS |
| 396 | <code>rg add qosDscpRemarkByInternalPri intPri &lt;UINT:intPri&gt; remark_dscp &lt;UINT:remark_dscp&gt;</code> | add QoS (remark_dscp) |
| 397 | <code>rg get qosDscpRemarkByInternalPri</code> | query QoS |
| 398 | <code>rg add qosDscpRemarkByDscp dscp &lt;UINT:dscp&gt; remark_dscp &lt;UINT:remark_dscp&gt;</code> | add QoS (dscp, remark_dscp) |
| 399 | <code>rg get qosDscpRemarkByDscp</code> | query QoS |
| 400 | <code>rg add qosDot1pPriRemarkByInternalPriEgressPortEnable port &lt;UINT:port&gt; enabled &lt;UINT:enabled&gt;</code> | add LED (port, enabled) |
| 401 | <code>rg get qosDot1pPriRemarkByInternalPriEgressPortEnable</code> | query QoS |
| 402 | <code>rg add qosDot1pPriRemarkByInternalPri intPri &lt;UINT:intPri&gt; dot1p &lt;UINT:dot1p&gt;</code> | add QoS (dot1p) |
| 403 | <code>rg get qosDot1pPriRemarkByInternalPri</code> | query QoS |
| 404 | <code>rg show multicastFlow</code> | show configuration |
| 405 | <code>rg clear multicastFlow</code> | clear configuration |
| 406 | <code>rg add multicastFlow entry</code> | add entry |
| 407 | <code>rg get multicastFlow entry &lt;UINT:flow_idx&gt;</code> | query entry (flow_idx) |
| 408 | <code>rg del multicastFlow entry &lt;UINT:flow_idx&gt;</code> | delete entry (flow_idx) |
| 409 | <code>rg set multicastFlow multicast_ipv4_addr &lt;IPV4ADDR:multicast_ipv4_addr&gt; multicast_ipv6_addr &lt;IPV6ADDR:multicast_ipv6_addr&gt; isIPv6 &lt;UINT:isIPv6&gt; port_mask &lt;HEX:port_mask&gt;</code> | set port (multicast_ipv4_addr, multicast_ipv6_addr, port_mask) |
| 410 | <code>rg set multicastFlow multicast_ipv4_addr &lt;IPV4ADDR:multicast_ipv4_addr&gt;  includeMode includeSip &lt;IPV4ADDR:includeSip&gt; port_mask &lt;HEX:port_mask&gt; enRouting &lt;UINT:enRouting&gt;</code> | set port (multicast_ipv4_addr, port_mask) |
| 411 | <code>rg set multicastFlow multicast_ipv4_addr &lt;IPV4ADDR:multicast_ipv4_addr&gt;  excludeMode excludeSip &lt;IPV4ADDR:includeSip&gt; port_mask &lt;HEX:port_mask&gt; enRouting &lt;UINT:enRouting&gt;</code> | set port (multicast_ipv4_addr, port_mask) |
| 412 | <code>rg set multicastFlow multicast_ipv4_addr &lt;IPV4ADDR:multicast_ipv4_addr&gt; multicast_ipv6_addr &lt;IPV6ADDR:multicast_ipv6_addr&gt; isIPv6 &lt;UINT:isIPv6&gt; port_mask &lt;HEX:port_mask&gt; isIVL &lt;UINT:isIVL&gt; vlanId &lt;UINT:vlanId&gt;</code> | set port (multicast_ipv4_addr, multicast_ipv6_addr, port_mask) |
| 413 | <code>rg get portStatus port &lt;UINT:port_idx&gt;</code> | query port (port_idx) |
| 414 | <code>rg add svlanTpid &lt;HEX:tpid&gt;</code> | add SVLAN (tpid) |
| 415 | <code>rg get svlanTpid</code> | query SVLAN |
| 416 | <code>rg add svlanTpid2 &lt;HEX:tpid&gt;</code> | add SVLAN (tpid) |
| 417 | <code>rg get svlanTpid2</code> | query SVLAN |
| 418 | <code>rg add svlanTpid2_enable &lt;UINT:enable&gt;</code> | add SVLAN (enable) |
| 419 | <code>rg get svlanTpid2_enable</code> | query SVLAN |
| 420 | <code>rg add svlanServicePort port &lt;UINT:port&gt; enable &lt;UINT:enable&gt;</code> | add port (port, enable) |
| 421 | <code>rg get svlanServicePort port &lt;UINT:port&gt;</code> | query port (port) |
| 422 | <code>rg get pppoeInterfaceIdleTime interfaceIdx &lt;UINT:interfaceIdx&gt;</code> | query configuration |
| 423 | <code>rg show gatewayServicePort</code> | show configuration |
| 424 | <code>rg clear gatewayServicePort</code> | clear configuration |
| 425 | <code>rg add gatewayServicePort entry</code> | add entry |
| 426 | <code>rg get gatewayServicePort entry &lt;UINT:idx&gt;</code> | query entry (idx) |
| 427 | <code>rg del gatewayServicePort entry &lt;UINT:idx&gt;</code> | delete entry (idx) |
| 428 | <code>rg set gatewayServicePort valid &lt;UINT:valid&gt; port_number &lt;UINT:port_number&gt; type &lt;UINT:type&gt;</code> | set port (valid, port_number, type) |
| 429 | <code>rg clear naptFilterAndQos</code> | clear configuration |
| 430 | <code>rg show naptFilterAndQos</code> | show configuration |
| 431 | <code>rg set naptFilterAndQos direction &lt;UINT:direction&gt;</code> | set configuration (direction) |
| 432 | <code>rg set naptFilterAndQos followDirectionMatch &lt;UINT:followDirectionMatch&gt;</code> | set configuration |
| 433 | <code>rg set naptFilterAndQos pattern ingress_src_ipv4_addr &lt;IPV4ADDR:ingress_src_ipv4_addr&gt;</code> | set ingress (ingress_src_ipv4_addr) |
| 434 | <code>rg set naptFilterAndQos pattern egress_src_ipv4_addr &lt;IPV4ADDR:egress_src_ipv4_addr&gt;</code> | set egress (egress_src_ipv4_addr) |
| 435 | <code>rg set naptFilterAndQos pattern ingress_dest_ipv4_addr &lt;IPV4ADDR:ingress_dest_ipv4_addr&gt;</code> | set ingress (ingress_dest_ipv4_addr) |
| 436 | <code>rg set naptFilterAndQos pattern egress_dest_ipv4_addr &lt;IPV4ADDR:egress_dest_ipv4_addr&gt;</code> | set egress (egress_dest_ipv4_addr) |
| 437 | <code>rg set naptFilterAndQos pattern ingress_src_l4_port &lt;UINT:ingress_src_l4_port&gt;</code> | set ingress (ingress_src_l4_port) |
| 438 | <code>rg set naptFilterAndQos pattern egress_src_l4_port &lt;UINT:egress_src_l4_port&gt;</code> | set egress (egress_src_l4_port) |
| 439 | <code>rg set naptFilterAndQos pattern ingress_dest_l4_port &lt;UINT:ingress_dest_l4_port&gt;</code> | set ingress (ingress_dest_l4_port) |
| 440 | <code>rg set naptFilterAndQos pattern egress_dest_l4_port &lt;UINT:egress_dest_l4_port&gt;</code> | set egress (egress_dest_l4_port) |
| 441 | <code>rg set naptFilterAndQos pattern ingress_l4_protocal &lt;UINT:ingress_l4_protocal&gt;</code> | set ingress (ingress_l4_protocal) |
| 442 | <code>rg set naptFilterAndQos weight &lt;UINT:weight&gt;</code> | set configuration (weight) |
| 443 | <code>rg set naptFilterAndQos pattern ingress_src_ipv4_addr_range ingress_src_ipv4_addr_range_start &lt;IPV4ADDR:ingress_src_ipv4_addr_range_start&gt; ingress_src_ipv4_addr_range_end &lt;IPV4ADDR:ingress_src_ipv4_addr_range_end&gt;</code> | set ingress (ingress_src_ipv4_addr_range_start, ingress_src_ipv4_addr_range_end) |
| 444 | <code>rg set naptFilterAndQos pattern ingress_dest_ipv4_addr_range ingress_dest_ipv4_addr_range_start &lt;IPV4ADDR:ingress_dest_ipv4_addr_range_start&gt; ingress_dest_ipv4_addr_range_end &lt;IPV4ADDR:ingress_dest_ipv4_addr_range_end&gt;</code> | set ingress (ingress_dest_ipv4_addr_range_start, ingress_dest_ipv4_addr_range_end) |
| 445 | <code>rg set naptFilterAndQos pattern ingress_src_l4_port_range ingress_src_l4_port_range_start &lt;UINT:ingress_src_l4_port_range_start&gt; ingress_src_l4_port_range_end &lt;UINT:ingress_src_l4_port_range_end&gt;</code> | set ingress (ingress_src_l4_port_range_start, ingress_src_l4_port_range_end) |
| 446 | <code>rg set naptFilterAndQos pattern ingress_dest_l4_port_range ingress_dest_l4_port_range_start &lt;UINT:ingress_dest_l4_port_range_start&gt; ingress_dest_l4_port_range_end &lt;UINT:ingress_dest_l4_port_range_end&gt;</code> | set ingress (ingress_dest_l4_port_range_start, ingress_dest_l4_port_range_end) |
| 447 | <code>rg set naptFilterAndQos pattern egress_src_ipv4_addr_range egress_src_ipv4_addr_range_start &lt;IPV4ADDR:egress_src_ipv4_addr_range_start&gt; egress_src_ipv4_addr_range_end &lt;IPV4ADDR:egress_src_ipv4_addr_range_end&gt;</code> | set egress (egress_src_ipv4_addr_range_start, egress_src_ipv4_addr_range_end) |
| 448 | <code>rg set naptFilterAndQos pattern egress_dest_ipv4_addr_range egress_dest_ipv4_addr_range_start &lt;IPV4ADDR:egress_dest_ipv4_addr_range_start&gt; egress_dest_ipv4_addr_range_end &lt;IPV4ADDR:egress_dest_ipv4_addr_range_end&gt;</code> | set egress (egress_dest_ipv4_addr_range_start, egress_dest_ipv4_addr_range_end) |
| 449 | <code>rg set naptFilterAndQos pattern egress_src_l4_port_range egress_src_l4_port_range_start &lt;UINT:egress_src_l4_port_range_start&gt; egress_src_l4_port_range_end &lt;UINT:egress_src_l4_port_range_end&gt;</code> | set egress (egress_src_l4_port_range_start, egress_src_l4_port_range_end) |
| 450 | <code>rg set naptFilterAndQos pattern egress_dest_l4_port_range egress_dest_l4_port_range_start &lt;UINT:egress_dest_l4_port_range_start&gt; egress_dest_l4_port_range_end &lt;UINT:egress_dest_l4_port_range_end&gt;</code> | set egress (egress_dest_l4_port_range_start, egress_dest_l4_port_range_end) |
| 451 | <code>rg set naptFilterAndQos pattern ingress_smac &lt;MACADDR:ingress_mac&gt;</code> | set ingress (ingress_mac) |
| 452 | <code>rg set naptFilterAndQos pattern egress_dmac &lt;MACADDR:egress_dmac&gt;</code> | set egress (egress_dmac) |
| 453 | <code>rg set naptFilterAndQos action assign_priority &lt;UINT:assign_priority&gt;</code> | set action (assign_priority) |
| 454 | <code>rg set naptFilterAndQos action rate_limit &lt;UINT:rate_limit&gt;</code> | set action (rate_limit) |
| 455 | <code>rg set naptFilterAndQos action sw_trap_to_ps</code> | set action |
| 456 | <code>rg set naptFilterAndQos action sw_copy_to_ps &lt;UINT:num_copies&gt;</code> | set action (num_copies) |
| 457 | <code>rg set naptFilterAndQos action drop</code> | set action |
| 458 | <code>rg set naptFilterAndQos action permit</code> | set action |
| 459 | <code>rg set naptFilterAndQos action packet_count</code> | set action |
| 460 | <code>rg set naptFilterAndQos action byte_count</code> | set action |
| 461 | <code>rg set naptFilterAndQos ruleType &lt;UINT:ruleType&gt;</code> | set rule |
| 462 | <code>rg add naptFilterAndQos entry</code> | add entry |
| 463 | <code>rg del naptFilterAndQos entry &lt;UINT:entry_index&gt;</code> | delete entry (entry_index) |
| 464 | <code>rg get naptFilterAndQos entry &lt;UINT:entry_index&gt;</code> | query entry (entry_index) |
| 465 | <code>rg set stpBlockingPortmask port_mask &lt;HEX:portmask&gt;</code> | set port (portmask) |
| 466 | <code>rg get stpBlockingPortmask</code> | query spanning tree |
| 467 | <code>rg show gponDsBcFilter</code> | show PON |
| 468 | <code>rg clear gponDsBcFilter</code> | clear PON |
| 469 | <code>rg set gponDsBcFilter module &lt;UINT:enable&gt;</code> | set PON (enable) |
| 470 | <code>rg get gponDsBcFilter entry &lt;UINT:entry_index&gt;</code> | query entry (entry_index) |
| 471 | <code>rg del gponDsBcFilter entry &lt;UINT:entry_index&gt;</code> | delete entry (entry_index) |
| 472 | <code>rg del gponDsBcFilter entry all</code> | delete entry |
| 473 | <code>rg add gponDsBcFilter entry</code> | add entry |
| 474 | <code>rg add gponDsBcFilter entry &lt;UINT:entry_index&gt;</code> | add entry (entry_index) |
| 475 | <code>rg set gponDsBcFilter pattern ingress_stream_id &lt;UINT:ingress_stream_id&gt;</code> | set ingress (ingress_stream_id) |
| 476 | <code>rg set gponDsBcFilter pattern ingress_stagIf &lt;UINT:ingress_stagIf&gt;</code> | set ingress |
| 477 | <code>rg set gponDsBcFilter pattern ingress_ctagIf &lt;UINT:ingress_ctagIf&gt;</code> | set ingress |
| 478 | <code>rg set gponDsBcFilter pattern ingress_stag_svid &lt;UINT:ingress_stag_svid&gt;</code> | set ingress (ingress_stag_svid) |
| 479 | <code>rg set gponDsBcFilter pattern ingress_ctag_cvid &lt;UINT:ingress_ctag_cvid&gt;</code> | set ingress (ingress_ctag_cvid) |
| 480 | <code>rg set gponDsBcFilter pattern egress_portmask &lt;HEX:egress_portmask&gt;</code> | set egress (egress_portmask) |
| 481 | <code>rg set gponDsBcFilter action tag_decision &lt;UINT:tag_decision&gt; tag_cvid &lt;UINT:tag_cvid&gt; tag_cpri &lt;UINT:tag_cpri&gt;</code> | set action (tag_decision, tag_cvid, tag_cpri) |
| 482 | <code>rg set gponDsBcFilter action action_type &lt;UINT:action_type&gt;</code> | set action (action_type) |
| 483 | <code>rg set gponDsBcFilter action stag_decision &lt;UINT:stag_decision&gt; tag_svid &lt;UINT:tag_svid&gt; tag_spri &lt;UINT:tag_spri&gt;</code> | set action (stag_decision, tag_svid, tag_spri) |
| 484 | <code>rg del interfaceMibCounter index &lt;UINT:index&gt;</code> | delete configuration (index) |
| 485 | <code>rg get interfaceMibCounter index &lt;UINT:index&gt;</code> | query configuration (index) |
| 486 | <code>rg set redirectHttpAll disable</code> | set configuration |
| 487 | <code>rg set redirectHttpAll enable &lt;INT:enable&gt; pushweb &lt;STRING:pushweb&gt;</code> | set configuration (enable, pushweb) |
| 488 | <code>rg set redirectHttpAll enable &lt;INT:enable&gt; count &lt;INT:count&gt; pushweb &lt;STRING:pushweb&gt;</code> | set configuration (enable, count, pushweb) |
| 489 | <code>rg get redirectHttpAll</code> | query configuration |
| 490 | <code>rg add redirectHttpURL url &lt;STRING:url&gt; dst_url &lt;STRING:dst_url&gt; count &lt;INT:count&gt;</code> | add configuration (url, dst_url, count) |
| 491 | <code>rg del redirectHttpURL url &lt;STRING:url&gt;</code> | delete configuration (url) |
| 492 | <code>rg add redirectHttpWhiteList url &lt;STRING:url&gt; keyword &lt;STRING:keyword&gt;</code> | add configuration (url, keyword) |
| 493 | <code>rg del redirectHttpWhiteList url &lt;STRING:url&gt; keyword &lt;STRING:keyword&gt;</code> | delete configuration (url, keyword) |
| 494 | <code>rg set redirectHttpRsp disable</code> | set configuration |
| 495 | <code>rg set redirectHttpRsp enable &lt;INT:enable&gt; statusCode &lt;INT:statusCode&gt; url &lt;STRING:url&gt;</code> | set configuration (enable, url) |
| 496 | <code>rg get redirectHttpRsp</code> | query configuration |
| 497 | <code>rg set redirectHttpCount disable</code> | set configuration |
| 498 | <code>rg set redirectHttpCount enable &lt;INT:enable&gt; pushweb &lt;STRING:pushweb&gt;</code> | set configuration (enable, pushweb) |
| 499 | <code>rg set redirectHttpCount enable &lt;INT:enable&gt; count &lt;INT:count&gt; pushweb &lt;STRING:pushweb&gt;</code> | set configuration (enable, count, pushweb) |
| 500 | <code>rg set redirectHttpCount enable &lt;INT:enable&gt; count &lt;INT:count&gt; denialSec &lt;INT:denialSec&gt; pushweb &lt;STRING:pushweb&gt;</code> | set configuration (enable, count, pushweb) |
| 501 | <code>rg get redirectHttpCount</code> | query configuration |
| 502 | <code>rg set hostPoliceControl index &lt;UINT:index&gt; mac &lt;MACADDR:mac&gt; mibCountCtrl &lt;UINT:mibCountCtrl&gt; unLimit</code> | set configuration (index, mac) |
| 503 | <code>rg set hostPoliceControl index &lt;UINT:index&gt; mac &lt;MACADDR:mac&gt; mibCountCtrl &lt;UINT:mibCountCtrl&gt; limitMeterIdx &lt;UINT:limitMeterIdx&gt; ingressLimitCtrl &lt;UINT:ingressLimitCtrl&gt; egressLimitCtrl &lt;UINT:egressLimitCtrl&gt;</code> | set ingress (index, mac) |
| 504 | <code>rg get hostPoliceControl index &lt;UINT:index&gt;</code> | query configuration (index) |
| 505 | <code>rg del hostPoliceLogging index &lt;UINT:index&gt;</code> | delete configuration (index) |
| 506 | <code>rg get hostPoliceLogging index &lt;UINT:index&gt;</code> | query configuration (index) |
| 507 | <code>rg add staticRoute ip &lt;IPV4ADDR:ip&gt; mask &lt;IPV4ADDR:mask&gt; nexthop &lt;IPV4ADDR:nexthop&gt; nexthopMac &lt;MACADDR:nexthopMac&gt; port &lt;UINT:port&gt;</code> | add port (ip, mask, nexthop) |
| 508 | <code>rg add staticRoute ip &lt;IPV4ADDR:ip&gt; mask &lt;IPV4ADDR:mask&gt; nexthop &lt;IPV4ADDR:nexthop&gt; nexthopMac autolearn</code> | add configuration (ip, mask, nexthop) |
| 509 | <code>rg add staticRoute ip &lt;IPV4ADDR:ip&gt; mask &lt;IPV4ADDR:mask&gt; localRouteNetif &lt;UINT:localRouteNetif&gt;</code> | add configuration (ip, mask) |
| 510 | <code>rg add staticRoute ip &lt;IPV4ADDR:ip&gt; mask &lt;IPV4ADDR:mask&gt; localRouteNetif &lt;UINT:localRouteNetif&gt; excludeSubnet</code> | add configuration (ip, mask) |
| 511 | <code>rg add staticRoute ipv6 &lt;IPV6ADDR:ipv6&gt; mask-length &lt;UINT:mask_length&gt; nexthop &lt;IPV6ADDR:nexthop&gt; nexthopMac &lt;MACADDR:nexthopMac&gt; port &lt;UINT:port&gt;</code> | add port (ipv6, mask_length, nexthop) |
| 512 | <code>rg add staticRoute ipv6 &lt;IPV6ADDR:ipv6&gt; mask-length &lt;UINT:mask_length&gt; nexthop &lt;IPV6ADDR:nexthop&gt; nexthopMac &lt;MACADDR:nexthopMac&gt; port &lt;UINT:port&gt; nexthopNetif &lt;UINT:nexthopNetif&gt;</code> | add port (ipv6, mask_length, nexthop) |
| 513 | <code>rg add staticRoute ipv6 &lt;IPV6ADDR:ipv6&gt; mask-length &lt;UINT:mask_length&gt; nexthop &lt;IPV6ADDR:nexthop&gt; nexthopMac autolearn</code> | add configuration (ipv6, mask_length, nexthop) |
| 514 | <code>rg add staticRoute ipv6 &lt;IPV6ADDR:ipv6&gt; mask-length &lt;UINT:mask_length&gt; nexthop &lt;IPV6ADDR:nexthop&gt; nexthopMac autolearn nexthopNetif &lt;UINT:nexthopNetif&gt;</code> | add configuration (ipv6, mask_length, nexthop) |
| 515 | <code>rg add staticRoute ipv6 &lt;IPV6ADDR:ipv6&gt; mask-length &lt;UINT:mask_length&gt; localRouteNetif &lt;UINT:localRouteNetif&gt;</code> | add configuration (ipv6, mask_length) |
| 516 | <code>rg del staticRoute index &lt;UINT:index&gt;</code> | delete configuration (index) |
| 517 | <code>rg get staticRoute index &lt;UINT:index&gt;</code> | query configuration (index) |
| 518 | <code>rg add groupMacLimit port_mask &lt;HEX:port_mask&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt;</code> | add port (port_mask) |
| 519 | <code>rg add groupMacLimit port_mask &lt;HEX:port_mask&gt; wlan_idx &lt;UINT:wlan_idx&gt; wlan_dev_mask &lt;HEX:wlan_dev_mask&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt;</code> | add port (port_mask, wlan_idx, wlan_dev_mask) |
| 520 | <code>rg add groupMacLimit unlimit</code> | add configuration |
| 521 | <code>rg get groupMacLimit</code> | query configuration |
| 522 | <code>rg add vlanGroupMacLimit port &lt;UINT:port&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt;</code> | add port (port) |
| 523 | <code>rg set vlanGroupMacLimit groupIndex &lt;UINT:groupIndex&gt; vlan &lt;UINT:vlanId&gt;</code> | set VLAN |
| 524 | <code>rg set vlanGroupMacLimit groupIndex &lt;UINT:groupIndex&gt; vlan untag</code> | set VLAN |
| 525 | <code>rg set vlanGroupMacLimit groupIndex &lt;UINT:groupIndex&gt; learningLimitNumber &lt;UINT:learningLimitNumber&gt;</code> | set VLAN |
| 526 | <code>rg get vlanGroupMacLimit groupIndex &lt;UINT:groupIndex&gt;</code> | query VLAN |
| 527 | <code>rg del vlanGroupMacLimit groupIndex &lt;UINT:groupIndex&gt; vlan &lt;UINT:vlanId&gt;</code> | delete VLAN |
| 528 | <code>rg del vlanGroupMacLimit groupIndex &lt;UINT:groupIndex&gt; vlan untag</code> | delete VLAN |
| 529 | <code>rg del vlanGroupMacLimit groupIndex &lt;UINT:groupIndex&gt;</code> | delete VLAN |
| 530 | <code>rg find vlanGroupMacLimit port &lt;UINT:port&gt; vlan &lt;UINT:vlanId&gt;</code> | 执行 rg find vlanGroupMacLimit port <UINT:port> vlan <UINT:vlanId> |
| 531 | <code>rg find vlanGroupMacLimit port &lt;UINT:port&gt; vlan untag</code> | 执行 rg find vlanGroupMacLimit port <UINT:port> vlan untag |
| 532 | <code>rg add flowHiPriEntry ipv6 sipEn &lt;UINT:sipEn&gt; sip &lt;IPV6ADDR:sip&gt; dipEn &lt;UINT:dipEn&gt; dip &lt;IPV6ADDR:dip&gt; sportEn &lt;UINT:sportEn&gt; sport &lt;UINT:sport&gt; dportEn &lt;UINT:dportEn&gt; dport &lt;UINT:dport&gt; l4PortoEn &lt;UINT:l4PortoEn&gt; l4Porto &lt;UINT:l4Porto&gt;</code> | add port (sip, dip, sport) |
| 533 | <code>rg add flowHiPriEntry ipv6 sipEn &lt;UINT:sipEn&gt; sip &lt;IPV6ADDR:sip&gt; dipEn &lt;UINT:dipEn&gt; dip &lt;IPV6ADDR:dip&gt; sportEn &lt;UINT:sportEn&gt; sport &lt;UINT:sport&gt; dportEn &lt;UINT:dportEn&gt; dport &lt;UINT:dport&gt; l4PortoEn &lt;UINT:l4PortoEn&gt; l4Porto &lt;UINT:l4Porto&gt; assignFlowPriEn &lt;UINT:assignFlowPriEn&gt; flowPri &lt;UINT:flowPri&gt;</code> | add port (sip, dip, sport) |
| 534 | <code>rg add flowHiPriEntry ipv4  sipEn &lt;UINT:sipEn&gt; sip &lt;IPV4ADDR:sip&gt; dipEn &lt;UINT:dipEn&gt; dip &lt;IPV4ADDR:dip&gt; sportEn &lt;UINT:sportEn&gt; sport &lt;UINT:sport&gt; dportEn &lt;UINT:dportEn&gt; dport &lt;UINT:dport&gt; l4PortoEn &lt;UINT:l4PortoEn&gt; l4Porto &lt;UINT:l4Porto&gt;</code> | add port (sip, dip, sport) |
| 535 | <code>rg add flowHiPriEntry ipv4  sipEn &lt;UINT:sipEn&gt; sip &lt;IPV4ADDR:sip&gt; dipEn &lt;UINT:dipEn&gt; dip &lt;IPV4ADDR:dip&gt; sportEn &lt;UINT:sportEn&gt; sport &lt;UINT:sport&gt; dportEn &lt;UINT:dportEn&gt; dport &lt;UINT:dport&gt; l4PortoEn &lt;UINT:l4PortoEn&gt; l4Porto &lt;UINT:l4Porto&gt; assignFlowPriEn &lt;UINT:assignFlowPriEn&gt; flowPri &lt;UINT:flowPri&gt;</code> | add port (sip, dip, sport) |
| 536 | <code>rg del flowHiPriEntry index &lt;UINT:index&gt;</code> | delete configuration (index) |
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

Router-engine ACL for L3 traffic filtering and policy.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>rg show acl-filter</code> | show configuration |
| 2 | <code>rg clear acl-filter</code> | clear configuration |
| 3 | <code>rg add acl-filter entry</code> | add entry |
| 4 | <code>rg get acl-filter entry &lt;UINT:entry_index&gt;</code> | query entry (entry_index) |
| 5 | <code>rg del acl-filter entry &lt;UINT:entry_index&gt;</code> | delete entry (entry_index) |
| 6 | <code>rg set acl-filter fwding_type_and_direction &lt;UINT:fwding_type_and_direction&gt;</code> | set configuration (fwding_type_and_direction) |
| 7 | <code>rg set acl-filter acl_weight &lt;INT:acl_weight&gt;</code> | set configuration (acl_weight) |
| 8 | <code>rg set acl-filter pattern ingress_port_mask &lt;HEX:portmask&gt;</code> | set ingress (portmask) |
| 9 | <code>rg set acl-filter pattern ingress_dscp &lt;UINT:dscp&gt;</code> | set ingress (dscp) |
| 10 | <code>rg set acl-filter pattern ingress_tos &lt;UINT:tos&gt;</code> | set ingress (tos) |
| 11 | <code>rg set acl-filter pattern ingress_ipv6_dscp &lt;UINT:dscp&gt;</code> | set ingress (dscp) |
| 12 | <code>rg set acl-filter pattern ingress_ipv6_tc &lt;UINT:tc&gt;</code> | set ingress (tc) |
| 13 | <code>rg set acl-filter pattern ingress_intf_idx &lt;UINT:igr_intf&gt;</code> | set ingress (igr_intf) |
| 14 | <code>rg set acl-filter pattern egress_intf_idx &lt;UINT:egr_intf&gt;</code> | set egress (egr_intf) |
| 15 | <code>rg set acl-filter pattern ingress_stream_id &lt;UINT:stream_id&gt;</code> | set ingress (stream_id) |
| 16 | <code>rg set acl-filter pattern ingress_ipv4_tagif &lt;UINT:ingress_ipv4_tagif&gt;</code> | set ingress (ingress_ipv4_tagif) |
| 17 | <code>rg set acl-filter pattern ingress_ipv6_tagif &lt;UINT:ingress_ipv6_tagif&gt;</code> | set ingress (ingress_ipv6_tagif) |
| 18 | <code>rg set acl-filter pattern ingress_ethertype &lt;HEX:ethtype&gt;</code> | set ingress (ethtype) |
| 19 | <code>rg set acl-filter pattern ingress_ctag_vid &lt;UINT:vid&gt;</code> | set ingress (vid) |
| 20 | <code>rg set acl-filter pattern ingress_ctag_pri &lt;UINT:pri&gt;</code> | set ingress (pri) |
| 21 | <code>rg set acl-filter pattern ingress_ctag_cfi &lt;UINT:cfi&gt;</code> | set ingress (cfi) |
| 22 | <code>rg set acl-filter pattern egress_ctag_vid &lt;UINT:vid&gt;</code> | set egress (vid) |
| 23 | <code>rg set acl-filter pattern egress_ctag_vid_mask &lt;HEX:vid_mask&gt;</code> | set egress (vid_mask) |
| 24 | <code>rg set acl-filter pattern egress_ctag_pri &lt;UINT:pri&gt;</code> | set egress (pri) |
| 25 | <code>rg set acl-filter pattern egress_ip4mc_if &lt;UINT:egress_ip4mc_if&gt;</code> | set egress (egress_ip4mc_if) |
| 26 | <code>rg set acl-filter pattern egress_ip6mc_if &lt;UINT:egress_ip6mc_if&gt;</code> | set egress (egress_ip6mc_if) |
| 27 | <code>rg set acl-filter pattern ingress_smac &lt;MACADDR:smac&gt;</code> | set ingress (smac) |
| 28 | <code>rg set acl-filter pattern ingress_dmac &lt;MACADDR:dmac&gt;</code> | set ingress (dmac) |
| 29 | <code>rg set acl-filter pattern egress_smac &lt;MACADDR:smac&gt;</code> | set egress (smac) |
| 30 | <code>rg set acl-filter pattern egress_dmac &lt;MACADDR:dmac&gt;</code> | set egress (dmac) |
| 31 | <code>rg set acl-filter pattern ingress_src_ipv4_addr_start &lt;IPV4ADDR:igr_sip_low_bound&gt; ingress_src_ipv4_addr_end &lt;IPV4ADDR:igr_sip_up_bound&gt;</code> | set ingress (igr_sip_low_bound, igr_sip_up_bound) |
| 32 | <code>rg set acl-filter pattern ingress_dest_ipv4_addr_start  &lt;IPV4ADDR:igr_dip_low_bound&gt; ingress_dest_ipv4_addr_end  &lt;IPV4ADDR:igr_dip_up_bound&gt;</code> | set ingress (igr_dip_low_bound, igr_dip_up_bound) |
| 33 | <code>rg set acl-filter pattern ingress_src_ipv6_addr_start  &lt;IPV6ADDR:igr_sip6_low_bound&gt; ingress_src_ipv6_addr_end &lt;IPV6ADDR:igr_sip6_up_bound&gt;</code> | set ingress (igr_sip6_low_bound, igr_sip6_up_bound) |
| 34 | <code>rg set acl-filter pattern ingress_src_ipv6_addr  &lt;IPV6ADDR:ingress_src_ipv6_addr&gt;</code> | set ingress (ingress_src_ipv6_addr) |
| 35 | <code>rg set acl-filter pattern ingress_src_ipv6_addr_mask  &lt;IPV6ADDR:ingress_src_ipv6_addr_mask&gt;</code> | set ingress (ingress_src_ipv6_addr_mask) |
| 36 | <code>rg set acl-filter pattern ingress_dest_ipv6_addr_start &lt;IPV6ADDR:igr_dip6_low_bound&gt; ingress_dest_ipv6_addr_end &lt;IPV6ADDR:igr_sip6_up_bound&gt;</code> | set ingress (igr_dip6_low_bound, igr_sip6_up_bound) |
| 37 | <code>rg set acl-filter pattern ingress_dest_ipv6_addr  &lt;IPV6ADDR:ingress_dest_ipv6_addr&gt;</code> | set ingress (ingress_dest_ipv6_addr) |
| 38 | <code>rg set acl-filter pattern ingress_dest_ipv6_addr_mask  &lt;IPV6ADDR:ingress_dest_ipv6_addr_mask&gt;</code> | set ingress (ingress_dest_ipv6_addr_mask) |
| 39 | <code>rg set acl-filter pattern ingress_src_l4_port_start &lt;UINT:igr_l4sport_low_bound&gt; ingress_src_l4_port_end &lt;UINT:igr_l4sport_up_bound&gt;</code> | set ingress (igr_l4sport_low_bound, igr_l4sport_up_bound) |
| 40 | <code>rg set acl-filter pattern ingress_dest_l4_port_start &lt;UINT:igr_l4dport_low_bound&gt; ingress_dest_l4_port_end &lt;UINT:igr_l4dport_up_bound&gt;</code> | set ingress (igr_l4dport_low_bound, igr_l4dport_up_bound) |
| 41 | <code>rg set acl-filter pattern egress_src_ipv4_addr_start &lt;IPV4ADDR:egr_sip_low_bound&gt; egress_src_ipv4_addr_end &lt;IPV4ADDR:egr_sip_up_bound&gt;</code> | set egress (egr_sip_low_bound, egr_sip_up_bound) |
| 42 | <code>rg set acl-filter pattern egress_dest_ipv4_addr_start &lt;IPV4ADDR:egr_dip_low_bound&gt; egress_dest_ipv4_addr_end &lt;IPV4ADDR:egr_dip_up_bound&gt;</code> | set egress (egr_dip_low_bound, egr_dip_up_bound) |
| 43 | <code>rg set acl-filter pattern egress_src_l4_port_start &lt;UINT:egr_l4sport_low_bound&gt; egress_src_l4_port_end &lt;UINT:egr_l4sport_up_bound&gt;</code> | set egress (egr_l4sport_low_bound, egr_l4sport_up_bound) |
| 44 | <code>rg set acl-filter pattern egress_dest_l4_port_start &lt;UINT:egr_l4dport_low_bound&gt; egress_dest_l4_port_end &lt;UINT:igr_l4dport_up_bound&gt;</code> | set egress (egr_l4dport_low_bound, igr_l4dport_up_bound) |
| 45 | <code>rg set acl-filter pattern ingress_l4_protocal &lt;UINT:protocal&gt;</code> | set ingress (protocal) |
| 46 | <code>rg set acl-filter pattern ingress_l4_protocal_value &lt;HEX:protocal&gt;</code> | set ingress (protocal) |
| 47 | <code>rg set acl-filter pattern ingress_port_idx &lt;UINT:ingress_port_idx&gt;</code> | set ingress (ingress_port_idx) |
| 48 | <code>rg set acl-filter pattern egress_port_idx &lt;UINT:egress_port_idx&gt;</code> | set egress (egress_port_idx) |
| 49 | <code>rg set acl-filter pattern internal_pri &lt;UINT:internal_pri&gt;</code> | set configuration (internal_pri) |
| 50 | <code>rg set acl-filter pattern ingress_stag_vid &lt;UINT:ingress_stag_vid&gt;</code> | set ingress (ingress_stag_vid) |
| 51 | <code>rg set acl-filter pattern ingress_stag_pri &lt;UINT:ingress_stag_pri&gt;</code> | set ingress (ingress_stag_pri) |
| 52 | <code>rg set acl-filter pattern ingress_stag_dei &lt;UINT:ingress_stag_dei&gt;</code> | set ingress (ingress_stag_dei) |
| 53 | <code>rg set acl-filter pattern ingress_stagIf &lt;UINT:ingress_stagIf&gt;</code> | set ingress |
| 54 | <code>rg set acl-filter pattern ingress_ctagIf &lt;UINT:ingress_ctagIf&gt;</code> | set ingress |
| 55 | <code>rg set acl-filter pattern ingress_ipv6_flow_label &lt;UINT:ingress_ipv6_flow_label&gt;</code> | set ingress (ingress_ipv6_flow_label) |
| 56 | <code>rg set acl-filter pattern ingress_tcp_flags &lt;UINT:ingress_tcp_flags&gt;</code> | set ingress (ingress_tcp_flags) |
| 57 | <code>rg set acl-filter pattern ingress_tcp_flags_mask &lt;UINT:ingress_tcp_flags_mask&gt;</code> | set ingress (ingress_tcp_flags_mask) |
| 58 | <code>rg set acl-filter pattern ingress_packet_length_start &lt;UINT:ingress_packet_length_start&gt; ingress_packet_length_end &lt;UINT:ingress_packet_length_end&gt;</code> | set ingress (ingress_packet_length_start, ingress_packet_length_end) |
| 59 | <code>rg set acl-filter pattern ingress_wlanDevMask &lt;UINT:ingress_wlanDevMask&gt;</code> | set ingress |
| 60 | <code>rg set acl-filter pattern egress_wlanDevMask &lt;UINT:egress_wlanDevMask&gt;</code> | set egress |
| 61 | <code>rg set acl-filter pattern ingress_smac_mask &lt;MACADDR:smac_mask&gt;</code> | set ingress (smac_mask) |
| 62 | <code>rg set acl-filter pattern ingress_dmac_mask &lt;MACADDR:dmac_mask&gt;</code> | set ingress (dmac_mask) |
| 63 | <code>rg set acl-filter pattern ingress_ethertype_mask &lt;HEX:ethtype_mask&gt;</code> | set ingress (ethtype_mask) |
| 64 | <code>rg set acl-filter pattern ingress_stream_id_mask &lt;HEX:stream_id_mask&gt;</code> | set ingress (stream_id_mask) |
| 65 | <code>rg set acl-filter pattern ingress_port_idx_mask &lt;HEX:ingress_port_idx_mask&gt;</code> | set ingress (ingress_port_idx_mask) |
| 66 | <code>rg set acl-filter pattern egress_port_idx_mask &lt;HEX:egress_port_idx_mask&gt;</code> | set egress (egress_port_idx_mask) |
| 67 | <code>rg set acl-filter pattern not ingress_port_mask</code> | set ingress |
| 68 | <code>rg set acl-filter pattern not ingress_dscp</code> | set ingress |
| 69 | <code>rg set acl-filter pattern not ingress_ipv6_dscp</code> | set ingress |
| 70 | <code>rg set acl-filter pattern not ingress_intf_idx</code> | set ingress |
| 71 | <code>rg set acl-filter pattern not egress_intf_idx</code> | set egress |
| 72 | <code>rg set acl-filter pattern not ingress_stream_id</code> | set ingress |
| 73 | <code>rg set acl-filter pattern not ingress_ipv4_tagif</code> | set ingress |
| 74 | <code>rg set acl-filter pattern not ingress_ipv6_tagif</code> | set ingress |
| 75 | <code>rg set acl-filter pattern not ingress_ethertype</code> | set ingress |
| 76 | <code>rg set acl-filter pattern not ingress_ctag_vid</code> | set ingress |
| 77 | <code>rg set acl-filter pattern not ingress_ctag_pri</code> | set ingress |
| 78 | <code>rg set acl-filter pattern not ingress_ctag_cfi</code> | set ingress |
| 79 | <code>rg set acl-filter pattern not egress_ctag_vid</code> | set egress |
| 80 | <code>rg set acl-filter pattern not egress_ctag_pri</code> | set egress |
| 81 | <code>rg set acl-filter pattern not egress_ip4mc_if</code> | set egress |
| 82 | <code>rg set acl-filter pattern not egress_ip6mc_if</code> | set egress |
| 83 | <code>rg set acl-filter pattern not ingress_smac</code> | set ingress |
| 84 | <code>rg set acl-filter pattern not ingress_dmac</code> | set ingress |
| 85 | <code>rg set acl-filter pattern not egress_smac</code> | set egress |
| 86 | <code>rg set acl-filter pattern not egress_dmac</code> | set egress |
| 87 | <code>rg set acl-filter pattern not ingress_src_ipv4_addr_range</code> | set ingress |
| 88 | <code>rg set acl-filter pattern not ingress_dest_ipv4_addr_range</code> | set ingress |
| 89 | <code>rg set acl-filter pattern not ingress_src_ipv6_addr_range</code> | set ingress |
| 90 | <code>rg set acl-filter pattern not ingress_src_ipv6_addr</code> | set ingress |
| 91 | <code>rg set acl-filter pattern not ingress_dest_ipv6_addr_range</code> | set ingress |
| 92 | <code>rg set acl-filter pattern not ingress_dest_ipv6_addr</code> | set ingress |
| 93 | <code>rg set acl-filter pattern not ingress_src_l4_port_range</code> | set ingress |
| 94 | <code>rg set acl-filter pattern not ingress_dest_l4_port_range</code> | set ingress |
| 95 | <code>rg set acl-filter pattern not egress_src_ipv4_addr_range</code> | set egress |
| 96 | <code>rg set acl-filter pattern not egress_dest_ipv4_addr_range</code> | set egress |
| 97 | <code>rg set acl-filter pattern not egress_src_l4_port_range</code> | set egress |
| 98 | <code>rg set acl-filter pattern not egress_dest_l4_port_range</code> | set egress |
| 99 | <code>rg set acl-filter pattern not ingress_l4_protocal</code> | set ingress |
| 100 | <code>rg set acl-filter pattern not ingress_l4_protocal_value</code> | set ingress |
| 101 | <code>rg set acl-filter pattern not ingress_port_idx</code> | set ingress |
| 102 | <code>rg set acl-filter pattern not egress_port_idx</code> | set egress |
| 103 | <code>rg set acl-filter pattern not internal_pri</code> | set configuration |
| 104 | <code>rg set acl-filter pattern not ingress_stag_vid</code> | set ingress |
| 105 | <code>rg set acl-filter pattern not ingress_stag_pri</code> | set ingress |
| 106 | <code>rg set acl-filter pattern not ingress_stag_dei</code> | set ingress |
| 107 | <code>rg set acl-filter pattern not ingress_stagIf</code> | set ingress |
| 108 | <code>rg set acl-filter pattern not ingress_ctagIf</code> | set ingress |
| 109 | <code>rg set acl-filter pattern not ingress_ipv6_flow_label</code> | set ingress |
| 110 | <code>rg set acl-filter pattern not ingress_wlanDevMask</code> | set ingress |
| 111 | <code>rg set acl-filter pattern not egress_wlanDevMask</code> | set egress |
| 112 | <code>rg set acl-filter action action_type &lt;UINT:actiontype&gt;</code> | set action (actiontype) |
| 113 | <code>rg set acl-filter action trap_with_priority acl_priority &lt;UINT:priority&gt;</code> | set action (priority) |
| 114 | <code>rg set acl-filter action trap2slave_with_priority acl_priority &lt;UINT:priority&gt;</code> | set action (priority) |
| 115 | <code>rg set acl-filter action udp_encap assign_smac &lt;MACADDR:assign_smac&gt; assign_dmac &lt;MACADDR:assign_dmac&gt; assign_sip &lt;IPV4ADDR:assign_sip&gt; assign_dip &lt;IPV4ADDR:assign_dip&gt; assign_dport &lt;UINT:assign_dport&gt;</code> | set action (assign_smac, assign_dmac, assign_sip) |
| 116 | <code>rg set acl-filter action udp_encap assign_smac &lt;MACADDR:assign_smac&gt; assign_dmac &lt;MACADDR:assign_dmac&gt; assign_sip &lt;IPV4ADDR:assign_sip&gt; assign_dip &lt;IPV4ADDR:assign_dip&gt; assign_dport &lt;UINT:assign_dport&gt; mirror_count &lt;UINT:mirror_count&gt;</code> | set action (assign_smac, assign_dmac, assign_sip) |
| 117 | <code>rg set acl-filter action udp_encap assign_smac &lt;MACADDR:assign_smac&gt; assign_dmac &lt;MACADDR:assign_dmac&gt; assign_sip_ipv6 &lt;IPV6ADDR:assign_sip_ipv6&gt; assign_dip_ipv6 &lt;IPV6ADDR:assign_dip_ipv6&gt; assign_dport &lt;UINT:assign_dport&gt;</code> | set action (assign_smac, assign_dmac, assign_sip_ipv6) |
| 118 | <code>rg set acl-filter action udp_encap assign_smac &lt;MACADDR:assign_smac&gt; assign_dmac &lt;MACADDR:assign_dmac&gt; assign_sip_ipv6 &lt;IPV6ADDR:assign_sip_ipv6&gt; assign_dip_ipv6 &lt;IPV6ADDR:assign_dip_ipv6&gt; assign_dport &lt;UINT:assign_dport&gt; mirror_count &lt;UINT:mirror_count&gt;</code> | set action (assign_smac, assign_dmac, assign_sip_ipv6) |
| 119 | <code>rg set acl-filter action udp_encap tcp_header_only &lt;UINT:tcp_header_only&gt;</code> | set action (tcp_header_only) |
| 120 | <code>rg set acl-filter action udp_encap tcp_rule_idx &lt;UINT:tcp_rule_idx&gt;</code> | set action (tcp_rule_idx) |
| 121 | <code>rg set acl-filter action udp_encap no_encap &lt;UINT:no_encap&gt;</code> | set action (no_encap) |
| 122 | <code>rg set acl-filter action udp_encap no_encap &lt;UINT:no_encap&gt; mirror_count &lt;UINT:mirror_count&gt;</code> | set action (no_encap, mirror_count) |
| 123 | <code>rg set acl-filter action udp_encap no_encap &lt;UINT:no_encap&gt; remake_smac</code> | set action (no_encap) |
| 124 | <code>rg set acl-filter action udp_encap no_encap &lt;UINT:no_encap&gt; mirror_count &lt;UINT:mirror_count&gt; remake_smac</code> | set action (no_encap, mirror_count) |
| 125 | <code>rg set acl-filter action flow-mib flow_counter_idx &lt;UINT:flow_counter_index&gt;</code> | set action (flow_counter_index) |
| 126 | <code>rg set acl-filter action policy-route egress_intf_idx &lt;UINT:egr_intf&gt;</code> | set action (egr_intf) |
| 127 | <code>rg set acl-filter action qos action_dot1p_remarking_pri &lt;UINT:dot1p_remarking_pri&gt;</code> | set remarking (dot1p_remarking_pri) |
| 128 | <code>rg set acl-filter action qos action_ip_precedence_remarking_pri  &lt;UINT:ip_precedence_remarking_pri&gt;</code> | set remarking (ip_precedence_remarking_pri) |
| 129 | <code>rg set acl-filter action qos action_dscp_remarking_pri &lt;UINT:dscp_remarking_pri&gt;</code> | set remarking (dscp_remarking_pri) |
| 130 | <code>rg set acl-filter action qos action_tos_tc_remarking_pri &lt;UINT:tos_tc_remarking_pri&gt;</code> | set remarking (tos_tc_remarking_pri) |
| 131 | <code>rg set acl-filter action qos action_queue_id &lt;UINT:queue_id&gt;</code> | set action (queue_id) |
| 132 | <code>rg set acl-filter action qos action_egress_internal_priority &lt;UINT:egress_internal_priority&gt;</code> | set action (egress_internal_priority) |
| 133 | <code>rg set acl-filter action qos action_share_meter &lt;UINT:share_meter&gt;</code> | set action (share_meter) |
| 134 | <code>rg set acl-filter action qos action_log_counter &lt;UINT:log_counter&gt;</code> | set action (log_counter) |
| 135 | <code>rg set acl-filter action qos action_stream_id &lt;UINT:stream_id&gt;</code> | set action (stream_id) |
| 136 | <code>rg set acl-filter action qos action_acl_priority &lt;UINT:priority&gt;</code> | set action (priority) |
| 137 | <code>rg set acl-filter action qos action_redirect &lt;UINT:redirect_portmask&gt;</code> | set action (redirect_portmask) |
| 138 | <code>rg set acl-filter action qos action_stag tagDecision &lt;UINT:tagDecision&gt; svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | set action (svid, spri) |
| 139 | <code>rg set acl-filter action qos action_ctag tagDecision &lt;UINT:tagDecision&gt; cvidDecision &lt;UINT:cvidDecision&gt; cpriDecision &lt;UINT:cpriDecision&gt; cvid &lt;UINT:cvid&gt; cpri &lt;UINT:cpri&gt;</code> | set action (cvid, cpri) |
| 140 | <code>rg set acl-filter action qos action_stag tagWithTPID svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | set action (svid, spri) |
| 141 | <code>rg set acl-filter action qos action_stag tagWith8100 svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | set action (svid, spri) |
| 142 | <code>rg set acl-filter action qos action_stag tagWithSP2C</code> | set action |
| 143 | <code>rg set acl-filter action qos action_stag untag</code> | set action |
| 144 | <code>rg set acl-filter action qos action_stag transparent</code> | set action |
| 145 | <code>rg set acl-filter action qos action_stag nop</code> | set action |
| 146 | <code>rg set acl-filter action qos action_ctag tagging cvidDecision &lt;UINT:cvidDecision&gt; cpriDecision &lt;UINT:cpriDecision&gt; cvid &lt;UINT:cvid&gt; cpri &lt;UINT:cpri&gt;</code> | set action (cvid, cpri) |
| 147 | <code>rg set acl-filter action qos action_ctag tagWithC2S</code> | set action |
| 148 | <code>rg set acl-filter action qos action_ctag tagWithSP2C</code> | set action |
| 149 | <code>rg set acl-filter action qos action_ctag untag</code> | set action |
| 150 | <code>rg set acl-filter action qos action_ctag transparent</code> | set action |
| 151 | <code>rg set acl-filter action qos action_ctag nop</code> | set action |
| 152 | <code>rg set acl-filter action qos action_ingress_vid &lt;UINT:ingress_vid&gt;</code> | set action (ingress_vid) |
| 153 | <code>rg set acl-filter action qos action_downstream_uni_portmask portmask &lt;HEX:portmask&gt;</code> | set action (portmask) |
| 154 | <code>rg show classify-filter</code> | show configuration |
| 155 | <code>rg clear classify-filter</code> | clear configuration |
| 156 | <code>rg add classify-filter entry</code> | add entry |
| 157 | <code>rg get classify-filter entry &lt;UINT:index&gt;</code> | query entry (index) |
| 158 | <code>rg del classify-filter entry &lt;UINT:index&gt;</code> | delete entry (index) |
| 159 | <code>rg set classify-filter entry &lt;UINT:index&gt;</code> | set entry (index) |
| 160 | <code>rg set classify-filter pattern etherType &lt;HEX:etherType&gt;</code> | set configuration |
| 161 | <code>rg set classify-filter pattern gemidx &lt;UINT:gemidx&gt;</code> | set configuration (gemidx) |
| 162 | <code>rg set classify-filter pattern llid &lt;UINT:llid&gt;</code> | set configuration (llid) |
| 163 | <code>rg set classify-filter pattern outterTagVid &lt;UINT:outterTagVid&gt;</code> | set configuration |
| 164 | <code>rg set classify-filter pattern outterTagPri &lt;UINT:outterTagPri&gt;</code> | set configuration |
| 165 | <code>rg set classify-filter pattern internalPri &lt;UINT:internalPri&gt;</code> | set configuration |
| 166 | <code>rg set classify-filter pattern stagIf &lt;UINT:stagIf&gt;</code> | set configuration |
| 167 | <code>rg set classify-filter pattern ctagIf &lt;UINT:ctagIf&gt;</code> | set configuration |
| 168 | <code>rg set classify-filter pattern uni &lt;UINT:uni&gt;</code> | set configuration (uni) |
| 169 | <code>rg set classify-filter pattern etherType_mask &lt;HEX:etherType_mask&gt;</code> | set configuration |
| 170 | <code>rg set classify-filter pattern gemidx_mask &lt;HEX:gemidx_mask&gt;</code> | set configuration (gemidx_mask) |
| 171 | <code>rg set classify-filter pattern uni_mask &lt;UINT:uni_mask&gt;</code> | set configuration (uni_mask) |
| 172 | <code>rg set classify-filter action direction upstream action_stag tagDecision &lt;UINT:tagDecision&gt; svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | set action (svid, spri) |
| 173 | <code>rg set classify-filter action direction upstream action_ctag tagDecision &lt;UINT:tagDecision&gt; cvidDecision &lt;UINT:cvidDecision&gt; cpriDecision &lt;UINT:cpriDecision&gt; cvid &lt;UINT:cvid&gt; cpri &lt;UINT:cpri&gt;</code> | set action (cvid, cpri) |
| 174 | <code>rg set classify-filter action direction upstream action_fwd fwdDecision &lt;UINT:fwdDecision&gt;</code> | set action |
| 175 | <code>rg set classify-filter action direction upstream action_cfpri cfpriDecision &lt;UINT:cfpriDecision&gt; cfpri &lt;UINT:cfpri&gt;</code> | set action (cfpri) |
| 176 | <code>rg set classify-filter action direction upstream action_dscp dscpDecision &lt;UINT:dscpDecision&gt; dscp &lt;UINT:dscp&gt;</code> | set action (dscp) |
| 177 | <code>rg set classify-filter action direction upstream action_sid sidDecision &lt;UINT:sidDecision&gt; sid &lt;UINT:sid&gt;</code> | set action (sid) |
| 178 | <code>rg set classify-filter action direction downstream action_stag tagDecision &lt;UINT:tagDecision&gt; svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | set action (svid, spri) |
| 179 | <code>rg set classify-filter action direction downstream action_ctag tagDecision &lt;UINT:tagDecision&gt; cvidDecision &lt;UINT:cvidDecision&gt; cpriDecision &lt;UINT:cpriDecision&gt; cvid &lt;UINT:cvid&gt; cpri &lt;UINT:cpri&gt;</code> | set action (cvid, cpri) |
| 180 | <code>rg set classify-filter action direction downstream action_fwd fwdDecision &lt;UINT:fwdDecision&gt; fwdportmask &lt;HEX:fwdportmask&gt;</code> | set action (fwdportmask) |
| 181 | <code>rg set classify-filter action direction downstream action_cfpri cfpriDecision &lt;UINT:cfpriDecision&gt; cfpri &lt;UINT:cfpri&gt;</code> | set action (cfpri) |
| 182 | <code>rg set classify-filter action direction downstream action_dscp dscpDecision &lt;UINT:dscpDecision&gt; dscp &lt;UINT:dscp&gt;</code> | set action (dscp) |
| 183 | <code>rg set classify-filter action direction upstream action_drop</code> | set action |
| 184 | <code>rg set classify-filter action direction upstream action_sid &lt;UINT:sid&gt;</code> | set action (sid) |
| 185 | <code>rg set classify-filter action direction downstream action_drop</code> | set action |
| 186 | <code>rg set classify-filter action direction upstream action_stag tagWithTPID svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | set action (svid, spri) |
| 187 | <code>rg set classify-filter action direction upstream action_stag tagWith8100 svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | set action (svid, spri) |
| 188 | <code>rg set classify-filter action direction upstream action_stag unTag</code> | set action |
| 189 | <code>rg set classify-filter action direction upstream action_stag transparent</code> | set action |
| 190 | <code>rg set classify-filter action direction upstream action_ctag tagging cvidDecision &lt;UINT:cvidDecision&gt; cpriDecision &lt;UINT:cpriDecision&gt; cvid &lt;UINT:cvid&gt; cpri &lt;UINT:cpri&gt;</code> | set action (cvid, cpri) |
| 191 | <code>rg set classify-filter action direction upstream action_ctag tagWithC2S</code> | set action |
| 192 | <code>rg set classify-filter action direction upstream action_ctag unTag</code> | set action |
| 193 | <code>rg set classify-filter action direction upstream action_ctag transparent</code> | set action |
| 194 | <code>rg set classify-filter action direction upstream action_cfpri &lt;UINT:cfpri&gt;</code> | set action (cfpri) |
| 195 | <code>rg set classify-filter action direction upstream action_dscp &lt;UINT:dscp&gt;</code> | set action (dscp) |
| 196 | <code>rg set classify-filter action direction upstream action_log &lt;UINT:cntIdx&gt;</code> | set action |
| 197 | <code>rg set classify-filter action direction downstream action_stag tagWithTPID svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | set action (svid, spri) |
| 198 | <code>rg set classify-filter action direction downstream action_stag tagWith8100 svidDecision &lt;UINT:svidDecision&gt; spriDecision &lt;UINT:spriDecision&gt; svid &lt;UINT:svid&gt; spri &lt;UINT:spri&gt;</code> | set action (svid, spri) |
| 199 | <code>rg set classify-filter action direction downstream action_stag tagWithSP2C</code> | set action |
| 200 | <code>rg set classify-filter action direction downstream action_stag unTag</code> | set action |
| 201 | <code>rg set classify-filter action direction downstream action_stag transparent</code> | set action |
| 202 | <code>rg set classify-filter action direction downstream action_ctag tagging cvidDecision &lt;UINT:cvidDecision&gt; cpriDecision &lt;UINT:cpriDecision&gt; cvid &lt;UINT:cvid&gt; cpri &lt;UINT:cpri&gt;</code> | set action (cvid, cpri) |
| 203 | <code>rg set classify-filter action direction downstream action_ctag tagWithSP2C</code> | set action |
| 204 | <code>rg set classify-filter action direction downstream action_ctag unTag</code> | set action |
| 205 | <code>rg set classify-filter action direction downstream action_ctag transparent</code> | set action |
| 206 | <code>rg set classify-filter action direction downstream action_cfpri &lt;UINT:cfpri&gt;</code> | set action (cfpri) |
| 207 | <code>rg set classify-filter action direction downstream action_dscp &lt;UINT:dscp&gt;</code> | set action (dscp) |
| 208 | <code>rg set classify-filter action direction downstream action_uni uniDecision &lt;UINT:uniDecision&gt; portmask &lt;HEX:portmask&gt;</code> | set action (portmask) |

## l34（215 条）

L3/L4 forwarding: 5-tuple flow table, routing actions, TTL/checksum.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>l34 init</code> | init configuration |
| 2 | <code>l34 reset table ( l3 &#124; pppoe &#124; nexthop &#124; interface &#124; external-ip &#124; arp &#124; naptr &#124; napt &#124; wan-type &#124; binding &#124; neighbor &#124; l3v6 &#124; flow )</code> | reset table |
| 3 | <code>l34 get arp</code> | query configuration |
| 4 | <code>l34 get arp &lt;UINT:index&gt;</code> | query configuration (index) |
| 5 | <code>l34 set arp &lt;UINT:index&gt; next-hop-table &lt;UINT:nh_index&gt;</code> | set table (index, nh_index) |
| 6 | <code>l34 set arp &lt;UINT:index&gt; ip &lt;IPV4ADDR:ip&gt;</code> | set configuration (index, ip) |
| 7 | <code>l34 del arp &lt;UINT:index&gt;</code> | delete configuration (index) |
| 8 | <code>l34 get external-ip</code> | query configuration |
| 9 | <code>l34 get external-ip &lt;UINT:index&gt;</code> | query configuration (index) |
| 10 | <code>l34 set external-ip &lt;UINT:index&gt; type ( nat &#124; napt &#124; lp )</code> | set configuration (index) |
| 11 | <code>l34 set external-ip &lt;UINT:index&gt; external-ip &lt;IPV4ADDR:ip&gt;</code> | set configuration (index, ip) |
| 12 | <code>l34 set external-ip &lt;UINT:index&gt; internal-ip &lt;IPV4ADDR:ip&gt;</code> | set configuration (index, ip) |
| 13 | <code>l34 set external-ip &lt;UINT:index&gt; next-hop-table &lt;UINT:nh_index&gt;</code> | set table (index, nh_index) |
| 14 | <code>l34 set external-ip &lt;UINT:index&gt; nat-priority state ( disable &#124; enable )</code> | set configuration (index) |
| 15 | <code>l34 set external-ip &lt;UINT:index&gt; nat-priority &lt;UINT:priority&gt;</code> | set configuration (index, priority) |
| 16 | <code>l34 set external-ip &lt;UINT:index&gt; state ( disable &#124; enable )</code> | set configuration (index) |
| 17 | <code>l34 del external-ip &lt;UINT:index&gt;</code> | delete configuration (index) |
| 18 | <code>l34 get routing</code> | query configuration |
| 19 | <code>l34 get routing &lt;UINT:index&gt;</code> | query configuration (index) |
| 20 | <code>l34 set routing &lt;UINT:index&gt; ip &lt;IPV4ADDR:ip&gt; ip-mask &lt;UINT:mask&gt;</code> | set configuration (index, ip, mask) |
| 21 | <code>l34 set routing &lt;UINT:index&gt; interface-type ( internal &#124; external )</code> | set configuration (index) |
| 22 | <code>l34 set routing &lt;UINT:index&gt; type ( drop &#124; trap )</code> | set trap (index) |
| 23 | <code>l34 set routing &lt;UINT:index&gt; type local-route destination-netif &lt;UINT:netif_index&gt;</code> | set configuration (index, netif_index) |
| 24 | <code>l34 set routing &lt;UINT:index&gt; type local-route arp-start-address &lt;UINT:start_addr&gt; arp-end-address &lt;UINT:end_addr&gt;</code> | set configuration (index, start_addr, end_addr) |
| 25 | <code>l34 set routing &lt;UINT:index&gt; type global-route next-hop-table &lt;UINT:nh_index&gt;</code> | set table (index, nh_index) |
| 26 | <code>l34 set routing &lt;UINT:index&gt; type global-route next-hop-start &lt;UINT:address&gt; next-hop-number &lt;UINT:nh_number&gt;</code> | set configuration (index, address, nh_number) |
| 27 | <code>l34 set routing &lt;UINT:index&gt; type global-route next-hop-algo ( per-packet &#124; per-session &#124; per-source_ip )</code> | set configuration (index) |
| 28 | <code>l34 set routing &lt;UINT:index&gt; type global-route ip-domain-range &lt;UINT:range&gt;</code> | set configuration (index, range) |
| 29 | <code>l34 set routing &lt;UINT:index&gt; state ( disable &#124; enable )</code> | set configuration (index) |
| 30 | <code>l34 del routing &lt;UINT:index&gt;</code> | delete configuration (index) |
| 31 | <code>l34 get netif</code> | query configuration |
| 32 | <code>l34 get netif &lt;UINT:index&gt;</code> | query configuration (index) |
| 33 | <code>l34 set netif &lt;UINT:index&gt; gateway-mac &lt;MACADDR:mac&gt; mac-mask ( no-mask &#124; 1bit-mask &#124; 2bit-mask &#124; 3bit-mask )</code> | set configuration (index, mac) |
| 34 | <code>l34 set netif &lt;UINT:index&gt; vid &lt;UINT:vid&gt;</code> | set configuration (index, vid) |
| 35 | <code>l34 set netif &lt;UINT:index&gt; mtu &lt;UINT:mtu&gt;</code> | set configuration (index, mtu) |
| 36 | <code>l34 set netif &lt;UINT:index&gt; state ( disable &#124; enable )</code> | set configuration (index) |
| 37 | <code>l34 set netif &lt;UINT:index&gt; l3-route state ( enable &#124; disable )</code> | set configuration (on/off) (index) |
| 38 | <code>l34 set netif &lt;UINT:index&gt; dslite state ( enable &#124; disable ) { &lt;UINT:dslite_idx&gt; }</code> | set configuration (on/off) (index, dslite_idx) |
| 39 | <code>l34 set netif &lt;UINT:index&gt; l34 state ( enable &#124; disable )</code> | set L3/L4 (on/off) (index) |
| 40 | <code>l34 set netif &lt;UINT:index&gt; ip &lt;IPV4ADDR:ip&gt;</code> | set configuration (index, ip) |
| 41 | <code>l34 set netif &lt;UINT:index&gt; ctag-if state ( enable &#124; disable )</code> | set C-Tag interface (on/off) (index) |
| 42 | <code>l34 set netif &lt;UINT:index&gt; ipv6 state ( enable &#124; disable )</code> | set configuration (on/off) (index) |
| 43 | <code>l34 del netif &lt;UINT:index&gt;</code> | delete configuration (index) |
| 44 | <code>l34 get nexthop</code> | query configuration |
| 45 | <code>l34 get nexthop &lt;UINT:index&gt;</code> | query configuration (index) |
| 46 | <code>l34 set nexthop &lt;UINT:index&gt; netif &lt;UINT:netif_index&gt;</code> | set configuration (index, netif_index) |
| 47 | <code>l34 set nexthop &lt;UINT:index&gt; l2 &lt;UINT:l2_index&gt;</code> | set configuration (index, l2_index) |
| 48 | <code>l34 set nexthop &lt;UINT:index&gt; type ( ethernet &#124; pppoe )</code> | set configuration (index) |
| 49 | <code>l34 set nexthop &lt;UINT:index&gt; pppoe &lt;UINT:pppoe_index&gt;</code> | set configuration (index, pppoe_index) |
| 50 | <code>l34 set nexthop &lt;UINT:index&gt; keepPppoe ( replace-by-pppIdx &#124; original &#124; original-tag-or-add-by-pppIdx )</code> | set configuration (index) |
| 51 | <code>l34 get pppoe</code> | query configuration |
| 52 | <code>l34 get pppoe &lt;UINT:index&gt;</code> | query configuration (index) |
| 53 | <code>l34 set pppoe &lt;UINT:index&gt; session-id &lt;UINT:session_id&gt;</code> | set configuration (index, session_id) |
| 54 | <code>l34 get napt</code> | query configuration |
| 55 | <code>l34 get napt &lt;UINT:index&gt;</code> | query configuration (index) |
| 56 | <code>l34 set napt &lt;UINT:index&gt; hash-index &lt;UINT:hash_index&gt;</code> | set configuration (index, hash_index) |
| 57 | <code>l34 set napt &lt;UINT:index&gt; napt-priority state ( disable &#124; enable )</code> | set configuration (index) |
| 58 | <code>l34 set napt &lt;UINT:index&gt; napt-priority &lt;UINT:priority&gt;</code> | set configuration (index, priority) |
| 59 | <code>l34 set napt &lt;UINT:index&gt; state ( disable &#124; enable )</code> | set configuration (index) |
| 60 | <code>l34 del napt &lt;UINT:index&gt;</code> | delete configuration (index) |
| 61 | <code>l34 get naptr</code> | query configuration |
| 62 | <code>l34 get naptr &lt;UINT:index&gt;</code> | query configuration (index) |
| 63 | <code>l34 set naptr &lt;UINT:index&gt; internal-ip &lt;IPV4ADDR:ip&gt; internal-port &lt;UINT:port&gt;</code> | set port (index, ip, port) |
| 64 | <code>l34 set naptr &lt;UINT:index&gt; protocol ( tcp &#124; udp )</code> | set configuration (index) |
| 65 | <code>l34 set naptr &lt;UINT:index&gt; external-ip &lt;UINT:extip_index&gt; ( external-port-lsb &#124; external-port ) &lt;UINT:export&gt;</code> | set port (index, extip_index, export) |
| 66 | <code>l34 set naptr &lt;UINT:index&gt; naptr-priority state ( disable &#124; enable )</code> | set configuration (index) |
| 67 | <code>l34 set naptr &lt;UINT:index&gt; naptr-priority &lt;UINT:priority&gt;</code> | set configuration (index, priority) |
| 68 | <code>l34 set naptr &lt;UINT:index&gt; remote-hash-type ( none &#124; remote_ip &#124; remote_ip_remote_port )</code> | set port (index) |
| 69 | <code>l34 set naptr &lt;UINT:index&gt; hash-value &lt;UINT:value&gt;</code> | set configuration (index, value) |
| 70 | <code>l34 set naptr &lt;UINT:index&gt; state disable</code> | set configuration (index) |
| 71 | <code>l34 del naptr &lt;UINT:index&gt;</code> | delete configuration (index) |
| 72 | <code>l34 set port ( &lt;PORT_LIST:ports&gt; &#124; all ) netif &lt;UINT:index&gt;</code> | set port (ports, index) |
| 73 | <code>l34 get port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 74 | <code>l34 set ext ( &lt;PORT_LIST:ext&gt; &#124; all ) netif &lt;UINT:index&gt;</code> | set configuration (ext, index) |
| 75 | <code>l34 get ext ( &lt;PORT_LIST:ext&gt; &#124; all )</code> | query configuration (ext) |
| 76 | <code>l34 set l4-fragment action ( trap-to-cpu &#124; forward )</code> | set action |
| 77 | <code>l34 get l4-fragment</code> | query configuration |
| 78 | <code>l34 set l3-checksum-error action ( forward &#124; drop )</code> | set action |
| 79 | <code>l34 get l3-checksum-error</code> | query configuration |
| 80 | <code>l34 set l4-checksum-error action ( forward &#124; drop )</code> | set action |
| 81 | <code>l34 get l4-checksum-error</code> | query configuration |
| 82 | <code>l34 set ttl-minus state ( enable &#124; disable )</code> | set configuration (on/off) |
| 83 | <code>l34 get ttl-minus state</code> | query configuration |
| 84 | <code>l34 set interface-decision-mode ( vlan-based &#124; port-based &#124; mac-based )</code> | set mode |
| 85 | <code>l34 get interface-decision-mode</code> | query mode |
| 86 | <code>l34 set nat-attack action ( drop &#124; trap-to-cpu )</code> | set action |
| 87 | <code>l34 get nat-attack</code> | query configuration |
| 88 | <code>l34 set wan-route action ( drop &#124; trap-to-cpu &#124; forward )</code> | set action |
| 89 | <code>l34 get wan-route</code> | query configuration |
| 90 | <code>l34 set route-mode ( l3 &#124; l3-l4 &#124; disable )</code> | set mode |
| 91 | <code>l34 get route-mode</code> | query mode |
| 92 | <code>l34 get pppoe-traffic-indicator index &lt;UINT:index&gt;</code> | query configuration (index) |
| 93 | <code>l34 get pppoe-traffic-indicator</code> | query configuration |
| 94 | <code>l34 get arp-traffic-indicator index &lt;UINT:index&gt;</code> | query configuration (index) |
| 95 | <code>l34 get arp-traffic-indicator</code> | query configuration |
| 96 | <code>l34 reset arp-traffic-indicator ( table0 &#124; table1 )</code> | reset table |
| 97 | <code>l34 select arp-traffic-indicator ( table0 &#124; table1 )</code> | 执行 l34 select arp-traffic-indicator ( table0 | table1 ) |
| 98 | <code>l34 get l4-traffic-indicator index &lt;UINT:index&gt;</code> | query configuration (index) |
| 99 | <code>l34 get l4-traffic-indicator</code> | query configuration |
| 100 | <code>l34 reset l4-traffic-indicator ( table0 &#124; table1 )</code> | reset table |
| 101 | <code>l34 select l4-traffic-indicator ( table0 &#124; table1 )</code> | 执行 l34 select l4-traffic-indicator ( table0 | table1 ) |
| 102 | <code>l34 get flow-traffic-indicator index &lt;UINT:index&gt;</code> | query configuration (index) |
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
| 130 | <code>l34 get routing6</code> | query configuration |
| 131 | <code>l34 get routing6 &lt;UINT:index&gt;</code> | query configuration (index) |
| 132 | <code>l34 get neighbor</code> | query configuration |
| 133 | <code>l34 get neighbor &lt;UINT:index&gt;</code> | query configuration (index) |
| 134 | <code>l34 get binding</code> | query configuration |
| 135 | <code>l34 get binding &lt;UINT:index&gt;</code> | query configuration (index) |
| 136 | <code>l34 get wan-type</code> | query configuration |
| 137 | <code>l34 get wan-type &lt;UINT:index&gt;</code> | query configuration (index) |
| 138 | <code>l34 set routing6 &lt;UINT:index&gt; state ( disable &#124; enable )</code> | set configuration (index) |
| 139 | <code>l34 set routing6 &lt;UINT:index&gt; ip6 &lt;IPV6ADDR:ip6&gt; prefix &lt;UINT:prefix&gt;</code> | set configuration (index, ip6, prefix) |
| 140 | <code>l34 set routing6 &lt;UINT:index&gt; nexthop &lt;UINT:nexthop&gt;</code> | set configuration (index, nexthop) |
| 141 | <code>l34 set routing6 &lt;UINT:index&gt; type local-route destination-netif &lt;UINT:netif_index&gt;</code> | set configuration (index, netif_index) |
| 142 | <code>l34 set routing6 &lt;UINT:index&gt; type global-route next-hop-table &lt;UINT:nh_index&gt;</code> | set table (index, nh_index) |
| 143 | <code>l34 set routing6 &lt;UINT:index&gt; type ( drop &#124; trap )</code> | set trap (index) |
| 144 | <code>l34 set routing6 &lt;UINT:index&gt; rt2wan state ( enable &#124; disable )</code> | set configuration (on/off) (index) |
| 145 | <code>l34 set neighbor &lt;UINT:index&gt; ifId &lt;UINT:ifIdValue&gt;</code> | set configuration (index) |
| 146 | <code>l34 set binding &lt;UINT:index&gt;  wan-type &lt;UINT:wanTypeId&gt;</code> | set configuration (index) |
| 147 | <code>l34 set binding &lt;UINT:index&gt; protocol ( all &#124; ipv4-other &#124; ipv6-other &#124; other-only  )</code> | set configuration (index) |
| 148 | <code>l34 set binding &lt;UINT:index&gt; vid &lt;UINT:vlanId&gt;</code> | set VLAN (index) |
| 149 | <code>l34 set binding &lt;UINT:index&gt; port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | set port (index, ports) |
| 150 | <code>l34 set binding &lt;UINT:index&gt; ext-port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | set port (index, ports) |
| 151 | <code>l34 set wan-type &lt;UINT:index&gt; type ( l2-bridge &#124; l3-routing &#124; l34-nat-route &#124; l34-customize )</code> | set L3/L4 (index) |
| 152 | <code>l34 set wan-type &lt;UINT:index&gt; next-hop &lt;UINT:nexthopId&gt;</code> | set configuration (index) |
| 153 | <code>l34 set binding unmatch-type ( l2tol3 &#124; l2tol34 ) act ( drop &#124; trap &#124; force-l2-bridge )</code> | set trap |
| 154 | <code>l34 set binding unmatch-type ( l3tol2 &#124; l34tol2 ) act ( drop &#124; trap &#124; permit-l2-bridge )</code> | set trap |
| 155 | <code>l34 set binding unmatch-type  l3tol34 act ( trap &#124; force-l4-lookup )</code> | set trap |
| 156 | <code>l34 set binding unmatch-type  ( l34tol3 &#124; l3tol3 ) act ( trap &#124; force-l3 )</code> | set trap |
| 157 | <code>l34 set binding customized  l2 act ( trap &#124; drop &#124; permit-l2-bridge )</code> | set trap |
| 158 | <code>l34 set binding customized  l3 act ( trap &#124; drop &#124; force-l3 &#124; force-L4-lookup )</code> | set trap |
| 159 | <code>l34 set binding customized  l34 act ( trap &#124; drop &#124; force-l3 &#124; normal )</code> | set RMA |
| 160 | <code>l34 get binding unmatch-type (  l2tol3 &#124; l2tol34 &#124; l3tol2 &#124; l3tol34 &#124; l34tol2 &#124; l34tol3 &#124; l3tol3 )</code> | query L3/L4 |
| 161 | <code>l34 get binding customized (  l2 &#124; l3 &#124; l34 )</code> | query L3/L4 |
| 162 | <code>l34 set map port &lt;UINT:portId&gt; wan &lt;UINT:wanId&gt; state ( enable &#124; disable )</code> | set port (on/off) |
| 163 | <code>l34 set map ext &lt;UINT:extId&gt; wan &lt;UINT:wanId&gt; state ( enable &#124; disable )</code> | set configuration (on/off) |
| 164 | <code>l34 set map wan &lt;UINT:wanId&gt; port &lt;UINT:portId&gt; state ( enable &#124; disable )</code> | set port (on/off) |
| 165 | <code>l34 set map wan &lt;UINT:wanId&gt; ext &lt;UINT:extId&gt; state ( enable &#124; disable )</code> | set configuration (on/off) |
| 166 | <code>l34 get map ( port-to-wan &#124; ext-to-wan &#124; wan-to-port &#124; wan-to-ext ) index &lt;UINT:tableId&gt;</code> | query table |
| 167 | <code>l34 set flow-route &lt;UINT:index&gt; state ( enable &#124; disable )</code> | set configuration (on/off) (index) |
| 168 | <code>l34 set flow-route &lt;UINT:index&gt; ipv4 sip &lt;IPV4ADDR:sip&gt; dip &lt;IPV4ADDR:dip&gt;</code> | set configuration (index, sip, dip) |
| 169 | <code>l34 set flow-route &lt;UINT:index&gt; ipv6 sip &lt;IPV6ADDR:sip&gt; dip &lt;IPV6ADDR:dip&gt;</code> | set configuration (index, sip, dip) |
| 170 | <code>l34 set flow-route &lt;UINT:index&gt; sport &lt;UINT:sport&gt; dport &lt;UINT:dport&gt;</code> | set port (index, sport, dport) |
| 171 | <code>l34 set flow-route &lt;UINT:index&gt; tcp state ( enable &#124; disable )</code> | set configuration (on/off) (index) |
| 172 | <code>l34 set flow-route &lt;UINT:index&gt; nexthop &lt;UINT:nhIdx&gt;</code> | set configuration (index) |
| 173 | <code>l34 set flow-route &lt;UINT:index&gt; type ( drop &#124; trap &#124; local-route &#124; global-route )</code> | set trap (index) |
| 174 | <code>l34 set flow-route &lt;UINT:index&gt; priority &lt;UINT:priority&gt;</code> | set configuration (index, priority) |
| 175 | <code>l34 set flow-route &lt;UINT:index&gt; pri-valid ( enable &#124; disable )</code> | set configuration (on/off) (index) |
| 176 | <code>l34 get flow-route &lt;UINT:index&gt;</code> | query configuration (index) |
| 177 | <code>l34 get flow-route valid ( ipv4 &#124; ipv6 )</code> | query configuration |
| 178 | <code>l34 set flow-route state ( ipv4 &#124; ipv6 ) ( enable &#124; disable )</code> | set configuration (on/off) |
| 179 | <code>l34 get flow-route state</code> | query configuration |
| 180 | <code>l34 set ds-lite interface &lt;UINT:index&gt; aftr-ip6 &lt;IPV6ADDR:aftr_ip6&gt; b4-ip6 &lt;IPV6ADDR:b4_ip6&gt;</code> | set configuration (index, aftr_ip6, b4_ip6) |
| 181 | <code>l34 set ds-lite interface &lt;UINT:index&gt; flow-label &lt;UINT:flow_label&gt; hop-limit &lt;UINT:hop_limit&gt; tc-opt ( assign &#124; copy-egress-tos ) { &lt;UINT:tc_value&gt; }</code> | set egress (index, flow_label, hop_limit) |
| 182 | <code>l34 set ds-lite interface &lt;UINT:index&gt; state ( enable &#124; disable )</code> | set configuration (on/off) (index) |
| 183 | <code>l34 get ds-lite interface</code> | query configuration |
| 184 | <code>l34 get ds-lite interface &lt;UINT:index&gt;</code> | query configuration (index) |
| 185 | <code>l34 set ds-lite mcast-table &lt;UINT:index&gt; src-ip6 &lt;IPV6ADDR:src_ip6&gt; mask &lt;IPV6ADDR:src_mask&gt; dst-ip6 &lt;IPV6ADDR:dst_ip6&gt; mask &lt;IPV6ADDR:dst_mask&gt;</code> | set table (index, src_ip6, src_mask) |
| 186 | <code>l34 get ds-lite mcast-table</code> | query table |
| 187 | <code>l34 get ds-lite mcast-table &lt;UINT:index&gt;</code> | query table (index) |
| 188 | <code>l34 set ds-lite state ( enable &#124; disable )</code> | set configuration (on/off) |
| 189 | <code>l34 get ds-lite state</code> | query configuration |
| 190 | <code>l34 set ds-lite mcast-unmatch-act ( drop &#124; trap )</code> | set unmatch action |
| 191 | <code>l34 get ds-lite mcast-unmatch-act</code> | query unmatch action |
| 192 | <code>l34 set ds-lite ds-unmatch-act ( drop &#124; trap )</code> | set unmatch action |
| 193 | <code>l34 get ds-lite ds-unmatch-act</code> | query unmatch action |
| 194 | <code>l34 set ds-lite ipv6-next-header-act ( trap-extheader-over-0 &#124; trap-extheader-over-240 )</code> | set Header-A |
| 195 | <code>l34 get ds-lite ipv6-next-header-act</code> | query Header-A |
| 196 | <code>l34 set ds-lite ipv6-frag-act ( trap &#124; drop )</code> | set trap |
| 197 | <code>l34 get ds-lite ipv6-frag-act</code> | query configuration |
| 198 | <code>l34 set ds-lite ipv4-frag-act ( trap &#124; drop &#124; forward )</code> | set trap |
| 199 | <code>l34 get ds-lite ipv4-frag-act</code> | query configuration |
| 200 | <code>l34 get counter netif &lt;UINT:index&gt;</code> | query configuration (index) |
| 201 | <code>l34 reset counter netif &lt;UINT:index&gt;</code> | reset configuration (index) |
| 202 | <code>l34 set lut-miss action ( drop &#124; trap-to-cpu )</code> | set action |
| 203 | <code>l34 get lut-miss action</code> | query action |
| 204 | <code>l34 set ip-mcast-trans &lt;UINT:index&gt; netif &lt;UINT:netIfIdx&gt;</code> | set IP multicast entry (index) |
| 205 | <code>l34 set ip-mcast-trans &lt;UINT:index&gt; sip-trans ( enable &#124; disable )</code> | set IP multicast entry (on/off) (index) |
| 206 | <code>l34 set ip-mcast-trans &lt;UINT:index&gt; ext-ip &lt;UINT:extIpIdx&gt;</code> | set IP multicast entry (index) |
| 207 | <code>l34 set ip-mcast-trans &lt;UINT:index&gt; pppoe &lt;UINT:pppIdx&gt;</code> | set IP multicast entry (index) |
| 208 | <code>l34 set ip-mcast-trans &lt;UINT:index&gt; pppoe-act ( no-act &#124; keep &#124; remove &#124; modify )</code> | set IP multicast entry (index) |
| 209 | <code>l34 set ip-mcast-trans &lt;UINT:index&gt; untag-member ( &lt;PORT_LIST:ports&gt; &#124; all &#124; none )</code> | set IP multicast entry (index, ports) |
| 210 | <code>l34 get ip-mcast-trans</code> | query IP multicast entry |
| 211 | <code>l34 get ip-mcast-trans &lt;UINT:index&gt;</code> | query IP multicast entry (index) |
| 212 | <code>l34 set arp-traffic-indicator sip ( enable &#124; disable )</code> | set configuration (on/off) |
| 213 | <code>l34 get arp-traffic-indicator sip</code> | query configuration |
| 214 | <code>l34 set arp-traffic-indicator dip ( enable &#124; disable )</code> | set configuration (on/off) |
| 215 | <code>l34 get arp-traffic-indicator dip</code> | query configuration |

## l34lite（44 条）

L3/L4 Lite: reduced flow-table mode.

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

OAM: Ethernet OAM link monitoring and loopback.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>oam init</code> | init configuration |
| 2 | <code>oam dump</code> | dump configuration |
| 3 | <code>oam get state</code> | query configuration |
| 4 | <code>oam set state ( disable &#124; enable )</code> | set configuration |
| 5 | <code>oam get port ( &lt;PORT_LIST:ports&gt; &#124; all ) state</code> | query port (ports) |
| 6 | <code>oam set port ( &lt;PORT_LIST:ports&gt; &#124; all ) state ( disable &#124; enable )</code> | set port (ports) |
| 7 | <code>oam get multiplexer port ( &lt;PORT_LIST:ports&gt; &#124; all )</code> | query port (ports) |
| 8 | <code>oam set multiplexer port ( &lt;PORT_LIST:ports&gt; &#124; all ) action ( forward &#124; discard &#124; from-cpu-only )</code> | set action (ports) |
| 9 | <code>oam get parser port ( &lt;PORT_LIST:port&gt; &#124; all )</code> | query port (port) |
| 10 | <code>oam set parser port ( &lt;PORT_LIST:port&gt; &#124; all ) action ( forward &#124; loopback &#124; discard )</code> | set action (port) |
| 11 | <code>oam set trap-priority &lt;UINT:priority&gt;</code> | set trap priority (priority) |
| 12 | <code>oam get trap-priority</code> | query trap priority |

## rma（5 条）

RMA: reserved MAC addresses exempt from aging/learning.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>rma dump</code> | dump configuration |
| 2 | <code>rma set priority &lt;UINT:priority&gt;</code> | set configuration (priority) |
| 3 | <code>rma get priority</code> | query configuration |
| 4 | <code>rma set address &lt;UINT:rma_tail&gt; action ( drop &#124; forward &#124; forward-exclude-cpu &#124; trap-to-cpu )</code> | set action (rma_tail) |
| 5 | <code>rma get address &lt;UINT:rma_tail&gt; action</code> | query action (rma_tail) |

## iol（6 条）

IOL: internal loopback test.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>iol set max-length state ( disable &#124; enable )</code> | set configuration |
| 2 | <code>iol get max-length</code> | query configuration |
| 3 | <code>iol set error-length state ( disable &#124; enable )</code> | set configuration |
| 4 | <code>iol get error-length</code> | query configuration |
| 5 | <code>iol set 16-collision state ( disable &#124; enable )</code> | set configuration |
| 6 | <code>iol get 16-collision</code> | query configuration |

## ppstod（17 条）

PPS-ToD: pulse-per-second and time-of-day frames.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>ppstod dump frame</code> | dump configuration |
| 2 | <code>ppstod get baud-rate</code> | query configuration |
| 3 | <code>ppstod get delay</code> | query configuration |
| 4 | <code>ppstod get frame data offset &lt;UINT:offset&gt;</code> | query configuration (offset) |
| 5 | <code>ppstod get frame len</code> | query configuration |
| 6 | <code>ppstod get mode</code> | query mode |
| 7 | <code>ppstod get pulse-width</code> | query configuration |
| 8 | <code>ppstod get sarp-gps-week</code> | query configuration |
| 9 | <code>ppstod get sarp-utc-sec</code> | query security |
| 10 | <code>ppstod init</code> | init configuration |
| 11 | <code>ppstod set baud-rate ( 115200 &#124; 19200 &#124; 9600 &#124; 4800 &#124; 2400 )</code> | set configuration |
| 12 | <code>ppstod set delay &lt;UINT:delay&gt;</code> | set configuration (delay) |
| 13 | <code>ppstod set frame data offset &lt;UINT:offset&gt; value &lt;UINT:value&gt;</code> | set configuration (offset, value) |
| 14 | <code>ppstod set frame len &lt;UINT:len&gt;</code> | set configuration (len) |
| 15 | <code>ppstod set mode ( hardware &#124; software )</code> | set mode |
| 16 | <code>ppstod set pulse-width &lt;UINT:width&gt;</code> | set configuration (width) |
| 17 | <code>ppstod set sarp-gps-week &lt;UINT:week&gt;</code> | set configuration (week) |

## sdk（2 条）

SDK self-test: run built-in test groups/cases.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>sdk test group &lt;STRING:item&gt;</code> | test configuration (item) |
| 2 | <code>sdk test case-id &lt;UINT:start&gt; { &lt;UINT:end&gt; }</code> | test configuration (start, end) |

## diag_shell（1 条）

diagshell itself: exit.

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>exit</code> | 执行 exit |

## epon（99 条）

EPON MAC: registration, ranging, DBA, alarms (PON domain).

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>epon init</code> | init configuration |
| 2 | <code>epon get bypass-fec state</code> | query configuration |
| 3 | <code>epon set bypass-fec state ( disable &#124; enable )</code> | set configuration |
| 4 | <code>epon get llid-table &lt;UINT:index&gt;</code> | query table (index) |
| 5 | <code>epon get llid-table</code> | query table |
| 6 | <code>epon set llid-table &lt;UINT:index&gt; state ( disable &#124; enable )</code> | set table (index) |
| 7 | <code>epon set llid-table &lt;UINT:index&gt; llid &lt;UINT:llid&gt;</code> | set table (index, llid) |
| 8 | <code>epon set llid-table &lt;UINT:index&gt; report-timer &lt;UINT:timer&gt;</code> | set table (index, timer) |
| 9 | <code>epon get mpcp-gate action</code> | query action |
| 10 | <code>epon set mpcp-gate action ( asic-only &#124; trap-and-asic )</code> | set action |
| 11 | <code>epon get mpcp-invalid-len action</code> | query action |
| 12 | <code>epon set mpcp-invalid-len action ( drop &#124; pass )</code> | set action |
| 13 | <code>epon get register mode</code> | query mode |
| 14 | <code>epon set register mode ( asic &#124; sw )</code> | set mode |
| 15 | <code>epon get register llid-idx</code> | query register |
| 16 | <code>epon set register llid-idx &lt;UINT:index&gt;</code> | set register (index) |
| 17 | <code>epon get register state</code> | query register |
| 18 | <code>epon set register state ( disable &#124; enable )</code> | set register |
| 19 | <code>epon get register mac-address</code> | query MAC address |
| 20 | <code>epon set register mac-address &lt;MACADDR:mac&gt;</code> | set MAC address (mac) |
| 21 | <code>epon get register pendding-grant</code> | query register |
| 22 | <code>epon set register pendding-grant &lt;UINT:number&gt;</code> | set register (number) |
| 23 | <code>epon set force-laser-on state ( disable &#124; enable )</code> | set configuration |
| 24 | <code>epon get force-laser-on state</code> | query configuration |
| 25 | <code>epon get local-time</code> | query time |
| 26 | <code>epon get grant-shift</code> | query configuration |
| 27 | <code>epon set grant-shift &lt;UINT:number&gt;</code> | set configuration (number) |
| 28 | <code>epon get discovery-shift</code> | query configuration |
| 29 | <code>epon set discovery-shift &lt;UINT:number&gt;</code> | set configuration (number) |
| 30 | <code>epon get discovery-random-delay state</code> | query configuration |
| 31 | <code>epon set discovery-random-delay state ( disable &#124; enable )</code> | set configuration |
| 32 | <code>epon get mpcp-gate-trap type</code> | query trap |
| 33 | <code>epon set mpcp-gate-trap type ( all &#124; discovery &#124; normal )</code> | set RMA |
| 34 | <code>epon get reg-ack flag</code> | query configuration |
| 35 | <code>epon set reg-ack flag &lt;UINT:value&gt;</code> | set configuration (value) |
| 36 | <code>epon get reg-ack llid-idx</code> | query configuration |
| 37 | <code>epon set reg-ack llid-idx &lt;UINT:value&gt;</code> | set configuration (value) |
| 38 | <code>epon set reg-ack trigger</code> | set configuration |
| 39 | <code>epon get laser-on time</code> | query time |
| 40 | <code>epon set laser-on time &lt;UINT:value&gt;</code> | set time (value) |
| 41 | <code>epon get laser-off time</code> | query time |
| 42 | <code>epon set laser-off time &lt;UINT:value&gt;</code> | set time (value) |
| 43 | <code>epon get laser-on shift-time</code> | query time |
| 44 | <code>epon set laser-on shift-time &lt;UINT:value&gt;</code> | set time (value) |
| 45 | <code>epon get laser-off shift-time</code> | query time |
| 46 | <code>epon set laser-off shift-time &lt;UINT:value&gt;</code> | set time (value) |
| 47 | <code>epon get sync-time</code> | query time |
| 48 | <code>epon set sync-time &lt;UINT:value&gt;</code> | set time (value) |
| 49 | <code>epon active llid-idx &lt;UINT:value&gt;</code> | 执行 epon active llid-idx <UINT:value> |
| 50 | <code>epon de-active llid-idx &lt;UINT:value&gt;</code> | 执行 epon de-active llid-idx <UINT:value> |
| 51 | <code>epon set report-mode ( normal &#124; report-0-f &#124; force-0 &#124; force-f )</code> | set mode |
| 52 | <code>epon get report-mode</code> | query mode |
| 53 | <code>epon dump mib-counter { &lt;UINT:llididx&gt; }</code> | dump configuration (llididx) |
| 54 | <code>epon reset mib-counter { &lt;UINT:llididx&gt; }</code> | reset configuration (llididx) |
| 55 | <code>epon set us-fec state ( disable &#124; enable )</code> | set configuration |
| 56 | <code>epon get us-fec state</code> | query configuration |
| 57 | <code>epon set ds-fec state ( disable &#124; enable )</code> | set configuration |
| 58 | <code>epon get ds-fec state</code> | query configuration |
| 59 | <code>epon set fec-global state ( disable &#124; enable )</code> | set configuration |
| 60 | <code>epon get fec-global state</code> | query configuration |
| 61 | <code>epon set laser-polarity mode ( low &#124; high )</code> | set mode |
| 62 | <code>epon get laser-polarity mode</code> | query mode |
| 63 | <code>epon set laser-state mode ( normal &#124; force-on &#124; force-off )</code> | set mode |
| 64 | <code>epon get laser-state mode</code> | query mode |
| 65 | <code>epon set threshold-report llid-idx &lt;UINT:index&gt; queue-set &lt;UINT:qnum&gt; th1 &lt;UINT:th1&gt; th2 &lt;UINT:th2&gt;  th3 &lt;UINT:th3&gt;</code> | set port (index, qnum, th1) |
| 66 | <code>epon get threshold-report llid-idx &lt;UINT:index&gt;</code> | query port (index) |
| 67 | <code>epon set llid-table &lt;UINT:index&gt; llid &lt;UINT:llid&gt;</code> | set table (index, llid) |
| 68 | <code>epon set llid-table &lt;UINT:index&gt; report-timer &lt;UINT:timer&gt;</code> | set table (index, timer) |
| 69 | <code>epon get priority-to-sid llid-idx &lt;UINT:llid_idx&gt;</code> | query configuration (llid_idx) |
| 70 | <code>epon set priority-to-sid llid-idx &lt;UINT:llid_idx&gt; table &lt;UINT:index&gt;</code> | set table (llid_idx, index) |
| 71 | <code>epon set gate-analysis start ( all-gate &#124; discovery-gate )</code> | set configuration |
| 72 | <code>epon set gate-analysis start selected-llid &lt;UINT:llididx&gt;</code> | set configuration (llididx) |
| 73 | <code>epon dump gate-analysis from &lt;UINT:index1&gt; to &lt;UINT:index2&gt;</code> | dump configuration (index1, index2) |
| 74 | <code>epon set interrupt ( los &#124; register-ok &#124; mpcp-timeout &#124; time-drift &#124; 1pps ) state ( disable &#124; enable )</code> | set register |
| 75 | <code>epon dump debug timer</code> | dump time |
| 76 | <code>epon dump debug counter</code> | dump configuration |
| 77 | <code>epon set debug-timer ( adj-bc &#124; dy-adjbc &#124; rpt-tmg &#124; reg-tmg &#124; qu-tmg &#124; sch-lantency ) &lt;UINT:value&gt;</code> | set time (value) |
| 78 | <code>epon set rtt-adj ( increase &#124; decrease ) &lt;UINT:value&gt;</code> | set configuration (value) |
| 79 | <code>epon get rtt-adj</code> | query configuration |
| 80 | <code>epon set program-grant llid-idx &lt;UINT:index&gt; &lt;UINT:length&gt;</code> | set configuration (index, length) |
| 81 | <code>epon set stop-local-time state ( enable &#124; disable )</code> | set time (on/off) |
| 82 | <code>epon get stop-local-time state</code> | query time |
| 83 | <code>epon set stop-sync-olt-localtime state ( enable &#124; disable )</code> | set time (on/off) |
| 84 | <code>epon get stop-sync-olt-localtime state</code> | query time |
| 85 | <code>epon set grant-shift ( add &#124; del ) &lt;UINT:value&gt;</code> | set configuration (value) |
| 86 | <code>epon set test-reg ( PRG_EPON_GN0 &#124; PRG_EPON_GN1 &#124; PRG_EPON_GN2 ) &lt;UINT:value&gt;</code> | set configuration (value) |
| 87 | <code>epon get test-reg ( PRG_EPON_GN0 &#124; PRG_EPON_GN1 &#124; PRG_EPON_GN2 )</code> | query configuration |
| 88 | <code>epon set force-prbs ( off &#124; prbs31 &#124; prbs23 &#124; prbs15 &#124; prbs11 &#124; prbs09 &#124; prbs07 &#124; prbs03 )</code> | set configuration |
| 89 | <code>epon get force-prbs</code> | query configuration |
| 90 | <code>epon get multi-llid-mode</code> | query mode |
| 91 | <code>epon set multi-llid-mode ( 8-LLID-4-queue &#124; 4-LLID-8-queue )</code> | set mode |
| 92 | <code>epon set auto-powersaving state ( enable &#124; disable )</code> | set configuration (on/off) |
| 93 | <code>epon get auto-powersaving state</code> | query configuration |
| 94 | <code>epon set auto-powersaving-oe-recover-time &lt;UINT:value&gt;</code> | set time (value) |
| 95 | <code>epon get auto-powersaving-oe-recover-time</code> | query time |
| 96 | <code>epon set report-queue-set &lt;UINT:value&gt;</code> | set port (value) |
| 97 | <code>epon get report-queue-set</code> | query port |
| 98 | <code>epon set threshold-report queue &lt;UINT:index&gt; th1 &lt;UINT:th1&gt; th2 &lt;UINT:th2&gt;  th3 &lt;UINT:th3&gt;</code> | set port (index, th1, th2) |
| 99 | <code>epon get threshold-report queue &lt;UINT:index&gt;</code> | query port (index) |

## gpon（90 条）

GPON MAC: ONU activation, PLOAM, alarms (PON domain).

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>gpon set serialnumber &lt;STRING:sn&gt;</code> | set configuration (sn) |
| 2 | <code>gpon get serialnumber</code> | query configuration |
| 3 | <code>gpon set serial-number &lt;STRING:vendor_id&gt; &lt;UINT:serial_number&gt;</code> | set configuration (vendor_id, serial_number) |
| 4 | <code>gpon get serial-number</code> | query configuration |
| 5 | <code>gpon set serial-number-hex &lt;STRING:vendor_id&gt; &lt;STRING:serial_number&gt;</code> | set configuration (vendor_id, serial_number) |
| 6 | <code>gpon get serial-number-hex</code> | query configuration |
| 7 | <code>gpon set password &lt;STRING:password&gt;</code> | set configuration (password) |
| 8 | <code>gpon get password</code> | query configuration |
| 9 | <code>gpon set password-hex &lt;STRING:password&gt;</code> | set configuration (password) |
| 10 | <code>gpon get password-hex</code> | query configuration |
| 11 | <code>gpon set active-timer to1 &lt;UINT:to1_timer&gt; to2 &lt;UINT:to2_timer&gt;</code> | set time (to1_timer, to2_timer) |
| 12 | <code>gpon get active-timer</code> | query time |
| 13 | <code>gpon set ds-laser ( opt-los &#124; cdr-los ) state ( enable &#124; disable ) polarity ( high &#124; low )</code> | set configuration (on/off) |
| 14 | <code>gpon set ds-laser los-holdover ( enable &#124; disable )</code> | set configuration (on/off) |
| 15 | <code>gpon set ds-phy descramble ( enable &#124; disable )</code> | set configuration (on/off) |
| 16 | <code>gpon set ds-phy fec-state ( enable &#124; disable ) fec-threshold &lt;UINT:threshold&gt;</code> | set configuration (on/off) (threshold) |
| 17 | <code>gpon set ds-ploam ( drop-crc-error &#124; filter-onuid &#124; accept-broadcast ) ( enable &#124; disable )</code> | set OAM (on/off) |
| 18 | <code>gpon set ds-bwmap ( drop-crc-error &#124; filter-onuid &#124; strict-plen ) ( enable &#124; disable )</code> | set configuration (on/off) |
| 19 | <code>gpon set ds-gem assembly-threshold &lt;UINT:threshold&gt;</code> | set configuration (threshold) |
| 20 | <code>gpon set ds-eth drop-crc-error ( enable &#124; disable )</code> | set configuration (on/off) |
| 21 | <code>gpon set ds-eth pti-pettern &lt;UINT:pettern&gt; pti-mask &lt;UINT:mask&gt;</code> | set configuration (pettern, mask) |
| 22 | <code>gpon set ds-omci pti-pettern &lt;UINT:pettern&gt; pti-mask &lt;UINT:mask&gt;</code> | set configuration (pettern, mask) |
| 23 | <code>gpon get ( ds-laser &#124; ds-phy &#124; ds-ploam &#124; ds-bwmap &#124; ds-gem &#124; ds-eth &#124; ds-omci )</code> | query OAM |
| 24 | <code>gpon set us-laser on-offset &lt;UINT:on_offset&gt; off-offset &lt;UINT:off_offset&gt;</code> | set configuration (on_offset, off_offset) |
| 25 | <code>gpon set us-phy scramble ( enable &#124; disable )</code> | set configuration (on/off) |
| 26 | <code>gpon set us-phy burst-polarity ( high &#124; low )</code> | set configuration |
| 27 | <code>gpon set us-phy auto-sstart ( enable &#124; disable )</code> | set configuration (on/off) |
| 28 | <code>gpon set us-phy suppress-laser ( enable &#124; disable )</code> | set configuration (on/off) |
| 29 | <code>gpon set us-ploam state ( enable &#124; disable )</code> | set OAM (on/off) |
| 30 | <code>gpon set us-dbr state ( enable &#124; disable )</code> | set configuration (on/off) |
| 31 | <code>gpon get ( us-laser &#124; us-phy &#124; us-ploam &#124; us-dbr )</code> | query OAM |
| 32 | <code>gpon activate init-state ( o1 &#124; o7 )</code> | 执行 gpon activate init-state ( o1 | o7 ) |
| 33 | <code>gpon deactivate</code> | 执行 gpon deactivate |
| 34 | <code>gpon get onu-state</code> | query configuration |
| 35 | <code>gpon add tcont alloc-id &lt;UINT:id&gt;</code> | add configuration (id) |
| 36 | <code>gpon del tcont alloc-id &lt;UINT:id&gt;</code> | delete configuration (id) |
| 37 | <code>gpon get tcont alloc-id &lt;UINT:id&gt;</code> | query configuration (id) |
| 38 | <code>gpon add ds-flow flow-id &lt;UINT:id&gt; gem-port &lt;UINT:gem&gt; ether { multicast } { aes }</code> | add port (id, gem) |
| 39 | <code>gpon add ds-flow flow-id &lt;UINT:id&gt; gem-port &lt;UINT:gem&gt; omci { aes }</code> | add port (id, gem) |
| 40 | <code>gpon del ds-flow flow-id &lt;UINT:id&gt;</code> | delete configuration (id) |
| 41 | <code>gpon get ds-flow flow-id &lt;UINT:id&gt;</code> | query configuration (id) |
| 42 | <code>gpon add us-flow flow-id &lt;UINT:id&gt; gem-port &lt;UINT:gem&gt; ( ether &#124; omci )</code> | add port (id, gem) |
| 43 | <code>gpon del us-flow flow-id &lt;UINT:id&gt;</code> | delete configuration (id) |
| 44 | <code>gpon get us-flow flow-id &lt;UINT:id&gt;</code> | query configuration (id) |
| 45 | <code>gpon set multicast-filter ( broadcast-pass &#124; non-multicast-pass ) ( enable &#124; disable )</code> | set configuration (on/off) |
| 46 | <code>gpon set multicast-filter ( prefix-ip &#124; prefix-ip6 ) &lt;UINT:prefix&gt;</code> | set configuration (prefix) |
| 47 | <code>gpon set multicast-filter ( force-ip &#124; force-ip6 ) ( pass &#124; drop &#124; normal )</code> | set RMA |
| 48 | <code>gpon set multicast-filter filter-mode ( include &#124; exclude )</code> | set mode |
| 49 | <code>gpon get multicast-filter</code> | query configuration |
| 50 | <code>gpon add multicast-filter-entry mac-address &lt;MACADDR:mac&gt;</code> | add MAC address (mac) |
| 51 | <code>gpon del multicast-filter-entry mac-address &lt;MACADDR:mac&gt;</code> | delete MAC address (mac) |
| 52 | <code>gpon get multicast-filter-entry index &lt;UINT:index&gt;</code> | query entry (index) |
| 53 | <code>gpon set rdi ( enable &#124; disable )</code> | set configuration (on/off) |
| 54 | <code>gpon get rdi</code> | query configuration |
| 55 | <code>gpon get alarm-status</code> | query configuration |
| 56 | <code>gpon set tx-laser ( force-on &#124; force-off &#124; normal )</code> | set RMA |
| 57 | <code>gpon set tx-force-idle ( enable &#124; disable )</code> | set configuration (on/off) |
| 58 | <code>gpon set force-prbs ( off &#124; prbs31 &#124; prbs23 &#124; prbs15 &#124; prbs7 )</code> | set configuration |
| 59 | <code>gpon get tx</code> | query configuration |
| 60 | <code>gpon show ( gtc &#124; tcont &#124; ds-flow &#124; us-flow &#124; multicast-filter-entry )</code> | show entry |
| 61 | <code>gpon show counter global ( active &#124; ds-phy &#124; ds-plm &#124; ds-bw &#124; ds-gem &#124; ds-eth &#124; ds-omci &#124; us-phy &#124; us-dbr &#124; us-plm &#124; us-gem &#124; us-eth &#124; us-omci )</code> | show configuration |
| 62 | <code>gpon show counter tcont &lt;UINT:tcont_id&gt;</code> | show configuration (tcont_id) |
| 63 | <code>gpon show counter flow &lt;UINT:flow_id&gt;</code> | show configuration (flow_id) |
| 64 | <code>gpon init</code> | init configuration |
| 65 | <code>gpon deinit</code> | 执行 gpon deinit |
| 66 | <code>gpon set debug ( enable &#124; disable )</code> | set configuration (on/off) |
| 67 | <code>gpon set debug ( enable &#124; disable ) ( all &#124; error &#124; warning &#124; normal &#124; info &#124; ploam &#124; omci &#124; debug )</code> | set OAM (on/off) |
| 68 | <code>gpon reg-get page &lt;UINT:page&gt; offset &lt;UINT:offset&gt;</code> | 执行 gpon reg-get page <UINT:page> offset <UINT:offset> |
| 69 | <code>gpon reg-set page &lt;UINT:page&gt; offset &lt;UINT:offset&gt; value &lt;UINT:value&gt;</code> | 执行 gpon reg-set page <UINT:page> offset <UINT:offset> value <UINT:value> |
| 70 | <code>gpon unit-test &lt;UINT:id&gt;</code> | 执行 gpon unit-test <UINT:id> |
| 71 | <code>gpon pkt-gen-buf item &lt;UINT:item&gt; da &lt;MACADDR:dmac&gt; sa &lt;MACADDR:smac&gt; vid &lt;UINT:vid&gt; pattern &lt;UINT:pattern&gt; length &lt;UINT:length&gt;</code> | 执行 gpon pkt-gen-buf item <UINT:item> da <MACADDR:dmac> sa <MACADDR:smac> vid <UINT:vid> pattern <UINT:pattern> length <UINT:length> |
| 72 | <code>gpon pkt-gen-cfg item &lt;UINT:item&gt; tcont &lt;UINT:tcont&gt; gem &lt;UINT:gem&gt; tx-length &lt;UINT:length&gt; { omci }</code> | 执行 gpon pkt-gen-cfg item <UINT:item> tcont <UINT:tcont> gem <UINT:gem> tx-length <UINT:length> { omci } |
| 73 | <code>gpon omci-tx &lt;UINT:data1&gt; &lt;UINT:data2&gt; &lt;UINT:data3&gt; &lt;UINT:data4&gt; &lt;UINT:data5&gt; &lt;UINT:data6&gt; &lt;UINT:data7&gt; &lt;UINT:data8&gt; &lt;UINT:data9&gt; &lt;UINT:data10&gt; &lt;UINT:data11&gt; &lt;UINT:data12&gt;</code> | 执行 gpon omci-tx <UINT:data1> <UINT:data2> <UINT:data3> <UINT:data4> <UINT:data5> <UINT:data6> <UINT:data7> <UINT:data8> <UINT:data9> <UINT:data10> <UINT:data11> <UINT:data12> |
| 74 | <code>gpon set auto-tcont ( enable &#124; disable )</code> | set configuration (on/off) |
| 75 | <code>gpon get auto-tcont</code> | query configuration |
| 76 | <code>gpon set auto-boh ( enable &#124; disable )</code> | set configuration (on/off) |
| 77 | <code>gpon get auto-boh</code> | query configuration |
| 78 | <code>gpon set eqd-offset ( plus &#124; minus ) &lt;UINT:offset&gt;</code> | set configuration (offset) |
| 79 | <code>gpon get eqd-offset</code> | query configuration |
| 80 | <code>gpon set aes-framecnt &lt;UINT:framecnt&gt;</code> | set configuration (framecnt) |
| 81 | <code>gpon get aes-framecnt</code> | query configuration |
| 82 | <code>gpon set aes-key &lt;UINT:byte0&gt; &lt;UINT:byte1&gt; &lt;UINT:byte2&gt; &lt;UINT:byte3&gt; &lt;UINT:byte4&gt; &lt;UINT:byte5&gt; &lt;UINT:byte6&gt; &lt;UINT:byte7&gt; &lt;UINT:byte8&gt; &lt;UINT:byte9&gt; &lt;UINT:byte10&gt; &lt;UINT:byte11&gt; &lt;UINT:byte12&gt; &lt;UINT:byte13&gt; &lt;UINT:byte14&gt; &lt;UINT:byte15&gt;</code> | set configuration (byte0, byte1, byte2) |
| 83 | <code>gpon get bwmap &lt;UINT:count&gt; &lt;UINT:time&gt;</code> | query time (count, time) |
| 84 | <code>gpon get dbru-block-size</code> | query configuration |
| 85 | <code>gpon set dbru-block-size &lt;UINT:size&gt;</code> | set configuration (size) |
| 86 | <code>gpon set rogue-ont state ( enable &#124; disable )</code> | set configuration (on/off) |
| 87 | <code>gpon set ber-timer state ( enable &#124; disable )</code> | set time (on/off) |
| 88 | <code>gpon get rogue-sd-cnt</code> | query configuration |
| 89 | <code>gpon get pps-cnt</code> | query configuration |
| 90 | <code>gpon check omci-crc</code> | check configuration |

## ponmac（52 条）

PON MAC common layer (PON domain).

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

PBO: burst output / optical power parameters (PON domain).

| # | 命令 | 说明 |
|---|---|---|
| 1 | <code>pbo init</code> | init configuration |
| 2 | <code>pbo init gpon</code> | init PON |
| 3 | <code>pbo init epon</code> | init PON |
| 4 | <code>pbo init gpon us-page-size ( 128 &#124; 256 &#124; 512 ) ds-page-size ( 128 &#124; 256 &#124; 512 )</code> | init PON |
| 5 | <code>pbo init epon us-page-size ( 128 &#124; 256 &#124; 512 ) ds-page-size ( 128 &#124; 256 &#124; 512 )</code> | init PON |
| 6 | <code>pbo set stop-all threshold &lt;UINT:threshold&gt;</code> | set configuration (threshold) |
| 7 | <code>pbo get stop-all threshold</code> | query configuration |
| 8 | <code>pbo set stop-all state ( enable &#124; disable )</code> | set configuration (on/off) |
| 9 | <code>pbo get stop-all state</code> | query configuration |
| 10 | <code>pbo set dsc-runout dram &lt;UINT:dram_th&gt; sram &lt;UINT:sram_th&gt;</code> | set configuration (dram_th, sram_th) |
| 11 | <code>pbo set ( upstream &#124; downstream ) dsc-runout dram &lt;UINT:dram_th&gt; sram &lt;UINT:sram_th&gt;</code> | set configuration (dram_th, sram_th) |
| 12 | <code>pbo get dsc-runout</code> | query configuration |
| 13 | <code>pbo set system flowctrl-threshold ( off &#124; on ) threshold &lt;UINT:threshold&gt;</code> | set flow control (threshold) |
| 14 | <code>pbo get system flowctrl-threshold ( off &#124; on ) threshold</code> | query flow control |
| 15 | <code>pbo set sid &lt;UINT:sid&gt; flowctrl-threshold ( off &#124; on ) threshold &lt;UINT:threshold&gt;</code> | set flow control (sid, threshold) |
| 16 | <code>pbo get sid &lt;UINT:sid&gt; flowctrl-threshold ( off &#124; on ) threshold</code> | query flow control (sid) |
| 17 | <code>pbo set state ( enable &#124; disable )</code> | set configuration (on/off) |
| 18 | <code>pbo set ( upstream &#124; downstream ) state ( enable &#124; disable )</code> | set configuration (on/off) |
| 19 | <code>pbo get state</code> | query configuration |
| 20 | <code>pbo get status</code> | query configuration |
| 21 | <code>pbo get used-page</code> | query configuration |
| 22 | <code>pbo get flowcontrol current</code> | query configuration |
| 23 | <code>pbo get flowcontrol latch</code> | query configuration |
| 24 | <code>pbo clear used-page</code> | clear configuration |
| 25 | <code>pbo clear ( upstream &#124; downstream ) used-page</code> | clear configuration |
| 26 | <code>pbo clear flowcontrol latch</code> | clear configuration |
| 27 | <code>pbo clear counter group ( &lt;MASK_LIST:group&gt; &#124; all )</code> | clear configuration (group) |
| 28 | <code>pbo clear ( upstream &#124; downstream ) counter group ( &lt;MASK_LIST:group&gt; &#124; all )</code> | clear configuration (group) |
| 29 | <code>pbo clear counter pbo</code> | clear PBO |
| 30 | <code>pbo clear ( upstream &#124; downstream ) counter pbo</code> | clear PBO |
| 31 | <code>pbo clear counter ponnic</code> | clear PON |
| 32 | <code>pbo clear ( upstream &#124; downstream ) counter ponnic</code> | clear PON |
| 33 | <code>pbo set ( upstream &#124; downstream ) counter group &lt;UINT:grp&gt; sid ( &lt;MASK_LIST:sid&gt; &#124; all )</code> | set configuration (grp, sid) |
| 34 | <code>pbo get counter group &lt;UINT:grp&gt;</code> | query configuration (grp) |
| 35 | <code>pbo dump counter pbo</code> | dump PBO |
| 36 | <code>pbo dump counter ponnic</code> | dump PON |
| 37 | <code>pbo dump counter group ( &lt;MASK_LIST:group&gt; &#124; all )</code> | dump configuration (group) |
| 38 | <code>pbo dump config memory</code> | dump memory |
| 39 | <code>pbo set downstream sid2q sid ( &lt;MASK_LIST:sid&gt; &#124; all ) queue ( normal0 &#124; normal1 &#124; high )</code> | set RMA (sid) |
| 40 | <code>pbo get downstream sid2q sid ( &lt;MASK_LIST:sid&gt; &#124; all )</code> | query configuration (sid) |
| 41 | <code>pbo set downstream queue-scheduling ( round-robin &#124; strict-priority )</code> | set scheduling |
| 42 | <code>pbo get downstream queue-scheduling</code> | query scheduling |
| 43 | <code>pbo set downstream fc-ignore ( start &#124; stop ) threshold &lt;UINT:threshold&gt;</code> | set configuration (threshold) |
| 44 | <code>pbo get downstream fc-ignore ( start &#124; stop ) threshold</code> | query configuration |
| 45 | <code>pbo reset ( upstream &#124; downstream ) pbo</code> | reset PBO |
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

## 9. File-system interfaces

diagshell is the human entry point; the kernel also exposes proc nodes and a char device. They are not duplicates: proc is better for polling from scripts, `/dev/rtcore` is diagshell's private channel.

| Path | Type | Owner | Purpose |
|---|---|---|---|
| `/dev/rtcore` | char device, major 200 | `sdk/system/linux/rtcore/rtcore_drv.c` | ioctl channel used by every diagshell command |
| `/proc/eth_nic`, `/proc/eth_nic1`, `/proc/eth_nic2` | proc dirs (GMAC0/1/2) | `nicDriver/re8686_rtl9607c.c` | per-GMAC NIC statistics, registers, debug items; file names come from `rtk_ni_proc_table` |
| `/proc/igmp/dump/*` | read-only proc files | `igmpHookModule/rtk_igmp_proc.c` | IGMP membership and device config dumps (`devConfig` first) |
| `/proc/igmp/ctrl/*` | writable proc files | same | IGMP behaviour control |
| `/proc/rg`, `/proc/rg2` | proc dirs | `romeDriver/rtk_rg_*RomeDriver.c` | RG engine L3/NAT/PPPoE tables and counters |
| `/proc/phy_recovery/stop_recovery` | proc file | `dal/rtl9607c/dal_rtl9607c_switch.c` | write 1 to stop automatic PHY recovery |
| `/proc/ca_rtk/*` | proc dir | `dal/ca8277b/dal_ca8277b_ca_rtk.c` | CA-series debug/packet injection; absent on RTL8198D without a CA solution |

```sh
cat /proc/igmp/dump/devConfig
ls /proc/eth_nic
ls /proc/igmp/dump /proc/igmp/ctrl
```

Config layer:

| Path | Purpose |
|---|---|
| `/etc/scfg.txt` | factory switch config, copied to `/var/config/` at boot by `create_scfg_txt.sh` |
| `/var/config/scfg.txt` | runtime config; not overwritten when `/var/config/scfg.lock` exists |
| `/var/config/serdes/` | SerDes parameter text, guarded by `serdes.lock` |

Editing `scfg.txt` is the persistent path; diagshell commands are runtime debugging. Do not mix the two while troubleshooting.

## 10. Dangerous commands

| Command | Effect |
|---|---|
| `switch reset ( switch-core \| chip \| global )` | resets switch core / chip, all links drop |
| `debug reboot soc` | reboots the SoC |
| `register set <addr> <val>` | writes a switch-core register directly |
| `debug set memory / soc-memory <addr> <val>` | writes memory-mapped registers |
| `l2-table del all` | clears the whole L2 table, full flooding |
| `acl clear` / `classf clear` | removes all ACL/classifier rules |
| `mib reset counter global` | zeroes all counters; dump first |
| `switch set system-init ...` | replays init config over the running state |

## 11. Difference from RTL9617C

| | RTL9617C (Taurus) | RTL8198D (BPI BSP) |
|---|---|---|
| Private entry | debugfs files, read/write as command | diagshell subcommands over `/dev/rtcore` |
| Granularity | node + subcommands/keys | 38 modules, 2890 commands |
| Script friendliness | `echo > /sys/kernel/debug/...` | drive diagshell or ioctl directly |

RTL9617C is "file as interface"; RTL8198D BSP is "shell as interface".

## 12. Quick reference

| Goal | Command |
|---|---|
| all port status | `port get status port all` |
| autoneg abilities | `port get auto-nego port 1 ability` |
| force 1G full duplex | `port set mac-force port 1 ability 1000f flow-control enable` |
| enable/disable a port | `port set port 1 state disable` |
| read PHY register | `port get phy-reg port 1 page 0 register 0` |
| switch MAC | `switch get mac-address` |
| max frame length | `switch set max-pkt-len port all length 1536` |
| lookup a MAC entry | `l2-table get mac-ucast vid 100 mac-address 00:11:22:33:44:55` |
| pin a static entry | `l2-table add mac-ucast vid 100 mac-address 00:11:22:33:44:55 spn 2 static state enable` |
| flush L2 | `l2-table set flush mac-ucast` |
| aging time | `l2-table set aging-time 300` |
| create a VLAN | `vlan set vid 100 state enable` |
| add a port to VLAN | `vlan set member port 2 vid 100 state enable` |
| ACL rule | `acl set rule dmac data 00:11:22:33:44:55 mask ff:ff:ff:ff:ff:00` |
| ACL drop action | `acl set action drop` |
| enable ACL on port | `acl set port 1 state enable` |
| queue mapping | `qos get priority-to-queue port 1` |
| strict priority | `qos set scheduling algorithm port 1 queue-id 0 strict` |
| ingress rate limit | `bandwidth set ingress port 1 rate 100000` |
| mirroring | `mirror set state enable` |
| counters | `mib dump counter port 1` |
| reset counters | `mib reset counter port 1` |
| read a register | `register get 0x1000` |
| firmware version | `debug get version` |
| read PHY from debug plane | `debug get phy 1 0` |
| stop PHY recovery | `echo 1 > /proc/phy_recovery/stop_recovery` |

## 13. Known limits

- Semantics come from `.cli` definitions and `dal_rtl9607c_*` implementations, **not from a per-command regression on BPI-RT2 hardware**; ranges (VID limit, queue count, table depth) vary by chip and firmware build.
- PON modules (`epon`, `gpon`, `ponmac`, `pbo`) are listed for completeness; OMCI/timing are out of scope.
- The 554 `rg` commands depend on the `romeDriver` version and may change between BSP releases.
- Upstream DSA usage (`ip`/`bridge`) is not covered here.
