"""OSPF · BGP 파싱/생성 (벤더 중립 모델).

OSPF 활성화 방식이 벤더마다 달라서 IR 에서는 '인터페이스 ↔ 영역' 소속으로 정규화한다.
  - network 문 방식   : Cisco IOS, Arista EOS, Huawei VRP
  - 인터페이스 방식    : Cisco NX-OS, HPE Aruba AOS-CX, Juniper Junos
network 문은 인터페이스 IP 와 대조해 소속을 계산하고, 인터페이스 방식 원본은 서브넷으로 network 문을 만든다.
"""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field

IPV4 = r"\d{1,3}(?:\.\d{1,3}){3}"
BGP_PW = "<BGP_PASSWORD>"
NX_RMAP = "SCN-ALLOW-ALL"

OK = ("converted", "")


# ─────────────────────────────── 모델 ───────────────────────────────


@dataclass
class Ospf:
    pid: int = 1
    rid: str | None = None
    networks: list[tuple[str, int, str]] = field(default_factory=list)   # (network, plen, area)
    areas: list[str] = field(default_factory=list)
    passive_default: bool = False
    default_originate: bool = False
    default_always: bool = False
    redistribute: list[str] = field(default_factory=list)                # connected | static | bgp


@dataclass
class Neighbor:
    ip: str
    remote_as: str | None = None
    description: str | None = None
    update_source: object = None          # Iface
    multihop: int | None = None
    password: bool = False
    nhs: bool = False


@dataclass
class Bgp:
    asn: str
    rid: str | None = None
    neighbors: list[Neighbor] = field(default_factory=list)
    networks: list[tuple[str, int]] = field(default_factory=list)
    redistribute: list[str] = field(default_factory=list)                # connected | static | ospf

    def nbr(self, ip: str) -> Neighbor:
        for n in self.neighbors:
            if n.ip == ip:
                return n
        n = Neighbor(ip)
        self.neighbors.append(n)
        return n


# ─────────────────────────────── 유틸 ───────────────────────────────


def area_dotted(a: str) -> str:
    a = a.strip()
    if a.isdigit():
        n = int(a)
        return ".".join(str((n >> s) & 255) for s in (24, 16, 8, 0))
    return a


def area_short(a: str) -> str:
    return str(int(ipaddress.IPv4Address(area_dotted(a))))


def plen_to_mask(p: int) -> str:
    return str(ipaddress.IPv4Network(f"0.0.0.0/{p}").netmask)


def plen_to_wc(p: int) -> str:
    return str(ipaddress.IPv4Network(f"0.0.0.0/{p}").hostmask)


def wc_to_plen(wc: str) -> int:
    return 32 - sum(bin(int(o)).count("1") for o in wc.split("."))


def mask_to_plen(m: str) -> int:
    return sum(bin(int(o)).count("1") for o in m.split("."))


def net_of(ip: str, plen: int) -> str:
    return str(ipaddress.IPv4Network(f"{ip}/{plen}", strict=False).network_address)


def classful(ip: str) -> int:
    first = int(ip.split(".")[0])
    return 8 if first < 128 else 16 if first < 192 else 24


def _add(lst: list, v) -> None:
    if v not in lst:
        lst.append(v)


def _redis(word: str) -> str | None:
    return {"connected": "connected", "direct": "connected", "static": "static",
            "ospf": "ospf", "bgp": "bgp"}.get(word.lower())


# ─────────────────────────── 파서: IOS 계열 ───────────────────────────


def iface_ospf(ir, i, t: str) -> bool:
    """인터페이스 하위의 OSPF 명령 (IOS/EOS/NX-OS/AOS-CX/Huawei)."""
    m = re.match(r"(?:ip (?:router )?ospf|ospf enable)(?:\s+(\d+))?\s+area\s+(\S+)$", t)
    if m:
        if ir.ospf is None:
            ir.ospf = Ospf(int(m.group(1) or 1))
        i.ospf_area = area_dotted(m.group(2))
        return True
    if re.match(r"ip ospf passive(-interface)?$", t):
        i.ospf_passive = True
        return True
    m = re.match(r"(?:ip )?ospf cost\s+(\d+)", t)
    if m:
        i.ospf_cost = int(m.group(1))
        return True
    if re.match(r"(?:ip ospf network point-to-point|ospf network-type p2p)$", t):
        i.ospf_p2p = True
        return True
    return False


