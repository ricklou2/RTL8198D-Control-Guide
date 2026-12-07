# RTL8198D 文件系统接口参考（/dev/rtcore 与 procfs）

> 这份文档只讲内核暴露的接口：字符设备、proc 节点、配置文件。
> diagshell 的 2890 条命令在另一份 `diagshell-reference.md` 里。

## 1. 三层接口

| 层 | 路径 | 谁在用 | 特点 |
|---|---|---|---|
| 字符设备 | `/dev/rtcore`（主设备号 200） | `librtk.so` → `diagshell` | ioctl，一条命令一次下发 |
| procfs | `/proc/eth_nic*`、`/proc/igmp/*`、`/proc/rg`、`/proc/rg2`、`/proc/phy_recovery` | 监控脚本、排障 | 大部分只读，少数可写 |
| 配置文件 | `/etc/scfg.txt`、`/var/config/scfg.txt`、`/var/config/serdes/` | 启动脚本 | 持久化配置 |

三者关系：`diagshell` 命令最终落到 `/dev/rtcore`；proc 是驱动另外挂出来的观测面；scfg 决定下次启动的初值。

## 2. `/dev/rtcore`

```c
#define RTCORE_DRV_MAJOR   200
#define RTCORE_DRV_NAME    "rtcore"
```

实现文件 `sdk/system/linux/rtcore/rtcore_drv.c`：`register_chrdev_region(MKDEV(200,0))` + `cdev_add`，`file_operations` 提供 `unlocked_ioctl = rtcore_ioctl`。`diagshell` 的每条命令经 `librtk.so` 转成一次 ioctl。

确认设备在位：

```sh
ls -l /dev/rtcore
cat /proc/devices | grep rtcore        # 应出现 200 rtcore
```

看不到设备节点时，说明 `insdrv.sh` 没跑到或 SDK 模块未加载；先查 `/etc/init.d/diagshell` 的启动日志。

想看清一条命令到底发了什么 ioctl：

```sh
strace -f -e trace=ioctl diagshell
```

**不要**自己直接 open `/dev/rtcore` 发 ioctl：ioctl 号与结构体是 SDK 私有 ABI，跟着 BSP 版本变。要做自动化，走 `diagshell` 或 `librtk.so`。

## 3. `/proc/eth_nic*`（GMAC 层）

`/proc/eth_nic`、`/proc/eth_nic1`、`/proc/eth_nic2` 是 GMAC0/1/2 的目录（符号链接名来自 `rtl8686_proc_dir_name_symlink[]`，实际目录名来自 `rtl8686_proc_dir_name[]`）。文件表在 `nicDriver/re8686_rtl9607c.c:11822` 的 `rtk_ni_proc_table[]`。

### 3.1 文件清单

| 文件 | 读 | 写 | 说明 |
|---|---|---|---|
| `dbg_level` | 读回当前调试开关 | 十六进制数 | 写用 `simple_strtoul(buf, NULL, 16)`，见 3.2 |
| `dbg_times` | 读回次数 | 十六进制数 | 调试打印重复次数 |
| `hw_reg` | **printk dump，不在 cat 输出** | 仅 `reset` / `swint` | 见 3.3 |
| `sw_cnt` | `seq_printf`，cat 可见 | 有写入口 | 软件收发计数，见 3.4 |
| `rx_ring` / `tx_ring` | 环状态 | — | 描述符环当前状态 |
| `rx_ring_detail` / `tx_ring_detail` | 逐描述符明细 | — | 环卡死时看这个 |
| `mem` | 驱动内存使用 | — | — |
| `dev_port_mapping` | 设备口 ↔ 交换机口映射 | 有写入口 | 端口号对不上时先看它 |
| `misc` | 版本/能力杂项 | — | — |
| `port2rxfunc` | 端口到收包函数绑定 | — | 多队列分流排查 |
| `padding_enable` | padding 开关 | 开关值 | 最小帧补齐 |
| `switch_mode` | 交换/网卡模式 | 有写入口 | 条件：`CONFIG_RTL8686_SWITCH` 且未开 L3 |
| `qos_cfg` | QoS 配置 | 有写入口 | **`CONFIG_RTK_SOC_RTL8198D`** |
| `asic_counter` | **printk 逐端口 dump** | 有写入口 | **`CONFIG_RTK_SOC_RTL8198D`** |
| `port_status` | **printk 逐端口 dump** | `get <port>` | **`CONFIG_RTK_SOC_RTL8198D`** |
| `skb_dynamic_allocate_disable` | 状态 | 开关值 | `isRoot=1`，挂在根目录 |
| `dynamic_sram_desc`、`hwnat_customized_version`、`hwnat_customized_check_tx_done` | — | — | `CONFIG_RTL9607C_SERIES` + `HWNAT_CUSTOMIZE` |
| `wifi_tx_qos_mapping` | — | — | `CONFIG_RTL8192CD` |
| `tx_tdu_poll` | 轮询状态 | 有写入口 | `TX_KICK_RING_USING_POLLING` |

