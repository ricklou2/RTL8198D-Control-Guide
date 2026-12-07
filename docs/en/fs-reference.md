# RTL8198D File-System Interfaces (/dev/rtcore and procfs)

> This document covers kernel-exposed interfaces: the char device, proc nodes, config files.
> The 2890 diagshell commands are in `diagshell-reference.md`.

## 1. Three layers

| Layer | Path | Used by | Notes |
|---|---|---|---|
| char device | `/dev/rtcore` (major 200) | `librtk.so` → `diagshell` | ioctl, one per command |
| procfs | `/proc/eth_nic*`, `/proc/igmp/*`, `/proc/rg`, `/proc/rg2`, `/proc/phy_recovery` | monitoring, debugging | mostly read-only |
| config files | `/etc/scfg.txt`, `/var/config/scfg.txt`, `/var/config/serdes/` | boot scripts | persistence |

## 2. `/dev/rtcore`

```c
#define RTCORE_DRV_MAJOR   200
#define RTCORE_DRV_NAME    "rtcore"
```

`rtcore_drv.c` registers the region, adds the cdev and sets `unlocked_ioctl = rtcore_ioctl`.

```sh
ls -l /dev/rtcore
cat /proc/devices | grep rtcore        # 200 rtcore
strace -f -e trace=ioctl diagshell     # see what a command really sends
```

Do not open the device and issue ioctls yourself: the numbers and structs are a private ABI that changes with BSP releases.

## 3. `/proc/eth_nic*` (per GMAC)

`eth_nic`, `eth_nic1`, `eth_nic2` are directories for GMAC0/1/2. File table: `rtk_ni_proc_table[]` at `nicDriver/re8686_rtl9607c.c:11822`.

| File | Read | Write | Notes |
|---|---|---|---|
| `dbg_level` | current level | hex value | `simple_strtoul(buf, NULL, 16)` |
| `dbg_times` | repeat count | hex value | debug print repeats |
| `hw_reg` | **printk dump, empty `cat`** | `reset` / `swint` only | see 3.2 |
| `sw_cnt` | `seq_printf`, visible via cat | writable | RX/TX software counters |
| `rx_ring` / `tx_ring` | ring state | — | — |
| `rx_ring_detail` / `tx_ring_detail` | per-descriptor detail | — | use when a ring stalls |
| `mem` | driver memory | — | — |
| `dev_port_mapping` | device ↔ switch port map | writable | check when port numbers look wrong |
| `misc` | version/capability | — | — |
| `port2rxfunc` | port-to-RX-function | — | multi-queue debugging |
| `padding_enable` | padding switch | value | minimum-frame padding |
| `switch_mode` | switch/NIC mode | writable | `CONFIG_RTL8686_SWITCH` without L3 |
| `qos_cfg` | QoS config | writable | **`CONFIG_RTK_SOC_RTL8198D`** |
| `asic_counter` | **printk per-port dump** | writable | **`CONFIG_RTK_SOC_RTL8198D`** |
| `port_status` | **printk per-port dump** | `get <port>` | **`CONFIG_RTK_SOC_RTL8198D`** |
| `skb_dynamic_allocate_disable` | state | value | root entry |
| `dynamic_sram_desc`, `hwnat_customized_*` | — | — | `CONFIG_RTL9607C_SERIES` + `HWNAT_CUSTOMIZE` |
| `wifi_tx_qos_mapping` | — | — | `CONFIG_RTL8192CD` |
| `tx_tdu_poll` | polling state | writable | `TX_KICK_RING_USING_POLLING` |

### 3.1 `dbg_level` / `dbg_times`

Written in **hex**, not decimal:

```sh
echo 1f > /proc/eth_nic/dbg_level
echo 3  > /proc/eth_nic/dbg_times
cat /proc/eth_nic/dbg_level
dmesg -w | grep -i rtl
```

Reset to `0` when done; verbose printing slows forwarding.

### 3.2 `hw_reg` — the most misunderstood node

Its read path is a series of `printk` calls and returns `len = 0`:

```c
printk(KERN_CONT "ETHBASE =0x%08x\n", data->base);
printk(KERN_CONT "TXOKCNT =0x%04x  RXOKCNT =0x%04x\n", ...);
return len;   /* always 0 */
```

So `cat` looks empty; the data is in dmesg:

```sh
cat /proc/eth_nic/hw_reg; dmesg | tail -60
```