def ios_ospf_child(ir, t: str) -> tuple[str, str]:
    o = ir.ospf
    m = re.match(rf"router-id\s+({IPV4})", t)
    if m:
        o.rid = m.group(1); return OK
    m = re.match(rf"network\s+({IPV4})\s+({IPV4})\s+area\s+(\S+)", t)
    if m:
        p = wc_to_plen(m.group(2))
        _add(o.networks, (net_of(m.group(1), p), p, area_dotted(m.group(3)))); return OK
    m = re.match(rf"network\s+({IPV4})/(\d+)\s+area\s+(\S+)", t)
    if m:
        p = int(m.group(2))
        _add(o.networks, (net_of(m.group(1), p), p, area_dotted(m.group(3)))); return OK
    if t == "passive-interface default":
        o.passive_default = True; return OK
    m = re.match(r"(no\s+)?passive-interface\s+(.+)", t)
    if m:
        i = ir.iface(m.group(2))
        if i is None:
            return ("unsupported", "인터페이스를 해석할 수 없음")
        i.ospf_passive = not m.group(1); return OK
    m = re.match(r"redistribute\s+(connected|direct|static|bgp)\b(.*)", t)
    if m:
        _add(o.redistribute, _redis(m.group(1)))
        if "route-map" in m.group(2):
            return ("converted", "route-map 조건은 미반영 — 전체 재분배로 변환")
        return OK
    m = re.match(r"default-information originate(.*)", t)
    if m:
        o.default_originate = True
        o.default_always = "always" in m.group(1)
        return OK
    m = re.match(r"area\s+(\S+)$", t)
    if m:
        _add(o.areas, area_dotted(m.group(1))); return OK
    if re.match(r"(log-adjacency-changes.*|no shutdown|exit)$", t):
        return ("ignored", "기본 동작")
    return ("unsupported", "OSPF 세부 옵션(인증·스텁·타이머 등) 규칙 없음")


def ios_bgp_child(ir, ctx: dict, line: str, t: str) -> tuple[str, str]:
    b = ir.bgp
    indent = len(line) - len(line.lstrip())

    # IPv4 이외 address-family 블록은 통째로 미지원
    if ctx.get("af_skip") and indent > ctx["af_indent"]:
        return ("unsupported", "IPv4 유니캐스트 외 address-family 미지원")
    ctx["af_skip"] = False

    # NX-OS 형식: 'neighbor X' 아래 들여쓴 하위 명령 → 'neighbor X <cmd>' 로 정규화
    if ctx.get("nbr") and indent > ctx["nbr_indent"]:
        t = f"neighbor {ctx['nbr']} {t}"
    else:
        ctx["nbr"] = None
        m = re.fullmatch(rf"neighbor\s+({IPV4})(?:\s+remote-as\s+(\S+))?", t)
        if m:
            ctx["nbr"], ctx["nbr_indent"] = m.group(1), indent

    m = re.match(r"address-family\s+(.+)", t)
    if m:
        if re.fullmatch(r"ipv4(\s+unicast)?", m.group(1).strip()):
            return OK
        ctx["af_skip"], ctx["af_indent"] = True, indent
        return ("unsupported", "IPv4 유니캐스트 외 address-family 미지원")

    m = re.match(rf"(?:bgp\s+)?router-id\s+({IPV4})", t)
    if m:
        b.rid = m.group(1); return OK
    if re.match(r"(bgp log-neighbor-changes|no bgp default ipv4-unicast|no synchronization|no auto-summary|exit)$", t):
        return ("ignored", "기본 동작")

    m = re.match(rf"neighbor\s+({IPV4})(?:\s+(.*))?$", t)
    if m:
        n, rest = b.nbr(m.group(1)), (m.group(2) or "").strip()
        if not rest:
            return OK
        mm = re.match(r"remote-as\s+(\S+)", rest)
        if mm:
            n.remote_as = mm.group(1); return OK
        mm = re.match(r"description\s+(.+)", rest)
        if mm:
            n.description = mm.group(1).strip('"'); return OK
        mm = re.match(r"update-source\s+(.+)", rest)
        if mm:
            n.update_source = ir.iface(mm.group(1)); return OK
        mm = re.match(r"ebgp-multihop(?:\s+(\d+))?", rest)
        if mm:
            n.multihop = int(mm.group(1) or 255); return OK
        if re.match(r"password\b", rest):
            n.password = True
            return ("converted", "BGP 인증키는 재설정 필요")
        if re.match(r"next-hop-self", rest):
            n.nhs = True; return OK
        if re.match(r"(activate|address-family ipv4( unicast)?|maximum-routes .*)$", rest):
            return ("ignored", "기본 동작")
        if re.match(r"send-community", rest):
            return ("ignored", "커뮤니티 정책을 쓰지 않으면 영향 없음 — 정책 사용 시 수동 확인")
        return ("unsupported", "BGP 이웃 정책(route-map·peer-group 등) 규칙 없음")

    m = re.match(rf"network\s+({IPV4})\s+mask\s+({IPV4})", t)
    if m:
        _add(b.networks, (m.group(1), mask_to_plen(m.group(2)))); return OK
    m = re.match(rf"network\s+({IPV4})/(\d+)", t)
    if m:
        _add(b.networks, (m.group(1), int(m.group(2)))); return OK
    m = re.match(rf"network\s+({IPV4})$", t)
    if m:
        _add(b.networks, (m.group(1), classful(m.group(1))))
        return ("converted", "클래스풀 network 문 → 클래스 기본 길이로 변환")
    m = re.match(r"redistribute\s+(connected|direct|static|ospf)\b(.*)", t)
    if m:
        _add(b.redistribute, _redis(m.group(1)))
        if "route-map" in m.group(2):
            return ("converted", "route-map 조건은 미반영 — 전체 재분배로 변환")
        return OK
    return ("unsupported", "BGP 세부 옵션 규칙 없음")


