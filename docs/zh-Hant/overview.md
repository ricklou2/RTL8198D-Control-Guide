# RTL8198D 控制面總覽（BPI-RT2 BSP）

## 1. 這顆晶片上的"交換機"是什麼

RTL8198D 是光貓/路由 SoC，交換功能在 RTL9607C 核裡：一個 11 埠的交換核心（埠 0–4 掛內建 1G PHY，5–7 掛 HSGMII，8 保留，9/10 是 CPU 埠接 GMAC0/1），加上 L2 表、ACL、分類器、QoS/計量、流控、映象、STP、聚合等模組。

在 BSP 裡，它被抽象成一個 platform 裝置：

```
switch@0 {
    compatible = "rtk,switch";
};
```

節點本身沒有 `reg`，因為暫存器訪問不經過 device tree 的資源對映，而是由 SDK 的 DAL 層按晶片型號直接算地址。這也是它和 OpenWrt 上游 DSA 版最根本的差別——後者把整個 16 MiB 暫存器塊對映成 `syscon`，再由 DSA 驅動按埠操作。

## 2. 三條控制通路

| 通路 | 使用者 | 特點 |
|---|---|---|
| `diagshell` 互動命令 | 人、產測指令碼 | 38 個模組、2890 條命令，覆蓋最全 |
| `/dev/rtcore` ioctl | `librtk.so`、二次開發 | 主裝置號 200，命令的最終落點 |
| `/proc` 節點 | 監控指令碼 | `eth_nic*`、`igmp`、`rg`、`phy_recovery`，只讀居多 |

三者不是並列關係：`diagshell` 的每條命令都經 `librtk.so` 走 `/dev/rtcore`，`proc` 是驅動另外掛出來的觀測面。

## 3. 為什麼 BSP 沒有 debugfs

OpenWrt 上游的 `rtl960x` DSA 驅動裡沒有任何 `debugfs_create`/`proc_create`（全樹 grep 命中 0），因為 DSA 模型要求能力透過標準介面暴露：埠狀態走 `ethtool`，VLAN/FDB 走 `bridge`，映象走 `tc`。

BSP 走的是相反路線：不做標準抽象，直接給一個私有 shell。好處是能力全（ACL 四表、分類器、RG 引擎都能碰），壞處是**沒有任何指令碼友好的穩定介面**，且命令語法隨 SDK 版本漂移。

## 4. 能力對照

| 能力 | BSP（diagshell） | OpenWrt DSA |
|---|---|---|
| 埠速率/雙工 | `port set mac-force` / `phy-force` | `ethtool -s` |
| VLAN | `vlan` / `svlan`（81 + 94 條） | `bridge vlan` |
| FDB | `l2-table add mac-ucast` | `bridge fdb` |
| ACL | `acl`（151 條，四表 + 動作） | 不支援 |
| 分類器 | `classf`（108 條） | 不支援 |
| QoS/計量 | `qos`/`meter`/`bandwidth` | `tc`（部分） |
| 映象 | `mirror` | `tc mirred`（驅動未實現則無效） |
| 暫存器直讀 | `register`/`debug` | 無 |
| PON | `epon`/`gpon`/`ponmac`/`pbo` | 由 `realtek` PON 驅動另管 |

結論：**BSP 的能力是 DSA 版的超集，但只對人開放，不對標準工具開放。**

## 5. 邊界

- 命令語義來自 `.cli` 與 `dal_rtl9607c_*` 的靜態分析，未在 BPI-RT2 實機逐條迴歸。
- 引數上限（VID 4095、佇列數、表項深度）隨晶片與韌體配置變化。
- PON 域只列命令，不展開時序與 OMCI。
- 持久化依賴 `scfg`，`diagshell` 改動預設是執行態的。
