# RTL8198D 檔案系統介面參考（/dev/rtcore 與 procfs）

> 這份文件只講核心暴露的介面：字元裝置、proc 節點、配置檔案。
> diagshell 的 2890 條命令在另一份 `diagshell-reference.md` 裡。

## 1. 三層介面

| 層 | 路徑 | 誰在用 | 特點 |
|---|---|---|---|
| 字元裝置 | `/dev/rtcore`（主裝置號 200） | `librtk.so` → `diagshell` | ioctl，一條命令一次下發 |
| procfs | `/proc/eth_nic*`、`/proc/igmp/*`、`/proc/rg`、`/proc/rg2`、`/proc/phy_recovery` | 監控指令碼、排障 | 大部分只讀，少數可寫 |
| 配置檔案 | `/etc/scfg.txt`、`/var/config/scfg.txt`、`/var/config/serdes/` | 啟動指令碼 | 持久化配置 |

三者關係：`diagshell` 命令最終落到 `/dev/rtcore`；proc 是驅動另外掛出來的觀測面；scfg 決定下次啟動的初值。

## 2. `/dev/rtcore`

```c
#define RTCORE_DRV_MAJOR   200
#define RTCORE_DRV_NAME    "rtcore"
```

實現檔案 `sdk/system/linux/rtcore/rtcore_drv.c`：`register_chrdev_region(MKDEV(200,0))` + `cdev_add`，`file_operations` 提供 `unlocked_ioctl = rtcore_ioctl`。`diagshell` 的每條命令經 `librtk.so` 轉成一次 ioctl。

確認裝置在位：

```sh
ls -l /dev/rtcore
cat /proc/devices | grep rtcore        # 應出現 200 rtcore
```

看不到裝置節點時，說明 `insdrv.sh` 沒跑到或 SDK 模組未載入；先查 `/etc/init.d/diagshell` 的啟動日誌。

想看清一條命令到底發了什麼 ioctl：

```sh
strace -f -e trace=ioctl diagshell
```

**不要**自己直接 open `/dev/rtcore` 發 ioctl：ioctl 號與結構體是 SDK 私有 ABI，跟著 BSP 版本變。要做自動化，走 `diagshell` 或 `librtk.so`。

## 3. `/proc/eth_nic*`（GMAC 層）

`/proc/eth_nic`、`/proc/eth_nic1`、`/proc/eth_nic2` 是 GMAC0/1/2 的目錄（符號連結名來自 `rtl8686_proc_dir_name_symlink[]`，實際目錄名來自 `rtl8686_proc_dir_name[]`）。檔案表在 `nicDriver/re8686_rtl9607c.c:11822` 的 `rtk_ni_proc_table[]`。

### 3.1 檔案清單

| 檔案 | 讀 | 寫 | 說明 |
|---|---|---|---|
| `dbg_level` | 讀回當前除錯開關 | 十六進位制數 | 寫用 `simple_strtoul(buf, NULL, 16)`，見 3.2 |
| `dbg_times` | 讀回次數 | 十六進位制數 | 除錯列印重複次數 |
| `hw_reg` | **printk dump，不在 cat 輸出** | 僅 `reset` / `swint` | 見 3.3 |
| `sw_cnt` | `seq_printf`，cat 可見 | 有寫入口 | 軟體收發計數，見 3.4 |
| `rx_ring` / `tx_ring` | 環狀態 | — | 描述符環當前狀態 |
| `rx_ring_detail` / `tx_ring_detail` | 逐描述符明細 | — | 環卡死時看這個 |
| `mem` | 驅動記憶體使用 | — | — |
| `dev_port_mapping` | 裝置口 ↔ 交換機口對映 | 有寫入口 | 埠號對不上時先看它 |
| `misc` | 版本/能力雜項 | — | — |
| `port2rxfunc` | 埠到收包函式繫結 | — | 多佇列分流排查 |
| `padding_enable` | padding 開關 | 開關值 | 最小幀補齊 |
| `switch_mode` | 交換/網絡卡模式 | 有寫入口 | 條件：`CONFIG_RTL8686_SWITCH` 且未開 L3 |
| `qos_cfg` | QoS 配置 | 有寫入口 | **`CONFIG_RTK_SOC_RTL8198D`** |
| `asic_counter` | **printk 逐埠 dump** | 有寫入口 | **`CONFIG_RTK_SOC_RTL8198D`** |
| `port_status` | **printk 逐埠 dump** | `get <port>` | **`CONFIG_RTK_SOC_RTL8198D`** |
| `skb_dynamic_allocate_disable` | 狀態 | 開關值 | `isRoot=1`，掛在根目錄 |
| `dynamic_sram_desc`、`hwnat_customized_version`、`hwnat_customized_check_tx_done` | — | — | `CONFIG_RTL9607C_SERIES` + `HWNAT_CUSTOMIZE` |
| `wifi_tx_qos_mapping` | — | — | `CONFIG_RTL8192CD` |
| `tx_tdu_poll` | 輪詢狀態 | 有寫入口 | `TX_KICK_RING_USING_POLLING` |