# ─────────────────────────── 파서: Huawei VRP ───────────────────────────


def huawei_ospf_child(ir, ctx: dict, t: str) -> tuple[str, str]:
    o = ir.ospf
    m = re.match(r"area\s+(\S+)$", t)
    if m:
        ctx["area"] = area_dotted(m.group(1)); _add(o.areas, ctx["area"]); return OK
    m = re.match(rf"network\s+({IPV4})\s+({IPV4})", t)
    if m and ctx.get("area"):
        p = wc_to_plen(m.group(2))
        _add(o.networks, (net_of(m.group(1), p), p, ctx["area"])); return OK
    if t == "silent-interface all":
        o.passive_default = True; return OK
    m = re.match(r"(undo\s+)?silent-interface\s+(.+)", t)
    if m:
        i = ir.iface(m.group(2))
        if i is None:
            return ("unsupported", "인터페이스를 해석할 수 없음")
        i.ospf_passive = not m.group(1); return OK
    m = re.match(r"import-route\s+(direct|static|bgp)\b(.*)", t)
    if m:
        _add(o.redistribute, _redis(m.group(1)))
        return ("converted", "route-policy 조건은 미반영") if "route-policy" in m.group(2) else OK
    m = re.match(r"default-route-advertise(.*)", t)
    if m:
        o.default_originate, o.default_always = True, "always" in m.group(1); return OK
    if t in ("quit",) or t.startswith("description"):
        return ("ignored", "")
    return ("unsupported", "OSPF 세부 옵션 규칙 없음")


def huawei_bgp_child(ir, t: str) -> tuple[str, str]:
    b = ir.bgp
    m = re.match(rf"router-id\s+({IPV4})", t)
    if m:
        b.rid = m.group(1); return OK
    m = re.match(rf"peer\s+({IPV4})\s+(.+)", t)
    if m:
        n, rest = b.nbr(m.group(1)), m.group(2)
        for pat, fn in (
            (r"as-number\s+(\S+)", lambda mm: setattr(n, "remote_as", mm.group(1))),
            (r"description\s+(.+)", lambda mm: setattr(n, "description", mm.group(1))),
            (r"connect-interface\s+(\S+)", lambda mm: setattr(n, "update_source", ir.iface(mm.group(1)))),
            (r"ebgp-max-hop(?:\s+(\d+))?", lambda mm: setattr(n, "multihop", int(mm.group(1) or 255))),
            (r"password\s+", lambda mm: setattr(n, "password", True)),
            (r"next-hop-local", lambda mm: setattr(n, "nhs", True)),
            (r"enable$", lambda mm: None),
        ):
            mm = re.match(pat, rest)
            if mm:
                fn(mm)
                return ("converted", "BGP 인증키는 재설정 필요") if pat.startswith("password") else OK
        return ("unsupported", "BGP 이웃 정책(route-policy·group 등) 규칙 없음")
    m = re.match(rf"network\s+({IPV4})(?:\s+({IPV4}|\d+))?", t)
    if m:
        p = m.group(2)
        plen = classful(m.group(1)) if not p else int(p) if p.isdigit() else mask_to_plen(p)
        _add(b.networks, (m.group(1), plen)); return OK
    m = re.match(r"import-route\s+(direct|static|ospf)\b(.*)", t)
    if m:
        _add(b.redistribute, _redis(m.group(1)))
        return ("converted", "route-policy 조건은 미반영") if "route-policy" in m.group(2) else OK
    if re.match(r"(ipv4-family unicast|undo synchronization|quit|#)$", t):
        return ("ignored", "")
    m = re.match(r"ipv\S+-family\s+(.+)", t)
    if m:
        return ("unsupported", "IPv4 유니캐스트 외 address-family 미지원")
    return ("unsupported", "BGP 세부 옵션 규칙 없음")


