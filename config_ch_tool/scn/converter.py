"""규칙 기반 설정 변환 엔진.

흐름:  원본 설정 → detect() → parse_*() → IR(벤더 중립 중간 모델) → generate_*() → 대상 설정
원본의 모든 라인은 trace 에 converted / ignored / unsupported 로 분류되어 누락 없이 리포트된다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import routing as rt
from .vendors import VENDORS, refs_for

PW = "<PASSWORD_재설정>"
SNMP_MASK = "<SNMP_COMMUNITY>"

# ─────────────────────────────── IR ───────────────────────────────


@dataclass
class Iface:
    orig: str
    kind: str                      # eth | lag | svi | loop | mgmt
    num: int = 0                   # lag/svi/loop 번호
    speed: str | None = None       # 1G/10G/25G/40G/100G (eth)
    description: str | None = None
    shutdown: bool | None = None
    mode: str | None = None        # access | trunk | routed
    access_vlan: int | None = None
    trunk_all: bool = False
    trunk_vlans: list[int] = field(default_factory=list)
    native_vlan: int | None = None
    ipv4: list[tuple[str, int]] = field(default_factory=list)
    lag_id: int | None = None      # 멤버 포트인 경우 소속 LAG 번호
    lag_mode: str | None = None    # active | passive | on (lag 인터페이스)
    mtu: int | None = None
    edge: bool = False
    ospf_area: str | None = None       # 인터페이스 단위 OSPF 영역
    ospf_passive: bool | None = None   # None = 프로세스 기본값 따름
    ospf_cost: int | None = None
    ospf_p2p: bool = False
    gidx: int = 0                  # 전체 물리 포트 순번 (1부터)
    sidx: int = 0                  # 속도 그룹 내 순번 (1부터)
    target: str = ""

    @property
    def is_l3(self) -> bool:
        return self.mode == "routed" or (self.kind in ("eth", "lag") and bool(self.ipv4))


@dataclass
class IR:
    hostname: str | None = None
    domain: str | None = None
    dns: list[str] = field(default_factory=list)
    ntp: list[str] = field(default_factory=list)
    syslog: list[str] = field(default_factory=list)
    snmp: list[dict] = field(default_factory=list)
    snmp_location: str | None = None
    snmp_contact: str | None = None
    users: list[dict] = field(default_factory=list)
    ssh: bool = False
    stp: str | None = None         # rstp | mstp | pvst
    banner: str | None = None
    vlans: dict[int, str | None] = field(default_factory=dict)
    ifaces: list[Iface] = field(default_factory=list)
    routes: list[dict] = field(default_factory=list)   # {prefix, plen, nh}
    gateway: str | None = None
    ospf: object = None                # routing.Ospf
    bgp: object = None                 # routing.Bgp
    trace: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def mark(self, no: int, text: str, status: str, reason: str = "") -> None:
        self.trace.append({"no": no, "text": text, "status": status, "reason": reason})

    def iface(self, name: str) -> Iface | None:
        key = norm_key(name)
        for i in self.ifaces:
            if norm_key(i.orig) == key:
                return i
        info = classify(name)
        if not info:
            return None
        if info["kind"] in ("lag", "svi", "loop"):
            for i in self.ifaces:
                if i.kind == info["kind"] and i.num == info["num"]:
                    i.orig = name
                    return i
        i = Iface(orig=name, **info)
        self.ifaces.append(i)
        return i

    def lag(self, num: int) -> Iface:
        for i in self.ifaces:
            if i.kind == "lag" and i.num == num:
                return i
        i = Iface(orig=f"Port-channel{num}", kind="lag", num=num)
        self.ifaces.append(i)
        return i


# ─────────────────────────────── 유틸 ───────────────────────────────

IPV4 = r"\d{1,3}(?:\.\d{1,3}){3}"


def norm_key(name: str) -> str:
    return re.sub(r"\s+", "", name).lower()


def mask_to_prefix(mask: str) -> int:
    return sum(bin(int(o)).count("1") for o in mask.split("."))


def prefix_to_mask(p: int) -> str:
    n = (0xFFFFFFFF << (32 - p)) & 0xFFFFFFFF if p else 0
    return ".".join(str((n >> s) & 255) for s in (24, 16, 8, 0))


def parse_addr(rest: str) -> tuple[str, int] | None:
    """'A M' 또는 'A/P' → (A, P)"""
    m = re.match(rf"({IPV4})/(\d+)", rest)
    if m:
        return m.group(1), int(m.group(2))
    m = re.match(rf"({IPV4})\s+({IPV4})", rest)
    if m:
        return m.group(1), mask_to_prefix(m.group(2))
    return None


def expand_vlans(text: str) -> list[int]:
    text = re.sub(r"\s+to\s+", "-", text)
    text = re.sub(r"\s*-\s*", "-", text)
    out: set[int] = set()
    for tok in re.split(r"[\s,]+", text.strip()):
        m = re.fullmatch(r"(\d+)-(\d+)", tok)
        if m:
            out.update(range(int(m.group(1)), min(int(m.group(2)), 4094) + 1))
        elif tok.isdigit():
            out.add(int(tok))
    return sorted(out)


def compress_vlans(vlans: list[int], sep: str = ",", rng: str = "-") -> str:
    vs = sorted(set(vlans))
    parts, i = [], 0
    while i < len(vs):
        j = i
        while j + 1 < len(vs) and vs[j + 1] == vs[j] + 1:
            j += 1
        parts.append(str(vs[i]) if i == j else f"{vs[i]}{rng}{vs[j]}")
        i = j + 1
    return sep.join(parts)


# 인터페이스 이름 → 종류/속도
_PHY = [
    (r"(hundredgig\w*|hu|100ge)", "100G"),
    (r"(fortygig\w*|fo|40ge)", "40G"),
    (r"(twentyfivegig\w*|twe|25ge)", "25G"),
    (r"(tengig\w*|te|xgigabitethernet|xge|10ge)", "10G"),
    (r"(gigabitethernet|gi|ge)", "1G"),
    (r"(fastethernet|fa)", "1G"),
    (r"(ethernet|eth|et)", None),
]


def classify(name: str) -> dict | None:
    n = name.strip().lower()
    m = re.fullmatch(r"(?:vlan|vlanif)\s*(\d+)", n)
    if m:
        return {"kind": "svi", "num": int(m.group(1))}
    m = re.fullmatch(r"(?:port-channel|eth-trunk|bridge-aggregation|lag)\s*(\d+)", n)
    if m:
        return {"kind": "lag", "num": int(m.group(1))}
    m = re.fullmatch(r"loopback\s*(\d+)", n)
    if m:
        return {"kind": "loop", "num": int(m.group(1))}
    if re.fullmatch(r"(mgmt\d*|management\d*|meth[\d/]+)", n):
        return {"kind": "mgmt"}
    if re.fullmatch(r"\d+/\d+/\d+", n):          # Aruba CX 1/1/1
        return {"kind": "eth", "speed": None}
    for pat, speed in _PHY:
        if re.fullmatch(pat + r"\s*[\d/.:]+", n):
            return {"kind": "eth", "speed": speed}
    return None


# ─────────────────────────────── 감지 ───────────────────────────────


def detect(text: str) -> dict:
    t = text
    rules = [
        ("juniper_junos", r"^set (system|interfaces|vlans|protocols)\b", "set 형식 계층 명령"),
        ("huawei_vrp", r"^(sysname |vlan batch|\s+port link-type|return$)", "sysname / port link-type"),
        ("cisco_nxos", r"^(feature \S+|vrf context management)", "feature 명령"),
        ("aruba_cx", r"^(interface \d+/\d+/\d+|\s+no routing$|\s+vlan access )", "interface 1/1/x 형식"),
        ("arista_eos", r"^(! device: |interface Ethernet\d+$|management api |daemon TerminAttr|dns domain )", "Ethernet 단일 번호·EOS 키워드"),
        ("cisco_ios", r"^(interface (Gigabit|FastEthernet|TenGigabit)|ip domain[- ]name|line vty)", "IOS 인터페이스·line vty"),
    ]
    scores = []
    for vid, pat, why in rules:
        hits = len(re.findall(pat, t, flags=re.M))
        if hits:
            scores.append((hits, vid, why))
    if not scores:
        return {"vendor": "cisco_ios", "confidence": 0.3, "reason": "특징 키워드 없음 — 기본값(Cisco IOS)"}
    scores.sort(reverse=True)
    hits, vid, why = scores[0]
    total = sum(s[0] for s in scores)
    return {"vendor": vid, "confidence": round(min(0.99, 0.5 + 0.5 * hits / total), 2), "reason": why}


# ─────────────────────── 파서: IOS 계열 (IOS/NX-OS/EOS/AOS-CX) ───────────────────────

_IGNORE = re.compile(
    r"^(!.*|end|exit|version .*|building configuration.*|current configuration.*|boot-(start|end)-marker"
    r"|ip routing|feature .*|no ip domain[- ]lookup|service .*|switchport|no switchport trunk encapsulation"
    r"|switchport trunk encapsulation .*|no ip address|negotiation auto|state active|exit-address-family)$",
    re.I,
)


def parse_ios_like(text: str) -> IR:
    ir = IR()
    ctx: dict | None = None
    banner: dict | None = None

    for no, raw in enumerate(text.replace("\r", "").split("\n"), 1):
        line = raw.rstrip()
        t = line.strip()

        if banner is not None:                       # 배너 본문 수집
            if banner["delim"] in line:
                before = line.split(banner["delim"])[0]
                if before:
                    banner["lines"].append(before)
                ir.banner = "\n".join(banner["lines"]).strip()
                banner = None
            else:
                banner["lines"].append(line)
            ir.mark(no, line, "converted")
            continue
        if not t:
            continue
        indented = line[:1].isspace()
        if not indented:
            ctx = None
        if _IGNORE.match(t):
            ir.mark(no, line, "ignored", "주석/기본값/자동 생성")
            continue

        if indented and ctx:
            _ios_child(ir, ctx, no, line, t)
            continue
        if indented:
            ir.mark(no, line, "unsupported", "상위 블록 미지원")
            continue

        m = re.match(r"hostname\s+(\S+)", t)
        if m:
            ir.hostname = m.group(1).strip('"'); ir.mark(no, line, "converted"); continue
        m = re.match(r"(?:ip domain[- ]name|dns domain|ip dns domain-name|ip domain name)\s+(\S+)", t)
        if m:
            ir.domain = m.group(1); ir.mark(no, line, "converted"); continue
        m = re.match(r"(?:ip name-server|ip dns server-address)\s+(?:vrf \S+\s+)?(.+)", t)
        if m:
            ir.dns += re.findall(IPV4, m.group(1)); ir.mark(no, line, "converted"); continue
        m = re.match(rf"ntp server\s+(?:vrf \S+\s+)?({IPV4})", t)
        if m:
            ir.ntp.append(m.group(1)); ir.mark(no, line, "converted"); continue
        m = re.match(rf"logging\s+(?:host\s+|server\s+)?(?:\S+\s+)?({IPV4})", t)
        if m:
            ir.syslog.append(m.group(1)); ir.mark(no, line, "converted"); continue
        m = re.match(r"snmp-server community\s+(\S+)(.*)", t)
        if m:
            rw = bool(re.search(r"\b(rw|network-admin)\b", m.group(2), re.I))
            ir.snmp.append({"community": m.group(1), "rw": rw}); ir.mark(no, line, "converted"); continue
        m = re.match(r"snmp-server (location|contact)\s+(.+)", t)
        if m:
            setattr(ir, "snmp_" + m.group(1), m.group(2)); ir.mark(no, line, "converted"); continue
        m = re.match(r"(?:username|user)\s+(\S+)(.*)", t)
        if m:
            admin = bool(re.search(r"privilege 15|network-admin|administrators", m.group(2)))
            if not any(u["name"] == m.group(1) for u in ir.users):
                ir.users.append({"name": m.group(1), "admin": admin})
            ir.mark(no, line, "converted", "비밀번호 해시는 벤더 간 호환 불가 → 재설정 필요"); continue
        if re.match(r"enable (secret|password)", t):
            ir.mark(no, line, "unsupported", "enable 비밀번호는 대상 장비 정책으로 재설정"); continue
        if re.match(r"(ip ssh version 2|ssh server .*|management ssh)", t):
            ir.ssh = True; ir.mark(no, line, "converted"); continue
        m = re.match(r"spanning-tree mode\s+(\S+)", t)
        if m:
            mode = m.group(1).lower()
            ir.stp = "mstp" if mode.startswith("mst") else ("rstp" if "rapid" in mode or mode in ("rpvst", "rstp") else "pvst")
            ir.mark(no, line, "converted"); continue
        m = re.match(r"vlan\s+([\d,\- ]+)$", t)
        if m:
            ids = expand_vlans(m.group(1))
            for v in ids:
                ir.vlans.setdefault(v, None)
            ctx = {"type": "vlan", "ids": ids}; ir.mark(no, line, "converted"); continue
        m = re.match(r"interface\s+(.+)", t)
        if m:
            i = ir.iface(m.group(1))
            if i is None:
                ctx = {"type": "unsup", "reason": f"인터페이스 유형 미지원: {m.group(1)}"}
                ir.mark(no, line, "unsupported", ctx["reason"])
            else:
                ctx = {"type": "iface", "iface": i}; ir.mark(no, line, "converted")
            continue
        m = re.match(r"ip route\s+(.+)", t)
        if m:
            _ios_route(ir, no, line, m.group(1)); continue
        m = re.match(rf"ip default-gateway\s+({IPV4})", t)
        if m:
            ir.gateway = m.group(1); ir.mark(no, line, "converted"); continue
        m = re.match(r"banner\s+(motd|login|exec)\s*(.*)", t)
        if m:
            rest = m.group(2)
            if not rest:
                banner = {"delim": "EOF", "lines": []}
            else:
                delim = "^C" if rest.startswith("^C") else rest[0]
                body = rest[len(delim):]
                if delim in body:
                    ir.banner = body.split(delim)[0].strip()
                else:
                    banner = {"delim": delim, "lines": [body] if body else []}
            ir.mark(no, line, "converted"); continue
        if re.match(r"line (vty|con)", t):
            ctx = {"type": "line"}; ir.mark(no, line, "ignored", "원격접속 정책은 대상 장비 기본값 + SSH로 생성"); continue
        m = re.match(r"router ospf\s+(\d+)(\s+vrf\s+\S+)?\s*$", t)
        if m and not m.group(2) and (ir.ospf is None or ir.ospf.pid == int(m.group(1)) or not ir.ospf.networks):
            if ir.ospf is None:
                ir.ospf = rt.Ospf(int(m.group(1)))
            ir.ospf.pid = int(m.group(1))
            ctx = {"type": "ospf"}; ir.mark(no, line, "converted"); continue
        m = re.match(r"router bgp\s+(\S+)$", t)
        if m and ir.bgp is None:
            ir.bgp = rt.Bgp(m.group(1))
            ctx = {"type": "bgp"}; ir.mark(no, line, "converted"); continue
        if re.match(r"router (ospf|bgp|eigrp|rip|isis)", t):
            ctx = {"type": "unsup", "reason": "VRF·다중 프로세스·EIGRP/RIP/IS-IS 는 자동 변환 미지원 — NW Wiki 참고"}
            ir.mark(no, line, "unsupported", ctx["reason"]); continue
        ctx = {"type": "unsup", "reason": "자동 변환 규칙 없음"}
        ir.mark(no, line, "unsupported", "자동 변환 규칙 없음")
    return ir


def _ios_route(ir: IR, no: int, line: str, rest: str) -> None:
    if rest.startswith("vrf "):
        ir.mark(no, line, "unsupported", "VRF 경로는 로드맵 2단계"); return
    m = re.match(rf"({IPV4})\s+({IPV4})\s+({IPV4})", rest)
    if m:
        ir.routes.append({"prefix": m.group(1), "plen": mask_to_prefix(m.group(2)), "nh": m.group(3)})
        ir.mark(no, line, "converted"); return
    m = re.match(rf"({IPV4})/(\d+)\s+({IPV4})", rest)
    if m:
        ir.routes.append({"prefix": m.group(1), "plen": int(m.group(2)), "nh": m.group(3)})
        ir.mark(no, line, "converted"); return
    ir.mark(no, line, "unsupported", "인터페이스 next-hop/옵션 경로는 수동 확인")


def _ios_child(ir: IR, ctx: dict, no: int, line: str, t: str) -> None:
    typ = ctx["type"]
    if typ == "vlan":
        m = re.match(r"name\s+(.+)", t)
        if m and len(ctx["ids"]) == 1:
            ir.vlans[ctx["ids"][0]] = m.group(1).strip('"'); ir.mark(no, line, "converted")
        else:
            ir.mark(no, line, "unsupported", "VLAN 하위 옵션 미지원")
        return
    if typ == "line":
        if re.search(r"transport input .*ssh", t):
            ir.ssh = True; ir.mark(no, line, "converted")
        else:
            ir.mark(no, line, "ignored", "원격접속 정책은 대상 장비 기본값 사용")
        return
    if typ == "unsup":
        ir.mark(no, line, "unsupported", ctx["reason"]); return
    if typ == "ospf":
        ir.mark(no, line, *rt.ios_ospf_child(ir, t)); return
    if typ == "bgp":
        ir.mark(no, line, *rt.ios_bgp_child(ir, ctx, line, t)); return

    i: Iface = ctx["iface"]
    if rt.iface_ospf(ir, i, t):
        ir.mark(no, line, "converted"); return
    rules = [
        (r"description\s+(.+)", lambda m: setattr(i, "description", m.group(1).strip('"'))),
        (r"shutdown$", lambda m: setattr(i, "shutdown", True)),
        (r"no shutdown$", lambda m: setattr(i, "shutdown", False)),
        (r"switchport mode (access|trunk)", lambda m: setattr(i, "mode", m.group(1))),
        (r"(?:switchport access vlan|vlan access)\s+(\d+)", lambda m: (setattr(i, "access_vlan", int(m.group(1))), i.mode or setattr(i, "mode", "access"))),
        (r"(?:switchport trunk allowed vlan|vlan trunk allowed)\s+(.+)", lambda m: _trunk_allowed(i, m.group(1))),
        (r"(?:switchport trunk native vlan|vlan trunk native)\s+(\d+)", lambda m: (setattr(i, "native_vlan", int(m.group(1))), setattr(i, "mode", "trunk"))),
        (r"(?:no switchport|routing)$", lambda m: setattr(i, "mode", "routed")),
        (r"no routing$", lambda m: None),
        (r"ip address\s+(.+)", lambda m: _ip(i, m.group(1))),
        (r"ip static\s+(.+)", lambda m: _ip(i, m.group(1))),
        (r"channel-group\s+(\d+)(?:\s+mode\s+(\S+))?", lambda m: _member(ir, i, int(m.group(1)), m.group(2))),
        (r"lag\s+(\d+)$", lambda m: _member(ir, i, int(m.group(1)), None)),
        (r"lacp mode\s+(active|passive)", lambda m: setattr(i, "lag_mode", m.group(1))),
        (r"mtu\s+(\d+)", lambda m: setattr(i, "mtu", int(m.group(1)))),
        (r"spanning-tree (portfast( edge)?|port type edge|port-type admin-edge)", lambda m: setattr(i, "edge", True)),
        (r"vrf member management$", lambda m: None),
    ]
    for pat, fn in rules:
        m = re.match(pat, t)
        if m:
            if fn(m) is False:
                ir.mark(no, line, "unsupported", "형식 해석 실패")
            else:
                ir.mark(no, line, "converted")
            return
    if re.match(r"(speed|duplex)\s", t):
        ir.mark(no, line, "unsupported", "속도/듀플렉스는 대상 장비 auto 권장 — 필요 시 수동 설정"); return
    ir.mark(no, line, "unsupported", "인터페이스 하위 명령 규칙 없음")


def _trunk_allowed(i: Iface, rest: str):
    i.mode = i.mode or "trunk"
    rest = rest.strip()
    if rest in ("all",):
        i.trunk_all = True; return None
    if rest == "none":
        i.trunk_vlans = []; return None
    add = rest.startswith("add ")
    vl = expand_vlans(rest[4:] if add else rest)
    i.trunk_vlans = sorted(set(i.trunk_vlans + vl)) if add else vl
    return None


def _ip(i: Iface, rest: str):
    a = parse_addr(rest)
    if not a:
        return False
    i.ipv4.append(a)
    if i.kind in ("eth", "lag"):
        i.mode = "routed"
    return None


def _member(ir: IR, i: Iface, num: int, mode: str | None):
    i.lag_id = num
    lag = ir.lag(num)
    if mode:
        lag.lag_mode = mode.lower() if mode.lower() in ("active", "passive", "on") else "active"
    return None


# ─────────────────────────────── 파서: Huawei VRP ───────────────────────────────


def parse_huawei(text: str) -> IR:
    ir = IR()
    ctx: dict | None = None
    for no, raw in enumerate(text.replace("\r", "").split("\n"), 1):
        line = raw.rstrip(); t = line.strip()
        if not t:
            continue
        indented = line[:1].isspace()
        if not indented:
            ctx = None
        if t in ("#", "return", "quit") or t.startswith("!"):
            ir.mark(no, line, "ignored"); continue
        if indented and ctx:
            _huawei_child(ir, ctx, no, line, t); continue
        if indented:
            ir.mark(no, line, "unsupported", "상위 블록 미지원"); continue
        rules = [
            (r"sysname\s+(\S+)", lambda m: setattr(ir, "hostname", m.group(1))),
            (r"dns domain\s+(\S+)", lambda m: setattr(ir, "domain", m.group(1))),
            (rf"dns server\s+({IPV4})", lambda m: ir.dns.append(m.group(1))),
            (r"dns resolve", lambda m: None),
            (rf"ntp-service unicast-server\s+({IPV4})", lambda m: ir.ntp.append(m.group(1))),
            (rf"info-center loghost\s+({IPV4})", lambda m: ir.syslog.append(m.group(1))),
            (r"snmp-agent community (read|write)\s+(?:cipher\s+)?(\S+)", lambda m: ir.snmp.append({"community": m.group(2), "rw": m.group(1) == "write"})),
            (r"snmp-agent sys-info (location|contact)\s+(.+)", lambda m: setattr(ir, "snmp_" + m.group(1), m.group(2))),
            (r"snmp-agent", lambda m: None),
            (r"stelnet server enable", lambda m: setattr(ir, "ssh", True)),
            (r"stp mode\s+(\S+)", lambda m: setattr(ir, "stp", "mstp" if m.group(1) == "mstp" else "rstp")),
            (r"vlan batch\s+(.+)", lambda m: [ir.vlans.setdefault(v, None) for v in expand_vlans(m.group(1))]),
            (rf"ip route-static\s+({IPV4})\s+({IPV4}|\d+)\s+({IPV4})",
             lambda m: ir.routes.append({"prefix": m.group(1), "plen": int(m.group(2)) if m.group(2).isdigit() else mask_to_prefix(m.group(2)), "nh": m.group(3)})),
            (r'header (login|shell) information\s+"(.*)"', lambda m: setattr(ir, "banner", m.group(2))),
        ]
        done = False
        for pat, fn in rules:
            m = re.match(pat, t)
            if m:
                fn(m); ir.mark(no, line, "converted"); done = True; break
        if done:
            continue
        m = re.match(r"vlan\s+(\d+)$", t)
        if m:
            v = int(m.group(1)); ir.vlans.setdefault(v, None)
            ctx = {"type": "vlan", "ids": [v]}; ir.mark(no, line, "converted"); continue
        m = re.match(r"interface\s+(.+)", t)
        if m:
            i = ir.iface(m.group(1))
            if i is None:
                ctx = {"type": "unsup", "reason": f"인터페이스 유형 미지원: {m.group(1)}"}
                ir.mark(no, line, "unsupported", ctx["reason"])
            else:
                if i.kind == "lag":
                    i.orig = m.group(1)
                ctx = {"type": "iface", "iface": i}; ir.mark(no, line, "converted")
            continue
        if t == "aaa":
            ctx = {"type": "aaa"}; ir.mark(no, line, "converted"); continue
        if re.match(r"(user-interface|ssh user)", t):
            ctx = {"type": "ign"}; ir.mark(no, line, "ignored", "원격접속 정책은 대상 장비 기본값 + SSH로 생성"); continue
        m = re.match(rf"ospf\s+(\d+)(?:\s+router-id\s+({IPV4}))?\s*$", t)
        if m and ir.ospf is None:
            ir.ospf = rt.Ospf(int(m.group(1)), rid=m.group(2))
            ctx = {"type": "ospf", "area": None}; ir.mark(no, line, "converted"); continue
        m = re.match(r"bgp\s+(\S+)$", t)
        if m and ir.bgp is None:
            ir.bgp = rt.Bgp(m.group(1))
            ctx = {"type": "bgp"}; ir.mark(no, line, "converted"); continue
        if re.match(r"(ospf|bgp|rip|isis)\b", t):
            ctx = {"type": "unsup", "reason": "VPN 인스턴스·다중 프로세스·RIP/IS-IS 는 자동 변환 미지원 — NW Wiki 참고"}
            ir.mark(no, line, "unsupported", ctx["reason"]); continue
        ctx = {"type": "unsup", "reason": "자동 변환 규칙 없음"}
        ir.mark(no, line, "unsupported", "자동 변환 규칙 없음")
    return ir


def _huawei_child(ir: IR, ctx: dict, no: int, line: str, t: str) -> None:
    typ = ctx["type"]
    if typ == "vlan":
        m = re.match(r"(?:name|description)\s+(.+)", t)
        if m:
            ir.vlans[ctx["ids"][0]] = m.group(1); ir.mark(no, line, "converted")
        else:
            ir.mark(no, line, "unsupported", "VLAN 하위 옵션 미지원")
        return
    if typ == "aaa":
        m = re.match(r"local-user\s+(\S+)\s+(.*)", t)
        if m:
            name, rest = m.group(1), m.group(2)
            u = next((u for u in ir.users if u["name"] == name), None)
            if not u:
                u = {"name": name, "admin": False}; ir.users.append(u)
            if re.search(r"privilege level 15", rest):
                u["admin"] = True
            ir.mark(no, line, "converted", "비밀번호 해시는 벤더 간 호환 불가 → 재설정 필요")
        else:
            ir.mark(no, line, "unsupported", "AAA 세부 정책은 로드맵 3단계")
        return
    if typ == "ign":
        ir.mark(no, line, "ignored"); return
    if typ == "unsup":
        ir.mark(no, line, "unsupported", ctx["reason"]); return
    if typ == "ospf":
        ir.mark(no, line, *rt.huawei_ospf_child(ir, ctx, t)); return
    if typ == "bgp":
        ir.mark(no, line, *rt.huawei_bgp_child(ir, t)); return

    i: Iface = ctx["iface"]
    if rt.iface_ospf(ir, i, t):
        ir.mark(no, line, "converted"); return
    rules = [
        (r"description\s+(.+)", lambda m: setattr(i, "description", m.group(1))),
        (r"shutdown$", lambda m: setattr(i, "shutdown", True)),
        (r"undo shutdown$", lambda m: setattr(i, "shutdown", False)),
        (r"port link-type (access|trunk)", lambda m: setattr(i, "mode", m.group(1))),
        (r"port default vlan\s+(\d+)", lambda m: (setattr(i, "access_vlan", int(m.group(1))), setattr(i, "mode", "access"))),
        (r"port trunk allow-pass vlan\s+(.+)", lambda m: _trunk_allowed(i, m.group(1))),
        (r"port trunk pvid vlan\s+(\d+)", lambda m: setattr(i, "native_vlan", int(m.group(1)))),
        (r"undo portswitch", lambda m: setattr(i, "mode", "routed")),
        (r"ip address\s+(.+)", lambda m: _ip(i, m.group(1))),
        (r"eth-trunk\s+(\d+)", lambda m: _member(ir, i, int(m.group(1)), None)),
        (r"mode (lacp|lacp-static|lacp-dynamic)", lambda m: setattr(i, "lag_mode", "active")),
        (r"mode manual", lambda m: setattr(i, "lag_mode", "on")),
        (r"mtu\s+(\d+)", lambda m: setattr(i, "mtu", int(m.group(1)))),
        (r"stp edged-port enable", lambda m: setattr(i, "edge", True)),
    ]
    for pat, fn in rules:
        m = re.match(pat, t)
        if m:
            ir.mark(no, line, "unsupported" if fn(m) is False else "converted"); return
    ir.mark(no, line, "unsupported", "인터페이스 하위 명령 규칙 없음")


# ─────────────────────────────── 파서: Junos (set) ───────────────────────────────


def _junos_iface(ir: IR, name: str, unit: str | None) -> Iface | None:
    n = name.lower()
    m = re.fullmatch(r"(ge|xe|et|mge)-(\d+)/(\d+)/(\d+)", n)
    if m:
        speed = {"ge": "1G", "mge": "10G", "xe": "10G", "et": None}[m.group(1)]
        for i in ir.ifaces:
            if i.orig == name:
                return i
        i = Iface(orig=name, kind="eth", speed=speed); ir.ifaces.append(i); return i
    m = re.fullmatch(r"ae(\d+)", n)
    if m:
        lag = ir.lag(int(m.group(1)) + 1); lag.orig = name; return lag
    if n == "irb" and unit is not None:
        return ir.iface(f"Vlan{unit}")
    m = re.fullmatch(r"vlan", n)
    if m and unit is not None:
        return ir.iface(f"Vlan{unit}")
    if n == "lo0":
        return ir.iface(f"Loopback{unit or 0}")
    if n in ("em0", "me0", "fxp0", "re0:mgmt-0"):
        for i in ir.ifaces:
            if i.kind == "mgmt":
                return i
        i = Iface(orig=name, kind="mgmt"); ir.ifaces.append(i); return i
    return None


def parse_junos(text: str) -> IR:
    ir = IR()
    vlan_names: dict[str, int] = {}
    pending_members: list[tuple[Iface, list[str]]] = []
    st = {"groups": {}, "policies": {}, "ospf_export": []}

    def ref(name: str) -> Iface | None:          # Junos 논리 인터페이스 이름 → IR
        base, _, unit = name.partition(".")
        if base in ("irb", "vlan"):
            return ir.iface(f"Vlan{unit}") if unit else None
        if base == "lo0":
            return ir.iface(f"Loopback{unit or 0}")
        return _junos_iface(ir, base, None)
    if re.search(r"^\s*\w[\w-]*\s*\{\s*$", text, re.M) and not re.search(r"^set ", text, re.M):
        ir.notes.append("계층(중괄호) 형식은 'show configuration | display set' 결과로 변환해 입력하세요.")

    for no, raw in enumerate(text.replace("\r", "").split("\n"), 1):
        line = raw.rstrip(); t = line.strip()
        if not t:
            continue
        if t.startswith("#") or t.startswith("version ") or t.startswith("set version"):
            ir.mark(no, line, "ignored"); continue
        if not t.startswith("set "):
            ir.mark(no, line, "unsupported", "set 형식만 지원"); continue
        s = t[4:]

        def ok(fn=None):
            ir.mark(no, line, "converted")
        m = re.match(r"system host-name\s+(\S+)", s)
        if m:
            ir.hostname = m.group(1); ok(); continue
        m = re.match(r"system domain-name\s+(\S+)", s)
        if m:
            ir.domain = m.group(1); ok(); continue
        m = re.match(rf"system name-server\s+({IPV4})", s)
        if m:
            ir.dns.append(m.group(1)); ok(); continue
        m = re.match(rf"system ntp server\s+({IPV4})", s)
        if m:
            ir.ntp.append(m.group(1)); ok(); continue
        m = re.match(rf"system syslog host\s+({IPV4})", s)
        if m:
            if m.group(1) not in ir.syslog:
                ir.syslog.append(m.group(1))
            ok(); continue
        m = re.match(r"system login user\s+(\S+)(.*)", s)
        if m:
            u = next((u for u in ir.users if u["name"] == m.group(1)), None)
            if not u:
                u = {"name": m.group(1), "admin": False}; ir.users.append(u)
            if "super-user" in m.group(2):
                u["admin"] = True
            ir.mark(no, line, "converted", "비밀번호 해시는 벤더 간 호환 불가 → 재설정 필요"); continue
        m = re.match(r'system login message\s+"?(.*?)"?$', s)
        if m:
            ir.banner = m.group(1).replace("\\n", "\n"); ok(); continue
        if re.match(r"system services ssh", s):
            ir.ssh = True; ok(); continue
        m = re.match(r'snmp community\s+"?([^"\s]+)"?\s+authorization\s+(read-only|read-write)', s)
        if m:
            ir.snmp.append({"community": m.group(1), "rw": m.group(2) == "read-write"}); ok(); continue
        m = re.match(r'snmp (location|contact)\s+"?(.*?)"?$', s)
        if m:
            setattr(ir, "snmp_" + m.group(1), m.group(2)); ok(); continue
        m = re.match(r"protocols (rstp|mstp|vstp)(.*)", s)
        if m:
            ir.stp = "mstp" if m.group(1) == "mstp" else "rstp"
            em = re.match(r"\s+interface\s+(\S+)\s+edge", m.group(2))
            if em:
                i = _junos_iface(ir, em.group(1), None)
                if i:
                    i.edge = True
            ok(); continue
        m = re.match(r"vlans\s+(\S+)\s+vlan-id\s+(\d+)", s)
        if m:
            v = int(m.group(2)); vlan_names[m.group(1)] = v; ir.vlans[v] = m.group(1); ok(); continue
        m = re.match(r"vlans\s+(\S+)\s+(l3-interface|description)\s+", s)
        if m:
            ok(); continue
        m = re.match(rf"routing-options static route\s+({IPV4})/(\d+)\s+next-hop\s+({IPV4})", s)
        if m:
            ir.routes.append({"prefix": m.group(1), "plen": int(m.group(2)), "nh": m.group(3)}); ok(); continue
        if re.match(r"chassis aggregated-devices", s):
            ir.mark(no, line, "ignored", "LAG 수에 맞게 자동 생성"); continue
        m = re.match(r"interfaces\s+(\S+)\s+(?:unit\s+(\d+)\s+)?(.*)", s)
        if m:
            name, unit, rest = m.group(1), m.group(2), m.group(3)
            i = _junos_iface(ir, name, unit)
            if i is None:
                ir.mark(no, line, "unsupported", f"인터페이스 유형 미지원: {name}"); continue
            res = _junos_iface_attr(ir, i, rest, pending_members)
            ir.mark(no, line, "converted" if res else "unsupported", "" if res else "인터페이스 옵션 규칙 없음"); continue
        res = rt.junos_line(ir, s, st, ref)
        if res:
            ir.mark(no, line, *res); continue
        ir.mark(no, line, "unsupported", "자동 변환 규칙 없음")

    rt.junos_finish(ir, st)

    for i, members in pending_members:                 # VLAN 이름 → 번호
        ids = []
        for mname in members:
            if mname == "all":
                i.trunk_all = True
            elif mname.isdigit():
                ids.append(int(mname))
            elif mname in vlan_names:
                ids.append(vlan_names[mname])
            else:
                ir.notes.append(f"{i.orig}: 정의되지 않은 VLAN 이름 '{mname}'")
        if i.mode == "access" and ids:
            i.access_vlan = ids[0]
        elif ids:
            i.trunk_vlans = sorted(set(i.trunk_vlans + ids))
    return ir


def _junos_iface_attr(ir: IR, i: Iface, rest: str, pending: list) -> bool:
    m = re.match(r'description\s+"?(.*?)"?$', rest)
    if m:
        i.description = m.group(1); return True
    if rest == "disable":
        i.shutdown = True; return True
    m = re.match(r"family ethernet-switching (?:interface-mode|port-mode)\s+(access|trunk)", rest)
    if m:
        i.mode = m.group(1); return True
    m = re.match(r"family ethernet-switching vlan members\s+\[?\s*([^\]]+?)\s*\]?$", rest)
    if m:
        pending.append((i, m.group(1).split())); return True
    m = re.match(r"native-vlan-id\s+(\d+)", rest)
    if m:
        i.native_vlan = int(m.group(1)); return True
    m = re.match(r"family inet address\s+(.+)", rest)
    if m:
        a = parse_addr(m.group(1))
        if a:
            i.ipv4.append(a)
            if i.kind in ("eth", "lag"):
                i.mode = "routed"
            return True
        return False
    m = re.match(r"(?:ether-options|gigether-options)\s+802\.3ad\s+ae(\d+)", rest)
    if m:
        _member(ir, i, int(m.group(1)) + 1, None); return True
    m = re.match(r"aggregated-ether-options lacp\s+(active|passive)", rest)
    if m:
        i.lag_mode = m.group(1); return True
    m = re.match(r"mtu\s+(\d+)", rest)
    if m:
        i.mtu = int(m.group(1)) - 14; return True
    if rest in ("family ethernet-switching", "family inet"):
        return True
    if re.match(r"description\s", rest):
        return True
    return False


# ─────────────────────────────── 이름 매핑 ───────────────────────────────


def assign_names(ir: IR, target: str, overrides: dict[str, str] | None = None) -> None:
    g, per = 0, {}
    for i in ir.ifaces:
        if i.kind == "eth":
            g += 1
            key = i.speed or "def"
            per[key] = per.get(key, 0) + 1
            i.gidx, i.sidx = g, per[key]
    for i in ir.ifaces:
        i.target = (overrides or {}).get(i.orig) or auto_name(target, i)


def auto_name(target: str, i: Iface) -> str:
    sp = i.speed or "def"
    if i.kind == "eth":
        if target == "cisco_ios":
            pre = {"10G": "TenGigabitEthernet1/1/", "25G": "TwentyFiveGigE1/1/", "40G": "FortyGigabitEthernet1/1/", "100G": "HundredGigE1/1/"}.get(sp, "GigabitEthernet1/0/")
            return f"{pre}{i.sidx}"
        if target == "cisco_nxos":
            return f"Ethernet1/{i.gidx}"
        if target == "arista_eos":
            return f"Ethernet{i.gidx}"
        if target == "juniper_junos":
            pre = {"1G": "ge", "10G": "xe", "25G": "et", "40G": "et", "100G": "et"}.get(sp, "ge")
            return f"{pre}-0/0/{i.gidx - 1}"
        if target == "huawei_vrp":
            pre = {"10G": "XGigabitEthernet0/0/", "25G": "25GE1/0/", "40G": "40GE1/0/", "100G": "100GE1/0/"}.get(sp, "GigabitEthernet0/0/")
            return f"{pre}{i.sidx}"
        if target == "aruba_cx":
            return f"1/1/{i.gidx}"
    if i.kind == "lag":
        return {"cisco_ios": f"Port-channel{i.num}", "cisco_nxos": f"port-channel{i.num}", "arista_eos": f"Port-Channel{i.num}",
                "juniper_junos": f"ae{max(i.num - 1, 0)}", "huawei_vrp": f"Eth-Trunk{i.num}", "aruba_cx": f"lag {i.num}"}[target]
    if i.kind == "svi":
        return {"cisco_ios": f"Vlan{i.num}", "cisco_nxos": f"Vlan{i.num}", "arista_eos": f"Vlan{i.num}",
                "juniper_junos": f"irb.{i.num}", "huawei_vrp": f"Vlanif{i.num}", "aruba_cx": f"vlan {i.num}"}[target]
    if i.kind == "loop":
        return {"cisco_ios": f"Loopback{i.num}", "cisco_nxos": f"loopback{i.num}", "arista_eos": f"Loopback{i.num}",
                "juniper_junos": f"lo0.{i.num}", "huawei_vrp": f"LoopBack{i.num}", "aruba_cx": f"loopback {i.num}"}[target]
    return {"cisco_ios": "GigabitEthernet0/0", "cisco_nxos": "mgmt0", "arista_eos": "Management1",
            "juniper_junos": "em0.0", "huawei_vrp": "MEth0/0/1", "aruba_cx": "mgmt"}[target]


# ─────────────────────────────── 생성기 ───────────────────────────────


def _vname(ir: IR, v: int) -> str:
    n = ir.vlans.get(v)
    return re.sub(r"[^\w.-]", "_", n) if n else f"VLAN{v:04d}"


def _lag_of(ir: IR, i: Iface) -> Iface | None:
    return next((l for l in ir.ifaces if l.kind == "lag" and l.num == i.lag_id), None)


def _ordered(ir: IR) -> list[Iface]:
    order = {"lag": 0, "eth": 1, "svi": 2, "loop": 3, "mgmt": 4}
    return sorted(ir.ifaces, key=lambda i: order[i.kind])


def _comm(o: dict, c: str) -> str:
    return SNMP_MASK if o.get("mask") else c


def _ios_family_iface(ir: IR, i: Iface, o: dict, style: str) -> list[str]:
    """Cisco IOS / NX-OS / Arista EOS 인터페이스 블록 (문법이 유사한 계열)."""
    L = [f"interface {i.target}"]
    slash = style in ("nxos", "eos")
    if i.description:
        L.append(f" description {i.description}")
    if i.kind == "mgmt" and style == "nxos":
        L.append(" vrf member management")
    if i.kind in ("eth", "lag"):
        if i.is_l3:
            L.append(" no switchport")
        elif i.mode in ("access", "trunk"):
            if style == "nxos":
                L.append(" switchport")
            L.append(f" switchport mode {i.mode}")
            if i.mode == "access" and i.access_vlan:
                L.append(f" switchport access vlan {i.access_vlan}")
            if i.mode == "trunk":
                if i.native_vlan:
                    L.append(f" switchport trunk native vlan {i.native_vlan}")
                if i.trunk_vlans and not i.trunk_all:
                    L.append(f" switchport trunk allowed vlan {compress_vlans(i.trunk_vlans)}")
        if i.lag_id:
            lag = _lag_of(ir, i)
            L.append(f" channel-group {i.lag_id} mode {(lag.lag_mode if lag else None) or 'active'}")
        if i.mtu:
            L.append(f" mtu {i.mtu}")
        if i.edge:
            L.append(" spanning-tree port type edge" if style == "nxos" else " spanning-tree portfast")
    for idx, (a, p) in enumerate(i.ipv4):
        addr = f"{a}/{p}" if slash else f"{a} {prefix_to_mask(p)}"
        L.append(f" ip address {addr}" + (" secondary" if idx else ""))
    L += rt.iface_lines(ir, i, {"ios": "cisco_ios", "nxos": "cisco_nxos", "eos": "arista_eos"}[style])
    if i.shutdown:
        L.append(" shutdown")
    elif i.kind != "loop":
        L.append(" no shutdown")
    L.append("!")
    return L


def gen_cisco_family(ir: IR, o: dict, style: str) -> list[str]:
    nx, eos = style == "nxos", style == "eos"
    L: list[str] = []
    lags = [i for i in ir.ifaces if i.kind == "lag"]
    svis = [i for i in ir.ifaces if i.kind == "svi"]
    if nx:
        if lags:
            L.append("feature lacp")
        if svis:
            L.append("feature interface-vlan")
        L += rt.nx_features(ir)
        L.append("!")
    if ir.hostname:
        L.append(f"hostname {ir.hostname}")
    if ir.domain:
        L.append(f"dns domain {ir.domain}" if eos else f"ip domain-name {ir.domain}")
    if ir.dns:
        L.append(("ip name-server vrf default " if eos else "ip name-server ") + " ".join(ir.dns))
    for a in ir.ntp:
        L.append(f"ntp server {a}" + (" use-vrf default" if nx else ""))
    for a in ir.syslog:
        L.append(f"logging server {a}" if nx else f"logging host {a}")
    for s in ir.snmp:
        c = _comm(o, s["community"])
        if nx:
            L.append(f"snmp-server community {c} group {'network-admin' if s['rw'] else 'network-operator'}")
        else:
            L.append(f"snmp-server community {c} {('RW' if s['rw'] else 'RO') if not eos else ('rw' if s['rw'] else 'ro')}")
    if ir.snmp_location:
        L.append(f"snmp-server location {ir.snmp_location}")
    if ir.snmp_contact:
        L.append(f"snmp-server contact {ir.snmp_contact}")
    for u in ir.users:
        if nx:
            L.append(f"username {u['name']} password {PW} role {'network-admin' if u['admin'] else 'network-operator'}")
        elif eos:
            L.append(f"username {u['name']} privilege {15 if u['admin'] else 1} role {'network-admin' if u['admin'] else 'network-operator'} secret {PW}")
        else:
            L.append(f"username {u['name']} privilege {15 if u['admin'] else 1} secret {PW}")
    if style == "ios" and (ir.ssh or ir.users):
        L += ["ip ssh version 2", "! crypto key generate rsa modulus 2048   ← 장비에서 1회 실행"]
    if ir.stp:
        L.append("spanning-tree mode " + {"mstp": "mst" if not eos else "mstp", "rstp": "rapid-pvst", "pvst": "rapid-pvst"}[ir.stp])
    if not nx and (any(i.is_l3 for i in ir.ifaces) or any(s.ipv4 for s in svis) or ir.routes):
        L.append("ip routing")
    L.append("!")
    for v in sorted(ir.vlans):
        if v == 1:
            continue
        L.append(f"vlan {v}")
        if ir.vlans[v]:
            L.append(f" name {ir.vlans[v]}")
        L.append("!")
    for i in _ordered(ir):
        L += _ios_family_iface(ir, i, o, style)
    for r in ir.routes:
        if nx or eos:
            L.append(f"ip route {r['prefix']}/{r['plen']} {r['nh']}")
        else:
            L.append(f"ip route {r['prefix']} {prefix_to_mask(r['plen'])} {r['nh']}")
    if ir.gateway:
        L.append(f"ip default-gateway {ir.gateway}" if style == "ios" else f"ip route 0.0.0.0/0 {ir.gateway}")
    L += rt.gen_routing(ir, {"ios": "cisco_ios", "nxos": "cisco_nxos", "eos": "arista_eos"}[style])
    if ir.banner:
        if eos:
            L += ["banner motd", *ir.banner.split("\n"), "EOF"]
        else:
            L.append(f"banner motd #{ir.banner}#")
    if style == "ios" and (ir.ssh or ir.users):
        L += ["line vty 0 15", " login local", " transport input ssh", "!"]
    if style == "ios":
        L.append("end")
    return L


def gen_junos(ir: IR, o: dict) -> list[str]:
    L: list[str] = []
    S = L.append
    if ir.hostname:
        S(f"set system host-name {ir.hostname}")
    if ir.domain:
        S(f"set system domain-name {ir.domain}")
    for a in ir.dns:
        S(f"set system name-server {a}")
    for a in ir.ntp:
        S(f"set system ntp server {a}")
    for a in ir.syslog:
        S(f"set system syslog host {a} any notice")
    for s in ir.snmp:
        S(f"set snmp community {_comm(o, s['community'])} authorization {'read-write' if s['rw'] else 'read-only'}")
    if ir.snmp_location:
        S(f'set snmp location "{ir.snmp_location}"')
    if ir.snmp_contact:
        S(f'set snmp contact "{ir.snmp_contact}"')
    for u in ir.users:
        S(f'set system login user {u["name"]} class {"super-user" if u["admin"] else "read-only"} authentication encrypted-password "{PW}"')
    if ir.ssh or ir.users:
        S("set system services ssh")
    if ir.banner:
        S('set system login message "' + ir.banner.replace('"', "'").replace("\n", "\\n") + '"')
    stp = "mstp" if ir.stp == "mstp" else "rstp"
    S(f"set protocols {stp}")
    lags = [i for i in ir.ifaces if i.kind == "lag"]
    if lags:
        count = max(int(re.sub(r"\D", "", l.target) or 0) for l in lags) + 1
        S(f"set chassis aggregated-devices ethernet device-count {count}")
    svi_by_vlan = {i.num: i for i in ir.ifaces if i.kind == "svi"}
    for v in sorted(ir.vlans):
        S(f"set vlans {_vname(ir, v)} vlan-id {v}")
        if v in svi_by_vlan:
            S(f"set vlans {_vname(ir, v)} l3-interface {svi_by_vlan[v].target}")
    for i in _ordered(ir):
        base, _, unit = i.target.partition(".")
        unit = unit or "0"
        P = f"set interfaces {base}"
        if i.kind in ("svi", "loop", "mgmt"):
            if i.description:
                S(f'{P} unit {unit} description "{i.description}"')
            for a, p in i.ipv4:
                S(f"{P} unit {unit} family inet address {a}/{p}")
            if i.shutdown:
                S(f"{P} unit {unit} disable")
            continue
        if i.description:
            S(f'{P} description "{i.description}"')
        if i.shutdown:
            S(f"{P} disable")
        if i.lag_id:
            lag = _lag_of(ir, i)
            S(f"{P} ether-options 802.3ad {lag.target if lag else 'ae0'}")
            continue
        if i.kind == "lag" and i.lag_mode != "on":
            S(f"{P} aggregated-ether-options lacp {i.lag_mode or 'active'}")
        if i.mtu:
            S(f"{P} mtu {i.mtu + 14}")
        if i.is_l3:
            for a, p in i.ipv4:
                S(f"{P} unit 0 family inet address {a}/{p}")
        elif i.mode == "access":
            S(f"{P} unit 0 family ethernet-switching interface-mode access")
            if i.access_vlan:
                S(f"{P} unit 0 family ethernet-switching vlan members {_vname(ir, i.access_vlan)}")
        elif i.mode == "trunk":
            S(f"{P} unit 0 family ethernet-switching interface-mode trunk")
            if i.trunk_all or not i.trunk_vlans:
                S(f"{P} unit 0 family ethernet-switching vlan members all")
            else:
                names = " ".join(_vname(ir, v) for v in i.trunk_vlans)
                S(f"{P} unit 0 family ethernet-switching vlan members [ {names} ]")
            if i.native_vlan:
                S(f"{P} native-vlan-id {i.native_vlan}")
        if i.edge:
            S(f"set protocols {stp} interface {base} edge")
    for r in ir.routes:
        S(f"set routing-options static route {r['prefix']}/{r['plen']} next-hop {r['nh']}")
    if ir.gateway:
        S(f"set routing-options static route 0.0.0.0/0 next-hop {ir.gateway}")
    L += rt.gen_routing(ir, "juniper_junos")
    return L


def gen_huawei(ir: IR, o: dict) -> list[str]:
    L: list[str] = []
    S = L.append
    if ir.hostname:
        S(f"sysname {ir.hostname}")
    if ir.dns or ir.domain:
        S("dns resolve")
        for a in ir.dns:
            S(f"dns server {a}")
        if ir.domain:
            S(f"dns domain {ir.domain}")
    for a in ir.ntp:
        S(f"ntp-service unicast-server {a}")
    for a in ir.syslog:
        S(f"info-center loghost {a}")
    if ir.snmp:
        S("snmp-agent"); S("snmp-agent sys-info version v2c")
        for s in ir.snmp:
            S(f"snmp-agent community {'write' if s['rw'] else 'read'} cipher {_comm(o, s['community'])}")
    if ir.snmp_location:
        S(f"snmp-agent sys-info location {ir.snmp_location}")
    if ir.snmp_contact:
        S(f"snmp-agent sys-info contact {ir.snmp_contact}")
    if ir.users:
        S("aaa")
        for u in ir.users:
            S(f" local-user {u['name']} password irreversible-cipher {PW}")
            S(f" local-user {u['name']} privilege level {15 if u['admin'] else 1}")
            S(f" local-user {u['name']} service-type ssh terminal")
        S("quit")
    if ir.ssh or ir.users:
        S("stelnet server enable")
    if ir.stp:
        S(f"stp mode {'mstp' if ir.stp == 'mstp' else 'rstp'}")
    vl = [v for v in sorted(ir.vlans) if v != 1]
    if vl:
        S("vlan batch " + compress_vlans(vl, " ", " to "))
        for v in vl:
            if ir.vlans[v]:
                S(f"vlan {v}"); S(f" name {ir.vlans[v]}"); S("quit")
    S("#")
    for i in _ordered(ir):
        S(f"interface {i.target}")
        if i.description:
            S(f" description {i.description}")
        if i.kind in ("eth", "lag"):
            if i.kind == "lag" and i.lag_mode != "on":
                S(" mode lacp")
            if i.lag_id:
                S(f" eth-trunk {i.lag_id}")
            elif i.is_l3:
                S(" undo portswitch")
            elif i.mode == "access":
                S(" port link-type access")
                if i.access_vlan:
                    S(f" port default vlan {i.access_vlan}")
            elif i.mode == "trunk":
                S(" port link-type trunk")
                if i.native_vlan:
                    S(f" port trunk pvid vlan {i.native_vlan}")
                S(" port trunk allow-pass vlan " + ("all" if i.trunk_all or not i.trunk_vlans else compress_vlans(i.trunk_vlans, " ", " to ")))
            if i.edge:
                S(" stp edged-port enable")
            if i.mtu and i.is_l3:
                S(f" mtu {i.mtu}")
        for idx, (a, p) in enumerate(i.ipv4):
            S(f" ip address {a} {prefix_to_mask(p)}" + (" sub" if idx else ""))
        L += rt.iface_lines(ir, i, "huawei_vrp")
        if i.shutdown:
            S(" shutdown")
        elif i.kind != "loop":
            S(" undo shutdown")
        S("#")
    for r in ir.routes:
        S(f"ip route-static {r['prefix']} {prefix_to_mask(r['plen'])} {r['nh']}")
    if ir.gateway:
        S(f"ip route-static 0.0.0.0 0.0.0.0 {ir.gateway}")
    L += rt.gen_routing(ir, "huawei_vrp")
    if ir.banner:
        S('header login information "' + ir.banner.replace('"', "'") + '"')
    S("return")
    return L


def gen_aruba(ir: IR, o: dict) -> list[str]:
    L: list[str] = []
    S = L.append
    if ir.hostname:
        S(f"hostname {ir.hostname}")
    if ir.domain:
        S(f"ip dns domain-name {ir.domain}")
    for a in ir.dns:
        S(f"ip dns server-address {a}")
    for a in ir.ntp:
        S(f"ntp server {a} iburst")
    if ir.ntp:
        S("ntp enable")
    for a in ir.syslog:
        S(f"logging {a}")
    for s in ir.snmp:
        S(f"snmp-server community {_comm(o, s['community'])}")
        if s["rw"]:
            S(" access-level rw")
    if ir.snmp:
        S("snmp-server vrf default")
    for u in ir.users:
        S(f"user {u['name']} group {'administrators' if u['admin'] else 'operators'} password plaintext {PW}")
    if ir.ssh or ir.users:
        S("ssh server vrf default")
    if ir.stp:
        S("spanning-tree"); S(f"spanning-tree mode {'mstp' if ir.stp == 'mstp' else 'rpvst'}")
    S("!")
    for v in sorted(ir.vlans):
        S(f"vlan {v}")
        if ir.vlans[v]:
            S(f"    name {ir.vlans[v]}")
        S("!")
    for i in _ordered(ir):
        S(f"interface {i.target}")
        if i.description:
            S(f"    description {i.description}")
        S("    shutdown" if i.shutdown else "    no shutdown")
        if i.kind in ("eth", "lag"):
            if i.lag_id:
                S(f"    lag {i.lag_id}")
            elif i.is_l3:
                S("    routing")
            elif i.mode:
                S("    no routing")
                if i.mode == "access" and i.access_vlan:
                    S(f"    vlan access {i.access_vlan}")
                if i.mode == "trunk":
                    if i.native_vlan:
                        S(f"    vlan trunk native {i.native_vlan}")
                    S("    vlan trunk allowed " + ("all" if i.trunk_all or not i.trunk_vlans else compress_vlans(i.trunk_vlans)))
            if i.kind == "lag" and i.lag_mode != "on":
                S(f"    lacp mode {i.lag_mode or 'active'}")
            if i.mtu:
                S(f"    mtu {i.mtu}")
            if i.edge:
                S("    spanning-tree port-type admin-edge")
        for a, p in i.ipv4:
            S(f"    {'ip static' if i.kind == 'mgmt' else 'ip address'} {a}/{p}")
        L += rt.iface_lines(ir, i, "aruba_cx")
        S("!")
    for r in ir.routes:
        S(f"ip route {r['prefix']}/{r['plen']} {r['nh']}")
    if ir.gateway:
        S(f"ip route 0.0.0.0/0 {ir.gateway}")
    L += rt.gen_routing(ir, "aruba_cx")
    if ir.banner:
        S("banner motd !"); L += ir.banner.split("\n"); S("!")
    return L


GENERATORS = {
    "cisco_ios": lambda ir, o: gen_cisco_family(ir, o, "ios"),
    "cisco_nxos": lambda ir, o: gen_cisco_family(ir, o, "nxos"),
    "arista_eos": lambda ir, o: gen_cisco_family(ir, o, "eos"),
    "juniper_junos": gen_junos,
    "huawei_vrp": gen_huawei,
    "aruba_cx": gen_aruba,
}

PARSERS = {
    "cisco_ios": parse_ios_like,
    "cisco_nxos": parse_ios_like,
    "arista_eos": parse_ios_like,
    "aruba_cx": parse_ios_like,
    "juniper_junos": parse_junos,
    "huawei_vrp": parse_huawei,
}

# 대상 벤더별 기본값 차이·주의사항 (공식 매뉴얼 기준 정리)
TARGET_TIPS = {
    "cisco_ios": ["VTP 모드(transparent/off) 확인 후 VLAN 적용", "SSH 사용 전 'crypto key generate rsa' 1회 실행", "적용 후 'write memory' 로 저장"],
    "cisco_nxos": ["N9K 물리 포트 기본값이 L3일 수 있어 switchport 를 명시함", "feature 명령(lacp, interface-vlan)을 먼저 적용", "'copy running-config startup-config' 로 저장"],
    "arista_eos": ["EOS 기본 STP 모드는 MSTP — 원본과 다르면 모드 명시", "물리 포트는 기본 L2(switchport)", "'write memory' 로 저장"],
    "juniper_junos": ["candidate 설정은 commit 전까지 미적용 — 'commit confirmed 5' 권장", "Junos MTU는 L2 헤더 포함값(원본+14) 으로 변환", "VLAN 은 이름 기반 참조 — 이름 없는 VLAN 은 VLANxxxx 로 생성"],
    "huawei_vrp": ["VRP 포트 기본 link-type(hybrid 등)은 모델별 상이 — link-type 명시", "'undo portswitch' 는 L3 지원 모델에서만 동작", "적용 후 'save' 필수"],
    "aruba_cx": ["AOS-CX 포트 기본 상태(shutdown/routing)는 모델별 상이 — 명시적으로 지정", "'write memory' 로 저장"],
}


def _validate(ir: IR) -> list[str]:
    warns = []
    used = set()
    for i in ir.ifaces:
        if i.access_vlan:
            used.add(i.access_vlan)
        used.update(i.trunk_vlans)
        if i.native_vlan:
            used.add(i.native_vlan)
        if i.kind == "svi":
            used.add(i.num)
    for v in sorted(used):
        if v not in ir.vlans:
            ir.vlans[v] = None
            warns.append(f"VLAN {v} 이 참조되었으나 정의가 없어 자동 생성함")
    seen = {}
    for i in ir.ifaces:
        for a, _ in i.ipv4:
            if a in seen:
                warns.append(f"IP 중복: {a} ({seen[a]}, {i.orig})")
            seen[a] = i.orig
    if ir.users:
        warns.append(f"로컬 계정 {len(ir.users)}개: 비밀번호 해시는 벤더 간 호환 불가 → {PW} 를 실제 값으로 교체")
    speedless = [i.orig for i in ir.ifaces if i.kind == "eth" and i.speed is None]
    if speedless:
        warns.append(f"포트 속도 정보 없음({len(speedless)}개) — 대상 포트 속도/모듈을 매핑 표에서 확인")
    return warns


def _routing_summary(ir: IR, target: str) -> str:
    parts = []
    if ir.ospf:
        members = rt.ospf_members(ir)
        areas = sorted({a for _, a in members} | {a for *_, a in ir.ospf.networks})
        mode = "network 문" if target in rt.NETWORK_STYLE else "인터페이스 단위"
        parts.append(f"OSPF {ir.ospf.pid} (영역 {', '.join(areas) or '-'}, 인터페이스 {len(members)}개 → {mode} 방식)")
    if ir.bgp:
        parts.append(f"BGP AS {ir.bgp.asn} (이웃 {len(ir.bgp.neighbors)}, 광고 network {len(ir.bgp.networks)}, 재분배 {', '.join(ir.bgp.redistribute) or '없음'})")
    return "동적 라우팅: " + ("; ".join(parts) if parts else "없음")


def convert(text: str, source: str = "auto", target: str = "juniper_junos", options: dict | None = None) -> dict:
    o = {"mask": True, **(options or {})}
    det = detect(text)
    src = det["vendor"] if source in ("auto", "", None) else source
    if src not in PARSERS or target not in GENERATORS:
        raise ValueError("지원하지 않는 벤더입니다.")
    ir = PARSERS[src](text)
    warns = ir.notes + _validate(ir)
    assign_names(ir, target, o.get("mapping"))
    warns += rt.routing_warnings(ir, target)
    if src == target:
        warns.insert(0, "원본과 대상 벤더가 같습니다 — 포트 이름 재매핑 결과만 반영됩니다.")

    body = GENERATORS[target](ir, o)
    c = VENDORS[target]["comment"]
    header = [f"{c} ===== Smart Change Network : {VENDORS[src]['label']} → {VENDORS[target]['label']} =====",
              f"{c} Best-effort 자동 변환 결과입니다. 적용 전 반드시 검토하세요."]
    output = "\n".join(header + body) + "\n"

    stats = {"converted": 0, "ignored": 0, "unsupported": 0}
    for tr in ir.trace:
        stats[tr["status"]] += 1
    meaningful = stats["converted"] + stats["unsupported"]
    stats["total"] = len(ir.trace)
    stats["rate"] = round(100 * stats["converted"] / meaningful, 1) if meaningful else 0.0

    kinds = {k: sum(1 for i in ir.ifaces if i.kind == k) for k in ("eth", "lag", "svi", "loop", "mgmt")}
    unsupported = [tr for tr in ir.trace if tr["status"] == "unsupported"]
    reasoning = [
        f"원본 분석: {VENDORS[src]['label']}"
        + (f" 자동 감지(신뢰도 {int(det['confidence'] * 100)}%, 근거: {det['reason']})" if source in ("auto", "", None) else " (사용자 지정)")
        + f", 유효 라인 {stats['total']}개",
        f"구조화(IR): VLAN {len(ir.vlans)}, 물리포트 {kinds['eth']}, LAG {kinds['lag']}, SVI {kinds['svi']}, Loopback {kinds['loop']}, 정적경로 {len(ir.routes) + (1 if ir.gateway else 0)}",
        _routing_summary(ir, target),
        f"포트 매핑: {VENDORS[target]['label']} 명명 규칙으로 {len(ir.ifaces)}개 인터페이스 재매핑 (속도 그룹별 순번)",
        f"문법 변환: {VENDORS[target]['label']} 문법·기본값 차이 반영, 민감정보 {'마스킹' if o['mask'] else '원문 유지'}",
        f"검증: 변환 {stats['converted']} / 미지원 {stats['unsupported']} / 무시 {stats['ignored']} 라인 → 자동 변환율 {stats['rate']}%",
    ]
    return {
        "source": src,
        "target": target,
        "detected": det,
        "output": output,
        "stats": stats,
        "reasoning": reasoning,
        "warnings": warns,
        "tips": TARGET_TIPS[target],
        "mapping": [{"orig": i.orig, "target": i.target, "kind": i.kind, "speed": i.speed} for i in _ordered(ir)],
        "unsupported": unsupported,
        "refs": refs_for(target),
    }