### 3.2 `dbg_level` / `dbg_times`

写的是**十六进制**，不是十进制：

```sh
echo 1f > /proc/eth_nic/dbg_level     # 打开 0x1f 这几类调试打印
echo 3  > /proc/eth_nic/dbg_times     # 重复 3 次
cat /proc/eth_nic/dbg_level           # 读回当前值
```

打开后调试信息进内核日志，不在 proc 文件里：

```sh
dmesg -w | grep -i rtl
```

排障完记得写回 `0`，否则高频打印会拖慢转发。

### 3.3 `hw_reg`——最容易被误解的节点

读操作的实现是**一串 `printk`**，`seq_file` 的返回值是 0：

```c
printk(KERN_CONT "ETHBASE =0x%08x\n", data->base);
printk(KERN_CONT "IDR =%2.2x...\n", ...);
printk(KERN_CONT "TXOKCNT =0x%04x  RXOKCNT =0x%04x\n", ...);
...
return len;   /* len 始终 0 */
```

所以 `cat /proc/eth_nic/hw_reg` 看起来是空的，内容其实在 dmesg：

```sh
cat /proc/eth_nic/hw_reg; dmesg | tail -60
```

一次 dump 覆盖的寄存器（按代码顺序）：`ETHBASE`、`IDR0-5`、`MAR0-7`、`TXOKCNT`、`RXOKCNT`、`TXERR`、`RXERRR`、`MISSPKT`、`FAE`、`TX1COL`、`TXMCOL`、`RXOKPHY`、`RXOKBRD`、`RXOKMUL`、`TXABT`、`TXUNDRN`、`RDUMISSPKT`、`TRSR`、`CMD`、`IMR`、`ISR`、`TCR`、`ISR1`、`IMR0`、`RCR`、`CPUtagCR`、`CONFIG_REG`、`CPUtag1CR`、`MSR`、`VLAN_REG`、`VLAN1_REG`、`LEDCR`，以及每个 TX/RX 环的 `TxFDPn`/`TxCDOn`/`RxRingSizen`/`RxFDPn`/`RxCDOn`、`RRING_ROUTING1-7`、`IO_CMD`、`IO_CMD1`、`DIAG1_REG`。

写操作只认两个字符串，其它一律 `error input !`：

```sh
echo reset > /proc/eth_nic/hw_reg     # 调 re8670_reset()，复位 GMAC
echo swint > /proc/eth_nic/hw_reg     # 写 SWINT_REG bit24，触发软件中断
```

比较用的是 `strncmp(strptr,"reset",5)` / `strncmp(strptr,"swint",5)`，所以前 5 个字符必须对；`reset` 会复位 MAC，链路会断一下。

### 3.4 `sw_cnt`

这个节点用 `seq_printf`，`cat` 能直接看到：

```sh
cat /proc/eth_nic/sw_cnt
```

输出是成对的计数，例如：

```
rx_hw_num            :        123456    rx_sw_num            :        123450
rer_runt             :             0    rer_ovf              :             0
rdu                  :             0    frag                 :             0
```

含义：`rx_hw_num` 硬件收到的包数，`rx_sw_num` 软件处理的包数，两者长期不等说明环或中断有问题；`rer_runt` 短帧、`rer_ovf` 溢出、`rdu` 描述符不可用、`frag` 分片。

### 3.5 `port_status`

读操作遍历所有存在的端口，调 `port_dump_info()`，**同样是 printk**：

```c
printk(KERN_CONT "Port:%d Status:%s Speed:%s Duplex:%s TX_FC:%s RX_FC:%s\n", ...);
```

所以：

```sh
cat /proc/eth_nic/port_status; dmesg | tail -12
```

输出形如（`Str_portLinkStatus` / `Str_portSpeed` / `Str_portDuplex` / `Str_enDisplay` 决定具体字符串）：

```
Port:0 Status:link Speed:1000M Duplex:full TX_FC:enable RX_FC:enable
```

写操作支持按单端口触发一次 dump：

```sh
echo "get 3" > /proc/eth_nic/port_status
dmesg | tail -3
```

写错格式会打印 `error!` 并调用 `port_status_help()` 给出用法。

**这条比 diagshell 的 `port get status` 更底层**：它走 NIC 的 DAL，不经 CLI 解析，适合脚本里确认"端口在交换机侧到底是什么状态"。