# ─────────────────────────── 파서: Junos (set) ───────────────────────────


def junos_line(ir, s: str, st: dict, ref) -> tuple[str, str] | None:
    """Junos set 한 줄. 해당 없으면 None. 그룹·정책은 st 에 모았다가 junos_finish 에서 해석."""
    m = re.match(rf"routing-options router-id\s+({IPV4})", s)
    if m:
        st["rid"] = m.group(1); return OK
    m = re.match(r"routing-options autonomous-system\s+(\S+)", s)
    if m:
        st["asn"] = m.group(1); return OK

    m = re.match(r"protocols ospf area\s+(\S+)\s+interface\s+(\S+)(?:\s+(.*))?$", s)
    if m:
        if m.group(2) == "all":
            return ("unsupported", "'interface all' 은 대상 인터페이스를 지정해 수동 변환")
        if ir.ospf is None:
            ir.ospf = Ospf()
        i = ref(m.group(2))
        if i is None:
            return ("unsupported", f"인터페이스 해석 불가: {m.group(2)}")
        i.ospf_area = area_dotted(m.group(1))
        rest = (m.group(3) or "").strip()
        if not rest:
            return OK
        if rest == "passive":
            i.ospf_passive = True; return OK
        mm = re.match(r"metric\s+(\d+)", rest)
        if mm:
            i.ospf_cost = int(mm.group(1)); return OK
        if rest == "interface-type p2p":
            i.ospf_p2p = True; return OK
        return ("unsupported", "OSPF 인터페이스 세부 옵션 규칙 없음")
    m = re.match(r"protocols ospf export\s+(\S+)", s)
    if m:
        if ir.ospf is None:
            ir.ospf = Ospf()
        st["ospf_export"].append(m.group(1)); return OK
    if s.startswith("protocols ospf"):
        return ("unsupported", "OSPF 세부 옵션 규칙 없음")

    m = re.match(r"protocols bgp group\s+(\S+)\s+(.*)", s)
    if m:
        g = st["groups"].setdefault(m.group(1), {"type": None, "peer_as": None, "local": None, "multihop": None,
                                                 "auth": False, "export": [], "nbrs": {}})
        rest = m.group(2)
        mm = re.match(rf"neighbor\s+({IPV4})(?:\s+(.*))?$", rest)
        if mm:
            n = g["nbrs"].setdefault(mm.group(1), {"peer_as": None, "desc": None, "local": None,
                                                   "multihop": None, "auth": False, "export": []})
            return _junos_bgp_attr(n, (mm.group(2) or "").strip())
        mm = re.match(r"type\s+(internal|external)", rest)
        if mm:
            g["type"] = mm.group(1); return OK
        return _junos_bgp_attr(g, rest)
    if s.startswith("protocols bgp"):
        return ("unsupported", "BGP 세부 옵션 규칙 없음")

    m = re.match(r"policy-options policy-statement\s+(\S+)\s+(?:term\s+(\S+)\s+)?(from|then)\s+(.+)", s)
    if m:
        term = st["policies"].setdefault(m.group(1), {}).setdefault(m.group(2) or "", {"protocols": [], "filters": [], "nhs": False, "accept": False})
        what, rest = m.group(3), m.group(4).strip()
        if what == "from":
            mm = re.match(r"protocol\s+(\S+)", rest)
            if mm:
                term["protocols"].append(mm.group(1)); return OK
            mm = re.match(rf"route-filter\s+({IPV4})/(\d+)", rest)
            if mm:
                term["filters"].append((mm.group(1), int(mm.group(2)))); return OK
            return ("unsupported", "정책 조건(prefix-list·community 등) 규칙 없음")
        if rest == "accept":
            term["accept"] = True; return OK
        if rest == "next-hop self":
            term["nhs"] = True; return OK
        if rest == "reject":
            return ("ignored", "거부 term — 기본 동작과 같음")
        return ("unsupported", "정책 동작 규칙 없음")
    return None