### 3.2 `dbg_level` / `dbg_times`

寫的是**十六進位制**，不是十進位制：

```sh
echo 1f > /proc/eth_nic/dbg_level     # 開啟 0x1f 這幾類除錯列印
echo 3  > /proc/eth_nic/dbg_times     # 重複 3 次
cat /proc/eth_nic/dbg_level           # 讀回當前值
```

開啟後除錯資訊進核心日誌，不在 proc 檔案裡：

```sh
dmesg -w | grep -i rtl
```

排障完記得寫回 `0`，否則高頻列印會拖慢轉發。

### 3.3 `hw_reg`——最容易被誤解的節點

讀操作的實現是**一串 `printk`**，`seq_file` 的返回值是 0：

```c
printk(KERN_CONT "ETHBASE =0x%08x\n", data->base);
printk(KERN_CONT "IDR =%2.2x...\n", ...);
printk(KERN_CONT "TXOKCNT =0x%04x  RXOKCNT =0x%04x\n", ...);
...
return len;   /* len 始終 0 */
```

所以 `cat /proc/eth_nic/hw_reg` 看起來是空的，內容其實在 dmesg：

```sh
cat /proc/eth_nic/hw_reg; dmesg | tail -60
```

一次 dump 覆蓋的暫存器（按程式碼順序）：`ETHBASE`、`IDR0-5`、`MAR0-7`、`TXOKCNT`、`RXOKCNT`、`TXERR`、`RXERRR`、`MISSPKT`、`FAE`、`TX1COL`、`TXMCOL`、`RXOKPHY`、`RXOKBRD`、`RXOKMUL`、`TXABT`、`TXUNDRN`、`RDUMISSPKT`、`TRSR`、`CMD`、`IMR`、`ISR`、`TCR`、`ISR1`、`IMR0`、`RCR`、`CPUtagCR`、`CONFIG_REG`、`CPUtag1CR`、`MSR`、`VLAN_REG`、`VLAN1_REG`、`LEDCR`，以及每個 TX/RX 環的 `TxFDPn`/`TxCDOn`/`RxRingSizen`/`RxFDPn`/`RxCDOn`、`RRING_ROUTING1-7`、`IO_CMD`、`IO_CMD1`、`DIAG1_REG`。

寫操作只認兩個字串，其它一律 `error input !`：

```sh
echo reset > /proc/eth_nic/hw_reg     # 調 re8670_reset()，復位 GMAC
echo swint > /proc/eth_nic/hw_reg     # 寫 SWINT_REG bit24，觸發軟體中斷
```

比較用的是 `strncmp(strptr,"reset",5)` / `strncmp(strptr,"swint",5)`，所以前 5 個字元必須對；`reset` 會復位 MAC，鏈路會斷一下。

### 3.4 `sw_cnt`

這個節點用 `seq_printf`，`cat` 能直接看到：

```sh
cat /proc/eth_nic/sw_cnt
```

輸出是成對的計數，例如：

```
rx_hw_num            :        123456    rx_sw_num            :        123450
rer_runt             :             0    rer_ovf              :             0
rdu                  :             0    frag                 :             0
```

含義：`rx_hw_num` 硬體收到的包數，`rx_sw_num` 軟體處理的包數，兩者長期不等說明環或中斷有問題；`rer_runt` 短幀、`rer_ovf` 溢位、`rdu` 描述符不可用、`frag` 分片。

### 3.5 `port_status`

讀操作遍歷所有存在的埠，調 `port_dump_info()`，**同樣是 printk**：

```c
printk(KERN_CONT "Port:%d Status:%s Speed:%s Duplex:%s TX_FC:%s RX_FC:%s\n", ...);
```

所以：

```sh
cat /proc/eth_nic/port_status; dmesg | tail -12
```

輸出形如（`Str_portLinkStatus` / `Str_portSpeed` / `Str_portDuplex` / `Str_enDisplay` 決定具體字串）：

```
Port:0 Status:link Speed:1000M Duplex:full TX_FC:enable RX_FC:enable
```

寫操作支援按單埠觸發一次 dump：

```sh
echo "get 3" > /proc/eth_nic/port_status
dmesg | tail -3
```

寫錯格式會列印 `error!` 並呼叫 `port_status_help()` 給出用法。

**這條比 diagshell 的 `port get status` 更底層**：它走 NIC 的 DAL，不經 CLI 解析，適合指令碼里確認"埠在交換機側到底是什麼狀態"。

### 3.6 `asic_counter`