The dump covers `ETHBASE`, `IDR0-5`, `MAR0-7`, `TXOKCNT`, `RXOKCNT`, `TXERR`, `RXERRR`, `MISSPKT`, `FAE`, `TX1COL`, `TXMCOL`, `RXOKPHY`, `RXOKBRD`, `RXOKMUL`, `TXABT`, `TXUNDRN`, `RDUMISSPKT`, `TRSR`, `CMD`, `IMR`, `ISR`, `TCR`, `ISR1`, `IMR0`, `RCR`, `CPUtagCR`, `CONFIG_REG`, `CPUtag1CR`, `MSR`, `VLAN_REG`, `VLAN1_REG`, `LEDCR`, per-ring `TxFDPn`/`TxCDOn`/`RxRingSizen`/`RxFDPn`/`RxCDOn`, `RRING_ROUTING1-7`, `IO_CMD`, `IO_CMD1`, `DIAG1_REG`.

Only two write strings are accepted, matched by `strncmp(...,5)`:

```sh
echo reset > /proc/eth_nic/hw_reg     # re8670_reset(), MAC resets, link drops
echo swint > /proc/eth_nic/hw_reg     # SWINT_REG bit24
```

Anything else prints `error input !`.

### 3.3 `sw_cnt`

Uses `seq_printf`, so `cat` works:

```
rx_hw_num   : 123456    rx_sw_num   : 123450
rer_runt    :      0    rer_ovf     :      0
rdu         :      0    frag        :      0
```

Persistent mismatch between `rx_hw_num` and `rx_sw_num` points at a ring or interrupt problem; `rer_runt` short frames, `rer_ovf` overflow, `rdu` descriptor unavailable, `frag` fragments.

### 3.4 `port_status`

Read iterates over existing ports and calls `port_dump_info()`, again via **printk**:

```
Port:0 Status:link Speed:1000M Duplex:full TX_FC:enable RX_FC:enable
```

```sh
cat /proc/eth_nic/port_status; dmesg | tail -12
echo "get 3" > /proc/eth_nic/port_status; dmesg | tail -3
```

Badly formed writes print `error!` and call `port_status_help()`. This path bypasses the CLI parser and goes straight to the NIC DAL.

### 3.5 `asic_counter`

Read calls `asic_counter_dump_info()` per port, printk again:

```sh
cat /proc/eth_nic/asic_counter; dmesg | tail -40
```

## 4. `/proc/igmp`

| Directory | Files | Access |
|---|---|---|
| `dump/` | `devConfig`, `memUsed`, `igmpInfo`, `igmpDebug`, `devStatistic`, `nextGroupStatistic` | read-only (`S_IRUGO`) |
| `ctrl/` | `igmpConfig`, `igmp6Config`, `brConfig`, `whiteList`, `blackList`, `ignoreGroup`, `groupWeight`, `igmphook`, `hwControl`, `hwCbMode`, `internalCtrlProc`, `unknownFlood`, `trapWlanToPS`, `skbMarkExtraSwitchPortId`, `mrouteMapping` | writable |

The diagshell `igmp` module has only 18 configuration commands and no membership listing; the membership tables exist only here. Debug a non-forwarding group with `dump/igmpInfo` plus `ctrl/whiteList` / `ctrl/ignoreGroup`.

## 5. `/proc/rg` and `/proc/rg2`

RG engine dumps from `romeDriver/rtk_rg_*RomeDriver.c`. `rg2` parents the grouped subdirs. File sets vary with the `romeDriver` version, and some nodes are interactive (write a command, read a result) — `cat` one first to see its usage.

## 6. `/proc/phy_recovery`

```sh
cat /proc/phy_recovery/stop_recovery
echo 1 > /proc/phy_recovery/stop_recovery
```

Write 1 to stop automatic PHY recovery. Use it when a link keeps flapping and auto-reset destroys the evidence; dump `port_status` / `hw_reg`, then write 0 back. Created by `dal/rtl9607c/dal_rtl9607c_switch.c`, 9607C only.

## 7. Config files

| Path | Purpose | Overwrite rule |
|---|---|---|
| `/etc/scfg.txt` | factory switch config | copied to `/var/config/` at boot |
| `/var/config/scfg.txt` | runtime config | **not** overwritten while `/var/config/scfg.lock` exists |
| `/etc/default_scfg.txt`, `/etc/default_scfg.bak` | default and backup | follow scfg copy |
| `/var/config/serdes/` | SerDes parameters | guarded by `serdes.lock` |

Persistence means editing `scfg.txt` and restarting (or replaying via an upper-layer script). Deleting `scfg.lock` means the next boot falls back to defaults.

## 8. Troubleshooting order

1. `cat` empty → check `dmesg`; `hw_reg`, `port_status`, `asic_counter` are printk nodes.
2. Port numbers wrong → `dev_port_mapping`, `ls -l /proc/eth_nic*`.
3. RX counts diverge → `sw_cnt` (`rx_hw_num` vs `rx_sw_num`).
4. Link flapping → stop `phy_recovery`, then dump `hw_reg`.
5. Multicast issues → `/proc/igmp/dump/*` and `ctrl/*`.
6. Config lost on reboot → `scfg.txt` and `scfg.lock`.