def _junos_bgp_attr(obj: dict, rest: str) -> tuple[str, str]:
    if not rest:
        return OK
    for pat, key, conv in (
        (r"peer-as\s+(\S+)", "peer_as", str),
        (rf"local-address\s+({IPV4})", "local", str),
        (r"multihop(?:\s+ttl\s+(\d+))?", "multihop", lambda v: int(v or 255)),
        (r'description\s+"?(.*?)"?$', "desc", str),
    ):
        mm = re.match(pat, rest)
        if mm:
            obj[key] = conv(mm.group(1)); return OK
    if re.match(r"authentication-key", rest):
        obj["auth"] = True
        return ("converted", "BGP 인증키는 재설정 필요")
    mm = re.match(r"export\s+\[?\s*([^\]]+?)\s*\]?$", rest)
    if mm:
        obj["export"] += mm.group(1).split(); return OK
    return ("unsupported", "BGP 그룹/이웃 옵션 규칙 없음")


def junos_finish(ir, st: dict) -> None:
    pol = st["policies"]

    def terms(names):
        for p in names:
            if p not in pol:
                ir.notes.append(f"정의되지 않은 정책 '{p}'")
            yield from pol.get(p, {}).values()

    if ir.ospf is not None:
        ir.ospf.rid = st.get("rid")
        for t in terms(st["ospf_export"]):
            if not t["accept"]:
                continue
            if ("0.0.0.0", 0) in t["filters"]:
                ir.ospf.default_originate = True
            elif t["filters"]:
                ir.notes.append("OSPF export 의 경로 필터는 전체 재분배로 단순화됨")
            for p in t["protocols"]:
                r = _redis(p)
                if r and r != "ospf":
                    _add(ir.ospf.redistribute, r)

    if st.get("asn") or st["groups"]:
        if not st.get("asn"):
            ir.notes.append("routing-options autonomous-system 이 없어 AS 번호를 확인해야 함")
        ir.bgp = Bgp(st.get("asn") or "<AS번호>", rid=st.get("rid"))
        for g in st["groups"].values():
            for ip, nd in g["nbrs"].items():
                n = ir.bgp.nbr(ip)
                n.remote_as = nd["peer_as"] or g["peer_as"] or (ir.bgp.asn if g["type"] == "internal" else None)
                n.description = nd["desc"] or g.get("desc")
                n.multihop = nd["multihop"] or g["multihop"]
                n.password = nd["auth"] or g["auth"]
                local = nd["local"] or g["local"]
                if local:
                    n.update_source = next((i for i in ir.ifaces if any(a == local for a, _ in i.ipv4)), None)
                    if n.update_source is None:
                        ir.notes.append(f"BGP local-address {local} 를 가진 인터페이스가 없음")
                for t in terms(nd["export"] or g["export"]):
                    if t["nhs"]:
                        n.nhs = True
                    if not t["accept"]:
                        continue
                    for f in t["filters"]:
                        _add(ir.bgp.networks, f)
                    if not t["filters"]:
                        for p in t["protocols"]:
                            r = _redis(p)
                            if r and r != "bgp":
                                _add(ir.bgp.redistribute, r)


# ─────────────────────────────── 생성 ───────────────────────────────

NETWORK_STYLE = {"cisco_ios", "arista_eos", "huawei_vrp"}


def ospf_members(ir) -> list:
    """OSPF 소속 인터페이스 [(iface, area)] — 명시 설정 우선, 다음은 network 문 대조."""
    out = []
    for i in ir.ifaces:
        if i.kind == "mgmt" or i.lag_id:
            continue
        area = i.ospf_area
        if not area and i.ipv4:
            for net, plen, a in ir.ospf.networks:
                n = ipaddress.IPv4Network(f"{net}/{plen}")
                if any(ipaddress.IPv4Address(ip) in n for ip, _ in i.ipv4):
                    area = a
                    break
        if area:
            out.append((i, area))
    return out


def _network_list(ir, members) -> list[tuple[str, int, str]]:
    nets = list(ir.ospf.networks)
    for i, area in members:
        for ip, p in i.ipv4:
            addr = ipaddress.IPv4Address(ip)
            if not any(addr in ipaddress.IPv4Network(f"{n}/{pl}") for n, pl, _ in nets):
                nets.append((net_of(ip, p), p, area))
    return nets


def _passive(ir, i) -> bool:
    return i.ospf_passive if i.ospf_passive is not None else ir.ospf.passive_default


def _junos_unit(i) -> str:
    return i.target if "." in i.target else f"{i.target}.0"