讀操作逐埠調 `asic_counter_dump_info()`，也是 printk：

```sh
cat /proc/eth_nic/asic_counter; dmesg | tail -40
```

寫入口可清計數或設模式，具體引數以 `asic_counter_write` 的解析為準（不同 BSP 版本可能改）。

### 3.7 `dev_port_mapping`

埠號錯位時第一個該看的檔案：

```sh
cat /proc/eth_nic/dev_port_mapping
```

它給出 Linux 裝置口（`eth0`/`eth1`…）與交換機埠號的對應。BSP 的 dts 改了 `reg`/`phy-handle` 之後，這個對映會和直覺不一致。

## 4. `/proc/igmp`

兩個子目錄，15 個可寫 + 6 個只讀：

| 目錄 | 檔案 | 讀寫 |
|---|---|---|
| `dump/` | `devConfig`、`memUsed`、`igmpInfo`、`igmpDebug`、`devStatistic`、`nextGroupStatistic` | 只讀（`S_IRUGO`） |
| `ctrl/` | `igmpConfig`、`igmp6Config`、`brConfig`、`whiteList`、`blackList`、`ignoreGroup`、`groupWeight`、`igmphook`、`hwControl`、`hwCbMode`、`internalCtrlProc`、`unknownFlood`、`trapWlanToPS`、`skbMarkExtraSwitchPortId`、`mrouteMapping` | 可寫 |

典型用法：

```sh
cat /proc/igmp/dump/igmpInfo        # 當前組與成員
cat /proc/igmp/dump/devConfig       # 裝置級配置
cat /proc/igmp/ctrl/whiteList       # 白名單
echo ... > /proc/igmp/ctrl/igmpConfig
```

**關鍵點**：diagshell 的 `igmp` 模組只有 18 條配置命令，沒有"列出成員"的命令；成員表只在這裡。排"組播不轉發"時先看 `dump/igmpInfo`，再看 `ctrl/whiteList` / `ctrl/ignoreGroup` 是否把組擋了。

## 5. `/proc/rg` 與 `/proc/rg2`

`romeDriver/rtk_rg_*RomeDriver.c` 建的 RG 引擎目錄：

```sh
ls /proc/rg /proc/rg2
```

`rg2` 是分組子目錄的父節點，裡面按功能分組掛 L3 路由、NAT、PPPoE、隧道等表項的轉儲檔案。檔案集合隨 `romeDriver` 版本變化，且部分檔案是"寫命令、讀結果"的互動式節點——先 `cat` 一個檔案看它的 usage 回顯，再決定寫什麼。

## 6. `/proc/phy_recovery`

```sh
cat /proc/phy_recovery/stop_recovery
echo 1 > /proc/phy_recovery/stop_recovery
```

寫 1 停止 PHY 自動恢復流程。用途：鏈路反覆抖動、PHY 被自動復位導致你抓不到現場時，先停掉恢復，再讀 `port_status` 和 `hw_reg` 看真實暫存器；排完寫回 0（或重啟恢復）。

這個節點由 `dal/rtl9607c/dal_rtl9607c_switch.c` 建立，只在 9607C 平臺存在。

## 7. 配置檔案層

| 路徑 | 作用 | 覆蓋規則 |
|---|---|---|
| `/etc/scfg.txt` | 出廠/預設交換機配置文字 | 啟動時由 `create_scfg_txt.sh` 拷到 `/var/config/` |
| `/var/config/scfg.txt` | 執行態配置 | 存在 `/var/config/scfg.lock` 時**不覆蓋** |
| `/etc/default_scfg.txt`、`/etc/default_scfg.bak` | 預設與備份 | 同上，跟隨 scfg 複製 |
| `/var/config/serdes/` | SerDes 引數文字 | 存在 `serdes.lock` 時不覆蓋 |

改配置的正路是改 `scfg.txt` 再重啟（或讓上層指令碼重放），不是敲一堆 diagshell 命令就以為儲存了。看到 `scfg.lock` 時要知道：**它在保護現場配置不被啟動指令碼沖掉**，刪除它等於讓下次啟動回到預設。

## 8. 排障套路

1. `cat` 沒輸出，先看 `dmesg`。`hw_reg`、`port_status`、`asic_counter` 都是 printk 型節點，`cat` 只負責觸發。
2. 埠號對不上，看 `dev_port_mapping` 和 `ls -l /proc/eth_nic*`。
3. 收包數對不上，看 `sw_cnt` 的 `rx_hw_num` / `rx_sw_num`。
4. 鏈路抖動，先停 `phy_recovery`，再 dump `hw_reg`。
5. 組播異常，看 `/proc/igmp/dump/*` 與 `ctrl/*`，不要只信 diagshell 的 `igmp` 配置回顯。
6. 配置重啟丟失，查 `scfg.txt` 與 `scfg.lock`。
