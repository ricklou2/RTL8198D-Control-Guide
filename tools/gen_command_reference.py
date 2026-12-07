#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 BPI-RT2 BSP 的 diag_rtk CLI 定义生成三语命令参考。
源: rtk_openwrt/target/linux/realtek_bb/files-5.10/drivers/net/ethernet/realtek/
    rtl86900/sdk/src/app/diag_rtk/config/*.cli
"""
import re, os, json

SRC = "/home/user/.doubao/agent_mode/workspace/.work/cli_dump.md"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")

# ---------- 解析 ----------
mods = []   # [(name, [cmd,...])]
cur = None
for line in open(SRC, encoding="utf-8"):
    line = line.rstrip("\n")
    m = re.match(r"^## (\w+) \((\d+)\)$", line)
    if m:
        cur = (m.group(1), [])
        mods.append(cur)
        continue
    if cur and line.strip():
        cur[1].append(line.strip())

ORDER = ["port","switch","vlan","svlan","l2","acl","classf","qos","meter","bandwidth","flowctrl",
         "storm_control","mirror","stp","trunk","igmp","dot1x","sec","rldp","auto_fallback","counter",
         "cpu","trap","led","intr","i2c","time","debug","reg","rg","rg_acl","l34","l34lite","oam",
         "rma","iol","ppstod","sdk","diag_shell","epon","gpon","ponmac","pbo"]
mods.sort(key=lambda m: ORDER.index(m[0]) if m[0] in ORDER else 99)

# ---------- 说明生成 ----------
VERB = {"get": "查询", "set": "设置", "add": "添加", "del": "删除", "show": "显示",
        "dump": "导出", "init": "初始化", "reset": "重置", "clear": "清空",
        "batch": "批量", "test": "自测", "check": "检查", "flush": "刷新",
        "list": "列出", "execute": "执行"}
VERB_EN = {"get": "query", "set": "set", "add": "add", "del": "delete", "show": "show",
           "dump": "dump", "init": "init", "reset": "reset", "clear": "clear",
           "batch": "batch", "test": "test", "check": "check", "flush": "flush",
           "list": "list", "execute": "execute"}
OBJ = [
    ("mac-ucast", "单播 MAC 表项", "unicast MAC entry"), ("mac-mcast", "组播 MAC 表项", "multicast MAC entry"),
    ("ip-mcast", "IP 组播表项", "IP multicast entry"), ("ipv6-mcast", "IPv6 组播表项", "IPv6 multicast entry"),
    ("range-l4port", "L4 端口范围", "L4 port range"), ("range-l4lport", "L4 端口范围", "L4 port range"),
    ("range-vid", "VID 范围", "VID range"), ("range-ip", "IP 范围", "IP range"),
    ("range-length", "帧长范围", "frame length range"),
    ("lookup-miss", "查表未命中", "lookup miss"), ("lookup-hit", "查表命中", "lookup hit"),
    ("limit-learning", "学习上限", "learning limit"), ("aging-time", "老化时间", "aging time"),
    ("aging-out", "老化", "aging"), ("priority-selector", "优先级选择器", "priority selector"),
    ("priority-to-queue", "优先级到队列映射", "priority-to-queue map"),
    ("scheduling", "调度", "scheduling"), ("queue-weight", "队列权重", "queue weight"),
    ("remarking", "重标记", "remarking"), ("remapping", "重映射", "remapping"),
    ("flow-control", "流控", "flow control"), ("flowctrl", "流控", "flow control"),
    ("storm-control", "风暴抑制", "storm control"), ("storm", "风暴抑制", "storm"),
    ("auto-nego", "自协商", "auto negotiation"), ("mac-force", "MAC 强制模式", "MAC force mode"),
    ("phy-force", "PHY 强制模式", "PHY force mode"), ("phy-testmode", "PHY 测试模式", "PHY test mode"),
    ("phy-reg", "PHY 寄存器", "PHY register"), ("phy-force-power-down", "PHY 强制下电", "PHY power down"),
    ("master-slave", "主从模式", "master/slave"), ("special-congest", "特殊拥塞", "special congestion"),
    ("giga-lite", "Giga-Lite", "Giga-Lite"), ("mac-loopback", "MAC 回环", "MAC loopback"),
    ("enhanced-fid", "增强 FID", "enhanced FID"), ("force-dmp", "强制 DMP", "force DMP"),
    ("isolation", "端口隔离", "port isolation"), ("leaky", "隔离泄漏", "isolation leaky"),
    ("mac-address", "MAC 地址", "MAC address"), ("max-pkt-len", "最大帧长", "max packet length"),
    ("ipg-compensation", "IPG 补偿", "IPG compensation"), ("small-ipg-tag", "小 IPG 标签", "small IPG tag"),
    ("small-pkt", "小包", "small packet"), ("back-pressure", "背压", "back pressure"),
    ("output-drop", "出方向丢包", "output drop"), ("change-duplex", "双工切换", "duplex change"),
    ("48-pass-1", "48 端口透传", "48-pass-1"), ("bypass-tx-crc", "TX CRC 旁路", "bypass TX CRC"),
    ("tx-crc", "TX CRC", "TX CRC"), ("rx-check-crc", "RX CRC 校验", "RX CRC check"),
    ("system-init", "系统初始化", "system init"), ("thermal", "温度", "thermal"),
    ("ip-mcast-mode", "IP 组播查表模式", "IP multicast lookup mode"),
    ("ip-mcast-vlan-mode", "IP 组播 VLAN 模式", "IP multicast VLAN mode"),
    ("svl-untag-vid-learn", "SVL 无标签 VID 学习", "SVL untag VID learning"),
    ("vid-unmatch", "VID 不匹配", "VID unmatch"), ("unknown-sa", "未知源 MAC", "unknown SA"),
    ("port-move", "端口迁移", "port move"), ("src-port-egress-filter", "源端口出过滤", "source port egress filter"),
    ("nolearn-aging", "不学习老化", "no-learn aging"), ("link-down-flush", "链路 Down 刷新", "link-down flush"),
    ("arp-usage", "ARP 用途", "ARP usage"), ("ctag-if", "C-Tag 接口", "C-Tag interface"),
    ("wan-port", "WAN 端口", "WAN port"), ("wan-ports", "WAN 端口", "WAN ports"),
    ("ext-mbr-cfg", "扩展成员配置", "extension member config"),
    ("ext-port-idx", "扩展端口索引", "extension port index"),
    ("auto-fallback", "链路自愈", "auto fallback"), ("error-count", "错误计数", "error count"),
    ("monitor-count", "监控计数", "monitor count"), ("reduce-power-level", "降功率", "reduce power level"),
    ("error-counter", "错误计数器", "error counter"), ("monitor-counter", "监控计数器", "monitor counter"),
    ("current-power-level", "当前功率档位", "current power level"), ("valid-flow", "有效流", "valid flow"),
    ("template", "模板", "template"), ("field-selector", "字段选择器", "field selector"),
    ("action", "动作", "action"), ("rule", "规则", "rule"), ("entry", "表项", "entry"),
    ("template-pattern0", "模板模式 0", "template pattern 0"), ("num-pattern1", "模式 1 数量", "pattern 1 count"),
    ("default-wan-if", "默认 WAN 接口", "default WAN interface"), ("trap-pri", "上送优先级", "trap priority"),
    ("permit-sel-range", "许可选择范围", "permit select range"),
    ("us-1p-remark-prior", "上行 1p 重标记优先级", "US 1p remark priority"),
    ("cf-sel-port", "分类器选择端口", "classifier select port"),
    ("unmatch-act", "未匹配动作", "unmatch action"),
    ("ingress", "入方向", "ingress"), ("egress", "出方向", "egress"),
    ("bypass-packet", "旁路报文", "bypass packet"), ("ifg", "帧间隙", "IFG"),
    ("queue-id", "队列", "queue"), ("share-bandwidth", "共享带宽", "shared bandwidth"),
    ("apr-index", "APR 索引", "APR index"), ("meter-index", "计量器索引", "meter index"),
    ("host entry", "主机表项", "host entry"), ("bandwidth-metering", "带宽计量", "bandwidth metering"),
    ("statistic", "统计", "statistic"), ("count-mode", "计数模式", "count mode"),
    ("ctag-length", "C-Tag 长度", "C-Tag length"), ("reset-value", "复位值", "reset value"),
    ("sync-mode", "同步模式", "sync mode"), ("packet-debug-reason", "报文调试原因", "packet debug reason"),
    ("aware-port", "感知端口", "aware port"), ("tag-format", "标签格式", "tag format"),
    ("tag-aware", "标签感知", "tag aware"), ("trap-insert-tag", "上送插标签", "trap insert tag"),
    ("log", "日志", "log"), ("level-mask", "级别掩码", "level mask"), ("level-type", "级别类型", "level type"),
    ("format", "格式", "format"), ("memory", "内存", "memory"), ("soc-memory", "SoC 内存", "SoC memory"),
    ("pon-nic", "PON NIC", "PON NIC"), ("smart-card", "智能卡", "smart card"),
    ("register-rw-test", "寄存器读写测试", "register RW test"), ("version", "版本", "version"),
    ("table", "表", "table"), ("dbgo", "调试输出", "debug output"), ("batch", "批量操作", "batch"),
    ("hsb", "HSB 头", "HSB header"), ("hsd", "HSD 头", "HSD header"), ("fb", "FB 头", "FB header"),
    ("user-data", "用户数据", "user data"), ("cpu-tag", "CPU 标签", "CPU tag"),
    ("invalid-ip-type", "非法 IP 类型", "invalid IP type"), ("l2tp-udp-sport", "L2TP UDP 源端口", "L2TP UDP source port"),
    ("packet rx", "收包", "packet RX"), ("packet tx", "发包", "packet TX"),
    ("lso-param", "LSO 参数", "LSO parameter"), ("header-a", "Header-A", "Header-A"),
    ("tx-cmd", "发送命令", "TX command"), ("gpio", "GPIO", "GPIO"),
    ("ind-phy", "间接 PHY", "indirect PHY"), ("ind-serdes", "间接 SerDes", "indirect SerDes"),
    ("pkt-parser-dump", "解析器转储", "parser dump"), ("reset-wsds", "复位 WSDS", "reset WSDS"),
    ("europa", "Europa 光模块", "Europa"), ("mode", "模式", "mode"),
    ("dot1x", "802.1X", "802.1X"), ("auth", "认证", "authentication"),
    ("igmp", "IGMP", "IGMP"), ("mld", "MLD", "MLD"), ("intr", "中断", "interrupt"),
    ("iol", "IOL", "IOL"), ("led", "LED", "LED"), ("meter", "计量器", "meter"),
    ("mirror", "镜像", "mirror"), ("oam", "OAM", "OAM"), ("port", "端口", "port"),
    ("qos", "QoS", "QoS"), ("register", "寄存器", "register"), ("rg", "RG 引擎", "RG engine"),
    ("rldp", "RLDP", "RLDP"), ("rma", "RMA", "RMA"), ("sdk", "SDK", "SDK"),
    ("sec", "安全", "security"), ("stp", "生成树", "spanning tree"), ("svlan", "SVLAN", "SVLAN"),
    ("switch", "交换机全局", "switch global"), ("time", "时间", "time"), ("trap", "上送", "trap"),
    ("trunk", "链路聚合", "trunk"), ("vlan", "VLAN", "VLAN"), ("l34", "L3/L4", "L3/L4"),
    ("l34lite", "L3/L4 Lite", "L3/L4 Lite"), ("l2-table", "L2 表", "L2 table"),
    ("ppstod", "PPS-ToD", "PPS-ToD"), ("i2c", "I2C", "I2C"), ("pon", "PON", "PON"),
    ("epon", "EPON", "EPON"), ("gpon", "GPON", "GPON"), ("ponmac", "PON MAC", "PON MAC"),
    ("pbo", "PBO", "PBO"),
]

def key_of(cmd):
    toks = cmd.split()
    verb = toks[0]
    if verb in ("l2-table", "switch", "port", "acl", "classf", "qos", "mib", "bandwidth",
                "auto-fallback", "field-selector", "debug", "register", "sdk", "time", "rg",
                "rg_acl", "l34", "l34lite", "vlan", "svlan", "trunk", "stp", "mirror", "meter",
                "counter", "cpu", "trap", "led", "intr", "i2c", "rldp", "rma", "oam", "sec",
                "dot1x", "igmp", "iol", "flowctrl", "storm_control", "ppstod", "pbo", "ponmac",
                "epon", "gpon", "diag_shell", "port"):
        verb = toks[1] if len(toks) > 1 else toks[0]
        obj_tokens = toks[2:]
    else:
        obj_tokens = toks[1:]
    return verb, obj_tokens

def describe(cmd, lang="zh"):
    verb, obj_tokens = key_of(cmd)
    if verb not in VERB:
        # 单行动词，如 exit / acl show
        return ("执行 " + cmd, "run " + cmd) if lang != "zh" else ("执行 " + cmd, "run " + cmd)
    text = " ".join(obj_tokens)
    found = None
    for k, zh, en in OBJ:
        if k in text:
            found = (zh, en)
            break
    v = VERB[verb] if lang == "zh" else VERB_EN[verb]
    o = found[0] if found else "配置"
    oe = found[1] if found else "configuration"
    params = re.findall(r"<([A-Z0-9_]+):([a-z0-9_]+)>", cmd)
    names = [p[1] for p in params][:3]
    tail = "（" + "、".join(names) + "）" if names else ""
    if lang == "zh":
        prefix = "查询" if verb == "get" else v
        # 中文动词与对象组合
        if verb == "get":
            s = "查询" + o
        elif verb == "set":
            s = "设置" + o
        elif verb == "add":
            s = "添加" + o
        elif verb == "del":
            s = "删除" + o
        elif verb == "show":
            s = "显示" + o
        elif verb == "dump":
            s = "导出" + o
        elif verb == "init":
            s = "初始化" + o
        elif verb == "reset":
            s = "重置" + o
        elif verb == "clear":
            s = "清空" + o
        else:
            s = v + o
        if "( disable | enable )" in cmd or "( enable | disable )" in cmd:
            s += "（开关）"
        return s + tail, ""
    s = f"{v} {oe}"
    if " enable | disable " in " " + cmd + " ":
        s += " (on/off)"
    return s + (" (" + ", ".join(names) + ")" if names else ""), ""

# ---------- 模块导语 / 示例 ----------
INTRO = {
 "port": ("物理端口层：MAC/PHY 能力、自协商、强制速率、SerDes、EEE、隔离与环回。改速率优先用 auto-nego/mac-force，改 PHY 寄存器用 phy-reg。",
          "Physical port layer: MAC/PHY abilities, autoneg, forced speed, SerDes, EEE, isolation and loopback."),
 "switch": ("交换机全局：MAC 地址、最大帧长、IPG 补偿、背压、全局复位、系统初始化（scfg 生效入口）。",
            "Switch-global knobs: MAC address, max frame length, IPG compensation, backpressure, global reset, system init."),
 "vlan": ("VLAN 表：添加/删除 VLAN、成员端口、 tagging 模式、VID 转换。", "VLAN table: create/delete VLANs, member ports, tagging mode."),
 "svlan": ("SVLAN（外层 VLAN）表与 VLAN 转换规则，用于 PON/OLT 场景的 QinQ。", "SVLAN (outer VLAN) table and VLAN conversion rules for QinQ."),
 "l2": ("L2 转发表：单播/组播/IP 组播表项、学习与老化、洪泛与未命中动作、hash 调试。这是交换机数据面的核心。",
        "L2 forwarding tables: unicast/multicast/IP-multicast entries, learning/aging, flooding and miss actions, hash debug."),
 "acl": ("ACL：规则字段、动作（放行/丢弃/上送/镜像/重定向/计量）、模板与范围表。规则号与动作分离设置。",
        "ACL: rule fields, actions (permit/drop/trap/mirror/redirect/meter), templates and range tables."),
 "rg_acl": ("RG（路由引擎）侧 ACL，用于 L3 报文的过滤与策略，字段与动作比 L2 ACL 更贴近五元组。",
           "Router-engine ACL for L3 traffic filtering and policy."),
 "classf": ("分类器：按 VLAN/优先级/以太类型/协议位做流分类，并给出上行/下行动作（改 VID、改优先级、丢弃、上送）。",
            "Classifier: match VLAN/priority/ethertype/protocol bits and apply upstream/downstream actions."),
 "qos": ("QoS：优先级选择器、优先级到队列映射、调度算法（strict/wfq/wrr）、权重、DSCP/802.1p 重标记。",
         "QoS: priority selectors, priority-to-queue mapping, scheduling (strict/wfq/wrr), weights, DSCP/802.1p remarking."),
 "meter": ("计量器：令牌桶参数（CIR/CBS/EBS）与着色动作，供 ACL/QoS 引用。", "Meters: token-bucket parameters (CIR/CBS/EBS) referenced by ACL/QoS."),
 "bandwidth": ("带宽：端口/队列级限速、入向流控、IFG 计入方式、主机级带宽表。", "Bandwidth: port/queue rate limiting, ingress flow control, IFG accounting, host bandwidth table."),
 "flowctrl": ("流控：端口 pause 帧、水线、丢包策略与拥塞管理。", "Flow control: pause frames, watermarks, drop policy, congestion management."),
 "storm_control": ("风暴抑制：广播/组播/未知单播的速率上限与动作。", "Storm control: rate limits and actions for broadcast/multicast/unknown unicast."),
 "mirror": ("端口镜像：把指定端口的进出流量复制到监控口。", "Port mirroring: copy ingress/egress traffic of ports to a monitor port."),
 "stp": ("生成树：端口 STP 状态设置（转发/阻塞）。", "Spanning tree: per-port STP state (forwarding/blocking)."),
 "trunk": ("链路聚合：成员端口与负载均衡方式。", "Trunking: member ports and load-balancing mode."),
 "igmp": ("IGMP/MLD 侦听：组播组成员、快速离开、查询参数。", "IGMP/MLD snooping: membership, fast leave, query parameters."),
 "dot1x": ("802.1X：端口认证状态与 Guest VLAN。", "802.1X: port authentication state and guest VLAN."),
 "sec": ("安全：MAC 限制、端口安全、非法帧处理。", "Security: MAC limits, port security, illegal frame handling."),
 "rldp": ("RLDP：环路检测协议，检测端口侧自环并处置。", "RLDP: loop detection and per-port action."),
 "auto_fallback": ("链路自愈：误码/丢包超阈值时降速或复位端口。", "Auto fallback: downshift or reset a port when error counters exceed thresholds."),
 "counter": ("MIB 计数器：按端口读取 RMON/IF-MIB 计数，支持清零与计数模式。", "MIB counters: per-port RMON/IF-MIB counters, reset and count mode."),
 "cpu": ("CPU 端口：哪些端口被视为 CPU aware、CPU tag 格式、上送是否插标签。", "CPU port: aware ports, CPU tag format, trap tagging."),
 "trap": ("上送 CPU：各类协议报文的上送开关与优先级。", "Traps to CPU: per-protocol trap enable and priority."),
 "led": ("LED：端口灯的定义与闪烁模式。", "LED: per-port LED definition and blink mode."),
 "intr": ("中断：查看/使能交换机中断源。", "Interrupts: inspect and enable switch interrupt sources."),
 "i2c": ("I2C：读写外部器件（EEPROM、光模块）。", "I2C: access external devices (EEPROM, optical module)."),
 "time": ("时间：芯片时钟/时戳相关读写。", "Time: chip clock and timestamp access."),
 "debug": ("调试面：日志、寄存器/内存/PHY 直接读写、HSB/HSD/FB 头、收发包、GPIO、Europa 光模块。这是 diagshell 里最危险也最有用的部分。",
           "Debug plane: logs, direct register/memory/PHY access, HSB/HSD/FB headers, packet RX/TX, GPIO, Europa."),
 "reg": ("寄存器读写：按地址直接读写交换核心寄存器（32 位字）。", "Register access: read/write switch-core registers by address."),
 "rg": ("RG 转发引擎：L3 路由表、NAT、PPPoE、隧道等内核侧表项的查询与配置。", "RG engine: L3 routing, NAT, PPPoE and tunnel tables."),
 "l34": ("L3/L4 转发：五元组流表、路由动作、TTL/校验和处理。", "L3/L4 forwarding: 5-tuple flow table, routing actions, TTL/checksum."),
 "l34lite": ("L3/L4 Lite：精简流表模式，适合低表项需求。", "L3/L4 Lite: reduced flow-table mode."),
 "oam": ("OAM：以太网 OAM 链路检测与环回。", "OAM: Ethernet OAM link monitoring and loopback."),
 "rma": ("RMA：保留 MAC 地址表（免于老化/学习）。", "RMA: reserved MAC addresses exempt from aging/learning."),
 "iol": ("IOL：内部环回测试。", "IOL: internal loopback test."),
 "sdk": ("SDK 自测：按测试组/用例号跑内置用例。", "SDK self-test: run built-in test groups/cases."),
 "ppstod": ("PPS-ToD：秒脉冲与时间同步帧。", "PPS-ToD: pulse-per-second and time-of-day frames."),
 "epon": ("EPON MAC：注册、测距、DBA、告警。属于 PON 域，不在本指南的交换机范围。", "EPON MAC: registration, ranging, DBA, alarms (PON domain)."),
 "gpon": ("GPON MAC：ONU 激活、PLOAM、告警。属于 PON 域。", "GPON MAC: ONU activation, PLOAM, alarms (PON domain)."),
 "ponmac": ("PON MAC 公共层：模式、复位、计数。属于 PON 域。", "PON MAC common layer (PON domain)."),
 "pbo": ("PBO：PON 突发输出/光功率参数。属于 PON 域。", "PBO: burst output / optical power parameters (PON domain)."),
 "diag_shell": ("diagshell 自身：exit 退出。", "diagshell itself: exit."),
}
EXAMPLES = {
 "port": ["port get status port all                 # 看所有端口链路/速率/双工",
          "port set mac-force port 1 ability 1000f flow-control enable   # 强制千兆全双工+流控",
          "port get phy-reg port 1 page 0 register 0  # 读 PHY 寄存器 0"],
 "switch": ["switch get mac-address                    # 读交换机 MAC",
            "switch set max-pkt-len port all length 1536  # 全局最大帧长",
            "switch reset switch-core                 # 复位交换核心（会断网）"],
 "vlan": ["vlan set vid 100 state enable             # 建 VLAN 100",
          "vlan set member port 2 vid 100 state enable  # 端口 2 加入"],
 "svlan": ["svlan set vid 200 state enable", "svlan get vid 200"],
 "l2": ["l2-table get mac-ucast vid 100 mac-address 00:11:22:33:44:55  # 查表项",
        "l2-table set flush mac-ucast             # 清空动态表",
        "l2-table set aging-time 300              # 老化 300 秒",
        "l2-table get lookup-miss port 1 unicast action  # 未命中单播动作"],
 "acl": ["acl init", "acl set rule dmac data 00:11:22:33:44:55 mask ff:ff:ff:ff:ff:00",
         "acl set action drop", "acl set port 1 state enable"],
 "classf": ["classf init", "classf set rule tag-vid data 100 mask fff",
            "classf set upstream-action drop enable"],
 "qos": ["qos init", "qos get priority-to-queue port 1",
         "qos set scheduling algorithm port 1 queue-id 0 strict"],
 "meter": ["meter init", "meter get entry 0"],
 "bandwidth": ["bandwidth set ingress port 1 rate 100000   # 入向 100Mbps（单位见正文）",
               "bandwidth get egress port all"],
 "mirror": ["mirror set state enable", "mirror set source port 1 direction ingress"],
 "stp": ["stp set port 1 state forwarding"],
 "trunk": ["trunk set port 2,3,4 state enable"],
 "counter": ["mib dump counter port 1", "mib reset counter port 1"],
 "cpu": ["cpu get aware-port", "cpu set tag-format apollo"],
 "debug": ["debug get version", "debug get phy 1 0        # 读 PHY1 寄存器 0",
           "register get 0x1000     # 读交换核心寄存器"],
 "reg": ["register get 0x1000", "register set 0x1000 0x00000001"],
}
FILES = {
 "port": "dal_rtl9607c_switch.c", "switch": "dal_rtl9607c_switch.c", "l2": "dal_rtl9607c_l2.c",
 "acl": "dal_rtl9607c_acl.c", "classf": "dal_rtl9607c_classify.c", "vlan": "dal_rtl9607c_l2.c",
 "svlan": "dal_rtl9607c_l2.c", "qos": "dal_rtl9607c_qos.c", "meter": "dal_rtl9607c_qos.c",
 "flowctrl": "dal_rtl9607c_flowctrl.c", "epon": "dal_rtl9607c_epon.c", "gpon": "dal_rtl9607c_gpon.c",
 "led": "dal_rtl9607c_led.c", "intr": "dal_rtl9607c_intr.c", "i2c": "dal_rtl9607c_i2c.c",
 "gpio": "dal_rtl9607c_gpio.c", "switch": "dal_rtl9607c_switch.c",
}

def table(cmds, lang):
    rows = ["| # | 命令 | 说明 |", "|---|---|---|"]
    for i, c in enumerate(cmds, 1):
        d, _ = describe(c, lang)
        esc = c.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("|", "&#124;")
        rows.append(f"| {i} | <code>{esc}</code> | {d} |")
    return "\n".join(rows)

def build(lang):
    if lang == "zh-Hans":
        title = "# RTL8198D 命令参考（BPI-RT2 BSP / diagshell）"
        lead = ("这一版按 **BPI-RT2 的 Realtek BSP** 写，不是 OpenWrt 上游的 DSA 版。\n"
                "命令来自 `rtl86900/sdk/src/app/diag_rtk/config/*.cli` 的原始定义，共 38 个模块、2890 条。\n"
                "`{ }` 表示可选，`( a | b )` 表示必选其一，`<TYPE:name>` 是占位符。")
    elif lang == "en":
        title = "# RTL8198D Command Reference (BPI-RT2 BSP / diagshell)"
        lead = ("This reference follows the **Realtek BSP shipped in BPI-RT2**, not the upstream DSA driver.\n"
                "Commands are taken verbatim from `rtl86900/sdk/src/app/diag_rtk/config/*.cli`: 38 modules, 2890 lines.\n"
                "`{ }` = optional, `( a | b )` = one of, `<TYPE:name>` = placeholder.")
    else:
        title = "# RTL8198D 命令參考（BPI-RT2 BSP / diagshell）"
        lead = ("這一版依 **BPI-RT2 的 Realtek BSP** 撰寫，不是 OpenWrt 上游的 DSA 版。\n"
                "命令取自 `rtl86900/sdk/src/app/diag_rtk/config/*.cli` 原始定義，共 38 個模組、2890 條。\n"
                "`{ }` 表示可選，`( a | b )` 表示必選其一，`<TYPE:name>` 是佔位符。")
    parts = [title, "", lead, "", "## 模块索引", "", "| 模块 | 命令数 | 用途 |", "|---|---|---|"]
    for name, cmds in mods:
        intro = INTRO.get(name, ("", ""))[0 if lang != "en" else 1]
        parts.append(f"| `{name}` | {len(cmds)} | {intro.split('。')[0]} |")
    parts.append("")
    for name, cmds in mods:
        intro = INTRO.get(name, ("", ""))[0 if lang != "en" else 1]
        parts.append(f"## {name}（{len(cmds)} 条）")
        parts.append("")
        parts.append(intro)
        parts.append("")
        parts.append(table(cmds, "zh" if lang != "en" else "en"))
        parts.append("")
        if name in EXAMPLES:
            ex = EXAMPLES[name]
            parts.append("示例：")
            parts.append("")
            parts.append("```")
            parts.extend(ex)
            parts.append("```")
            parts.append("")
    return "\n".join(parts) + "\n"

def index_table(lang):
    rows = ["| 模块 | 命令数 | 用途 |", "|---|---|---|"]
    for name, cmds in mods:
        intro = INTRO.get(name, ("", ""))[0 if lang != "en" else 1]
        rows.append(f"| `{name}` | {len(cmds)} | {intro.split('。')[0]} |")
    return "\n".join(rows)

def assemble(lang):
    d = os.path.join(OUT, lang)
    front = open(os.path.join(d, "_front.md"), encoding="utf-8").read().rstrip() + "\n\n"
    back = open(os.path.join(d, "_back.md"), encoding="utf-8").read().rstrip() + "\n"
    body = [index_table(lang), ""]
    for name, cmds in mods:
        intro = INTRO.get(name, ("", ""))[0 if lang != "en" else 1]
        body.append(f"## {name}（{len(cmds)} 条）")
        body.append("")
        body.append(intro)
        body.append("")
        body.append(table(cmds, "zh" if lang != "en" else "en"))
        body.append("")
        if name in EXAMPLES:
            body.append("示例：")
            body.append("")
            body.append("```")
            body.extend(EXAMPLES[name])
            body.append("```")
            body.append("")
    return front + "\n".join(body) + "\n" + back

for lang in ("zh-Hans", "en"):
    path = os.path.join(OUT, lang, "diagshell-reference.md")
    open(path, "w", encoding="utf-8").write(assemble(lang))
    print(lang, len(open(path, encoding="utf-8").read().splitlines()))