def iface_lines(ir, i, target: str) -> list[str]:
    """인터페이스 블록 안에 넣을 OSPF 명령."""
    if ir.ospf is None or target == "juniper_junos":
        return []
    member = next((a for m, a in ospf_members(ir) if m is i), None)
    ind = "    " if target == "aruba_cx" else " "
    L = []
    if target == "cisco_nxos" and member:
        L.append(f"{ind}ip router ospf {ir.ospf.pid} area {member}")
        if _passive(ir, i):
            L.append(f"{ind}ip ospf passive-interface")
    if target == "aruba_cx" and member:
        L.append(f"{ind}ip ospf {ir.ospf.pid} area {member}")
        if _passive(ir, i):
            L.append(f"{ind}ip ospf passive")
    if i.ospf_cost:
        L.append(f"{ind}ospf cost {i.ospf_cost}" if target == "huawei_vrp" else f"{ind}ip ospf cost {i.ospf_cost}")
    if i.ospf_p2p:
        L.append(f"{ind}ospf network-type p2p" if target == "huawei_vrp" else f"{ind}ip ospf network point-to-point")
    return L


def nx_features(ir) -> list[str]:
    L = []
    if ir.ospf:
        L.append("feature ospf")
    if ir.bgp:
        L.append("feature bgp")
    if (ir.ospf and ir.ospf.redistribute) or (ir.bgp and ir.bgp.redistribute):
        L += [f"route-map {NX_RMAP} permit 10", "!"]
    return L


def gen_routing(ir, target: str) -> list[str]:
    L = []
    if ir.ospf:
        L += _gen_ospf(ir, target)
    if ir.bgp:
        L += _gen_bgp(ir, target)
    return L


def _redis_name(kind: str, target: str, ir, into: str) -> str:
    pid = ir.ospf.pid if ir.ospf else 1
    asn = ir.bgp.asn if ir.bgp else "<AS번호>"
    if target == "huawei_vrp":
        return {"connected": "import-route direct", "static": "import-route static",
                "ospf": f"import-route ospf {pid}", "bgp": "import-route bgp"}[kind]
    if target == "cisco_nxos":
        word = {"connected": "direct", "static": "static", "ospf": f"ospf {pid}", "bgp": f"bgp {asn}"}[kind]
        return f"redistribute {word} route-map {NX_RMAP}"
    if target == "cisco_ios":
        word = {"connected": "connected", "static": "static", "ospf": f"ospf {pid}", "bgp": f"bgp {asn}"}[kind]
        return f"redistribute {word}" + (" subnets" if into == "ospf" else "")
    return f"redistribute {kind}"


def _gen_ospf(ir, target: str) -> list[str]:
    o, L = ir.ospf, []
    members = ospf_members(ir)
    areas = sorted({a for _, a in members} | {a for *_, a in o.networks} | set(o.areas), key=lambda a: int(ipaddress.IPv4Address(a)))

    if target == "juniper_junos":
        if o.rid:
            L.append(f"set routing-options router-id {o.rid}")
        for i, a in members:
            name = _junos_unit(i)
            P = f"set protocols ospf area {a} interface {name}"
            L.append(P)
            if _passive(ir, i):
                L.append(f"{P} passive")
            if i.ospf_cost:
                L.append(f"{P} metric {i.ospf_cost}")
            if i.ospf_p2p:
                L.append(f"{P} interface-type p2p")
        pol = "set policy-options policy-statement SCN-OSPF-EXPORT"
        if o.default_originate:
            L += [f"{pol} term DEFAULT from route-filter 0.0.0.0/0 exact", f"{pol} term DEFAULT then accept"]
        for r in o.redistribute:
            proto = {"connected": "direct", "static": "static", "bgp": "bgp"}[r]
            L += [f"{pol} term {r.upper()} from protocol {proto}", f"{pol} term {r.upper()} then accept"]
        if o.default_originate or o.redistribute:
            L.append("set protocols ospf export SCN-OSPF-EXPORT")
        return L

    if target == "huawei_vrp":
        L.append(f"ospf {o.pid}" + (f" router-id {o.rid}" if o.rid else ""))
        if o.passive_default:
            L.append(" silent-interface all")
            L += [f" undo silent-interface {i.target}" for i, _ in members if i.ospf_passive is False]
        else:
            L += [f" silent-interface {i.target}" for i in ir.ifaces if i.ospf_passive]
        if o.default_originate:
            L.append(" default-route-advertise" + (" always" if o.default_always else ""))
        L += [f" {_redis_name(r, target, ir, 'ospf')}" for r in o.redistribute]
        nets = _network_list(ir, members)
        for a in areas:
            L.append(f" area {a}")
            L += [f"  network {n} {plen_to_wc(p)}" for n, p, na in nets if na == a]
        L.append("#")
        return L

    ind = {"cisco_nxos": "  ", "aruba_cx": "    "}.get(target, " ")
    L.append(f"router ospf {o.pid}")
    if o.rid:
        L.append(f"{ind}router-id {o.rid}")
    if target in ("cisco_ios", "arista_eos"):
        if o.passive_default:
            L.append(f"{ind}passive-interface default")
            L += [f"{ind}no passive-interface {i.target}" for i, _ in members if i.ospf_passive is False]
        else:
            L += [f"{ind}passive-interface {i.target}" for i in ir.ifaces if i.ospf_passive]
        for n, p, a in _network_list(ir, members):
            if target == "cisco_ios":
                L.append(f"{ind}network {n} {plen_to_wc(p)} area {area_short(a)}")
            else:
                L.append(f"{ind}network {n}/{p} area {a}")
    L += [f"{ind}{_redis_name(r, target, ir, 'ospf')}" for r in o.redistribute]
    if o.default_originate:
        L.append(f"{ind}default-information originate" + (" always" if o.default_always else ""))
    if target == "aruba_cx":
        L += [f"{ind}area {a}" for a in areas]
    L.append("!")
    return L