### 3.6 `asic_counter`

读操作逐端口调 `asic_counter_dump_info()`，也是 printk：

```sh
cat /proc/eth_nic/asic_counter; dmesg | tail -40
```

写入口可清计数或设模式，具体参数以 `asic_counter_write` 的解析为准（不同 BSP 版本可能改）。

### 3.7 `dev_port_mapping`

端口号错位时第一个该看的文件：

```sh
cat /proc/eth_nic/dev_port_mapping
```

它给出 Linux 设备口（`eth0`/`eth1`…）与交换机端口号的对应。BSP 的 dts 改了 `reg`/`phy-handle` 之后，这个映射会和直觉不一致。

## 4. `/proc/igmp`

两个子目录，15 个可写 + 6 个只读：

| 目录 | 文件 | 读写 |
|---|---|---|
| `dump/` | `devConfig`、`memUsed`、`igmpInfo`、`igmpDebug`、`devStatistic`、`nextGroupStatistic` | 只读（`S_IRUGO`） |
| `ctrl/` | `igmpConfig`、`igmp6Config`、`brConfig`、`whiteList`、`blackList`、`ignoreGroup`、`groupWeight`、`igmphook`、`hwControl`、`hwCbMode`、`internalCtrlProc`、`unknownFlood`、`trapWlanToPS`、`skbMarkExtraSwitchPortId`、`mrouteMapping` | 可写 |

典型用法：

```sh
cat /proc/igmp/dump/igmpInfo        # 当前组与成员
cat /proc/igmp/dump/devConfig       # 设备级配置
cat /proc/igmp/ctrl/whiteList       # 白名单
echo ... > /proc/igmp/ctrl/igmpConfig
```

**关键点**：diagshell 的 `igmp` 模块只有 18 条配置命令，没有"列出成员"的命令；成员表只在这里。排"组播不转发"时先看 `dump/igmpInfo`，再看 `ctrl/whiteList` / `ctrl/ignoreGroup` 是否把组挡了。

## 5. `/proc/rg` 与 `/proc/rg2`

`romeDriver/rtk_rg_*RomeDriver.c` 建的 RG 引擎目录：

```sh
ls /proc/rg /proc/rg2
```

`rg2` 是分组子目录的父节点，里面按功能分组挂 L3 路由、NAT、PPPoE、隧道等表项的转储文件。文件集合随 `romeDriver` 版本变化，且部分文件是"写命令、读结果"的交互式节点——先 `cat` 一个文件看它的 usage 回显，再决定写什么。

## 6. `/proc/phy_recovery`

```sh
cat /proc/phy_recovery/stop_recovery
echo 1 > /proc/phy_recovery/stop_recovery
```

写 1 停止 PHY 自动恢复流程。用途：链路反复抖动、PHY 被自动复位导致你抓不到现场时，先停掉恢复，再读 `port_status` 和 `hw_reg` 看真实寄存器；排完写回 0（或重启恢复）。

这个节点由 `dal/rtl9607c/dal_rtl9607c_switch.c` 创建，只在 9607C 平台存在。

## 7. 配置文件层

| 路径 | 作用 | 覆盖规则 |
|---|---|---|
| `/etc/scfg.txt` | 出厂/默认交换机配置文本 | 启动时由 `create_scfg_txt.sh` 拷到 `/var/config/` |
| `/var/config/scfg.txt` | 运行态配置 | 存在 `/var/config/scfg.lock` 时**不覆盖** |
| `/etc/default_scfg.txt`、`/etc/default_scfg.bak` | 默认与备份 | 同上，跟随 scfg 拷贝 |
| `/var/config/serdes/` | SerDes 参数文本 | 存在 `serdes.lock` 时不覆盖 |

改配置的正路是改 `scfg.txt` 再重启（或让上层脚本重放），不是敲一堆 diagshell 命令就以为保存了。看到 `scfg.lock` 时要知道：**它在保护现场配置不被启动脚本冲掉**，删除它等于让下次启动回到默认。

## 8. 排障套路

1. `cat` 没输出，先看 `dmesg`。`hw_reg`、`port_status`、`asic_counter` 都是 printk 型节点，`cat` 只负责触发。
2. 端口号对不上，看 `dev_port_mapping` 和 `ls -l /proc/eth_nic*`。
3. 收包数对不上，看 `sw_cnt` 的 `rx_hw_num` / `rx_sw_num`。
4. 链路抖动，先停 `phy_recovery`，再 dump `hw_reg`。
5. 组播异常，看 `/proc/igmp/dump/*` 与 `ctrl/*`，不要只信 diagshell 的 `igmp` 配置回显。
6. 配置重启丢失，查 `scfg.txt` 与 `scfg.lock`。
