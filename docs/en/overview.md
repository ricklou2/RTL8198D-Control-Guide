# RTL8198D Control Plane Overview (BPI-RT2 BSP)

## 1. What the switch is

RTL8198D is a PON/router SoC; switching lives in the RTL9607C core: an 11-port switch core (ports 0–4 internal 1G PHY, 5–7 HSGMII, 8 reserved, 9/10 CPU ports to GMAC0/1) plus L2 tables, ACL, classifier, QoS/meter, flow control, mirroring, STP and trunking.

The BSP abstracts it as a platform device:

```
switch@0 {
    compatible = "rtk,switch";
};
```

No `reg` is given because register access is computed by the SDK DAL layer for the chip model, not mapped through device tree resources. This is the root difference from the upstream DSA version, which maps the whole 16 MiB block as `syscon`.

## 2. Three control paths

| Path | Used by | Notes |
|---|---|---|
| `diagshell` commands | humans, factory scripts | 38 modules, 2890 commands, widest coverage |
| `/dev/rtcore` ioctl | `librtk.so`, custom tools | major 200, final landing point |
| `/proc` nodes | monitoring scripts | `eth_nic*`, `igmp`, `rg`, `phy_recovery`, mostly read-only |

They are not parallel: every diagshell command goes through `librtk.so` and `/dev/rtcore`; proc is a separate observation surface.

## 3. Why there is no debugfs

The upstream `rtl960x` DSA driver contains no `debugfs_create`/`proc_create` (zero hits). DSA expects capabilities through standard interfaces: `ethtool` for ports, `bridge` for VLAN/FDB, `tc` for mirroring.

The BSP does the opposite: no standard abstraction, one private shell. Wide capability (ACL tables, classifier, RG engine) but no script-friendly stable interface, and syntax drifts with SDK versions.

## 4. Capability comparison

| Capability | BSP (diagshell) | OpenWrt DSA |
|---|---|---|
| speed/duplex | `port set mac-force` / `phy-force` | `ethtool -s` |
| VLAN | `vlan` / `svlan` | `bridge vlan` |
| FDB | `l2-table add mac-ucast` | `bridge fdb` |
| ACL | `acl` (151 commands) | not supported |
| classifier | `classf` (108 commands) | not supported |
| QoS/meter | `qos`/`meter`/`bandwidth` | `tc` (partial) |
| mirroring | `mirror` | `tc mirred` (no-op if unimplemented) |
| register access | `register`/`debug` | none |
| PON | `epon`/`gpon`/`ponmac`/`pbo` | separate PON driver |

The BSP is a superset in capability, but open to humans only.

## 5. Limits

- Semantics from static analysis of `.cli` and `dal_rtl9607c_*`, not hardware regression.
- Limits (VID 4095, queue count, table depth) vary by chip and firmware.
- PON domain listed as commands only.
- Persistence depends on `scfg`; diagshell changes are runtime by default.