def _gen_bgp(ir, target: str) -> list[str]:
    b, L = ir.bgp, []
    src = lambda n: n.update_source.target if n.update_source is not None else None  # noqa: E731

    if target == "juniper_junos":
        L.append(f"set routing-options autonomous-system {b.asn}")
        if b.rid and not (ir.ospf and ir.ospf.rid):
            L.append(f"set routing-options router-id {b.rid}")
        pol = "set policy-options policy-statement SCN-BGP-EXPORT"
        has_export = bool(b.networks or b.redistribute)
        for net, p in b.networks:
            L.append(f"{pol} term NETWORKS from route-filter {net}/{p} exact")
        if b.networks:
            L.append(f"{pol} term NETWORKS then accept")
        for r in b.redistribute:
            proto = {"connected": "direct", "static": "static", "ospf": "ospf"}[r]
            L += [f"{pol} term {r.upper()} from protocol {proto}", f"{pol} term {r.upper()} then accept"]
        if any(n.nhs for n in b.neighbors):
            L.append("set policy-options policy-statement SCN-NHS term NHS then next-hop self")
        made = set()
        for n in b.neighbors:
            internal = n.remote_as == b.asn
            g = "IBGP" if internal else f"EBGP-{n.remote_as or 'UNKNOWN'}"
            G = f"set protocols bgp group {g}"
            if g not in made:
                made.add(g)
                L.append(f"{G} type {'internal' if internal else 'external'}")
                if not internal:
                    L.append(f"{G} peer-as {n.remote_as or '<AS번호>'}")
            N = f"{G} neighbor {n.ip}"
            L.append(N)
            if n.description:
                L.append(f'{N} description "{n.description}"')
            if n.update_source is not None:
                ip = n.update_source.ipv4[0][0] if n.update_source.ipv4 else "<LOCAL_IP>"
                L.append(f"{N} local-address {ip}")
            if n.multihop:
                L.append(f"{N} multihop ttl {n.multihop}")
            if n.password:
                L.append(f'{N} authentication-key "{BGP_PW}"')
            exports = (["SCN-NHS"] if n.nhs else []) + (["SCN-BGP-EXPORT"] if has_export else [])
            if exports:
                L.append(f"{N} export [ {' '.join(exports)} ]" if len(exports) > 1 else f"{N} export {exports[0]}")
        return L

    if target == "huawei_vrp":
        L.append(f"bgp {b.asn}")
        if b.rid:
            L.append(f" router-id {b.rid}")
        for n in b.neighbors:
            L.append(f" peer {n.ip} as-number {n.remote_as or '<AS번호>'}")
            if n.description:
                L.append(f" peer {n.ip} description {n.description}")
            if src(n):
                L.append(f" peer {n.ip} connect-interface {src(n)}")
            if n.multihop:
                L.append(f" peer {n.ip} ebgp-max-hop {n.multihop}")
            if n.password:
                L.append(f" peer {n.ip} password cipher {BGP_PW}")
        L += [" #", " ipv4-family unicast", "  undo synchronization"]
        L += [f"  network {net} {plen_to_mask(p)}" for net, p in b.networks]
        L += [f"  {_redis_name(r, target, ir, 'bgp')}" for r in b.redistribute]
        for n in b.neighbors:
            L.append(f"  peer {n.ip} enable")
            if n.nhs:
                L.append(f"  peer {n.ip} next-hop-local")
        L.append("#")
        return L

    if target == "cisco_nxos":
        L += [f"router bgp {b.asn}"]
        if b.rid:
            L.append(f"  router-id {b.rid}")
        if b.networks or b.redistribute:
            L.append("  address-family ipv4 unicast")
            L += [f"    network {net}/{p}" for net, p in b.networks]
            L += [f"    {_redis_name(r, target, ir, 'bgp')}" for r in b.redistribute]
        for n in b.neighbors:
            L += [f"  neighbor {n.ip}", f"    remote-as {n.remote_as or '<AS번호>'}"]
            if n.description:
                L.append(f"    description {n.description}")
            if src(n):
                L.append(f"    update-source {src(n)}")
            if n.multihop:
                L.append(f"    ebgp-multihop {n.multihop}")
            if n.password:
                L.append(f"    password {BGP_PW}")
            L.append("    address-family ipv4 unicast")
            if n.nhs:
                L.append("      next-hop-self")
        L.append("!")
        return L

    ind = "    " if target == "aruba_cx" else " "
    L.append(f"router bgp {b.asn}")
    if b.rid:
        L.append(f"{ind}{'router-id' if target == 'arista_eos' else 'bgp router-id'} {b.rid}")
    if target == "cisco_ios":
        L.append(f"{ind}bgp log-neighbor-changes")
    for n in b.neighbors:
        P = f"{ind}neighbor {n.ip}"
        L.append(f"{P} remote-as {n.remote_as or '<AS번호>'}")
        if n.description:
            L.append(f"{P} description {n.description}")
        if src(n):
            L.append(f"{P} update-source {src(n)}")
        if n.multihop:
            L.append(f"{P} ebgp-multihop {n.multihop}")
        if n.password:
            L.append(f"{P} password {'plaintext ' if target == 'aruba_cx' else ''}{BGP_PW}")
        if n.nhs and target != "aruba_cx":
            L.append(f"{P} next-hop-self")
    if target == "aruba_cx":
        L.append(f"{ind}address-family ipv4 unicast")
        for n in b.neighbors:
            L.append(f"{ind}    neighbor {n.ip} activate")
            if n.nhs:
                L.append(f"{ind}    neighbor {n.ip} next-hop-self")
        L += [f"{ind}    network {net}/{p}" for net, p in b.networks]
        L += [f"{ind}    {_redis_name(r, target, ir, 'bgp')}" for r in b.redistribute]
        L.append(f"{ind}exit-address-family")
    else:
        for net, p in b.networks:
            L.append(f"{ind}network {net} mask {plen_to_mask(p)}" if target == "cisco_ios" else f"{ind}network {net}/{p}")
        L += [f"{ind}{_redis_name(r, target, ir, 'bgp')}" for r in b.redistribute]
    L.append("!")
    return L


def routing_warnings(ir, target: str) -> list[str]:
    W = []
    if ir.ospf:
        members = ospf_members(ir)
        if target not in NETWORK_STYLE:
            for net, p, a in ir.ospf.networks:
                n = ipaddress.IPv4Network(f"{net}/{p}")
                if not any(any(ipaddress.IPv4Address(ip) in n for ip, _ in i.ipv4) for i, _ in members):
                    W.append(f"OSPF network {net}/{p} (area {a}) 에 해당하는 인터페이스가 없어 변환되지 않음")
        if not members and not ir.ospf.networks:
            W.append("OSPF 프로세스는 있으나 활성화된 인터페이스가 없음")
        if target == "juniper_junos" and ir.ospf.default_always:
            W.append("Junos 는 'default-information originate always' 와 같은 옵션이 없음 — 기본 경로(0/0)가 있어야 광고됨")
        if target == "cisco_nxos" and ir.ospf.redistribute:
            W.append(f"NX-OS 재분배는 route-map 이 필수라 '{NX_RMAP}' (전체 허용) 을 생성함")
    if ir.bgp:
        if any(n.password for n in ir.bgp.neighbors):
            W.append(f"BGP 인증키는 벤더 간 암호화 형식이 달라 {BGP_PW} 를 실제 키로 교체")
        if any(n.remote_as is None for n in ir.bgp.neighbors):
            W.append("remote-as 를 알 수 없는 BGP 이웃이 있음 — <AS번호> 확인")
        if target == "juniper_junos" and ir.bgp.networks:
            W.append("Junos 는 network 문 대신 export 정책(route-filter exact)으로 광고 — 해당 경로가 라우팅 테이블에 있어야 함")
        if target == "cisco_nxos" and ir.bgp.redistribute and not (ir.ospf and ir.ospf.redistribute):
            W.append(f"NX-OS 재분배는 route-map 이 필수라 '{NX_RMAP}' (전체 허용) 을 생성함")
    return W
