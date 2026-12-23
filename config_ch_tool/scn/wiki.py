"""NW Wiki — 벤더별 Q&A 내장 지식베이스 (공식 매뉴얼의 대표 설정 예시를 정리).

AI 모드가 꺼져 있을 때도 키워드 매칭으로 즉시 답변하며, 답변에는 CoD(Chain-of-Draft) 형식의
짧은 추론 단계와 참고 링크가 함께 제공된다.
"""
from __future__ import annotations

import re

from .vendors import VENDORS, refs_for

V = ("cisco_ios", "cisco_nxos", "arista_eos", "juniper_junos", "huawei_vrp", "aruba_cx")

KB = [
    {
        "topic": "VLAN 생성",
        "keys": ["vlan 생성", "vlan 만들", "vlan추가", "vlan 추가", "create vlan", "~vlan"],
        "cmd": {
            "cisco_ios": "vlan 10\n name USER",
            "cisco_nxos": "vlan 10\n name USER",
            "arista_eos": "vlan 10\n name USER",
            "juniper_junos": "set vlans USER vlan-id 10",
            "huawei_vrp": "vlan batch 10\nvlan 10\n name USER",
            "aruba_cx": "vlan 10\n    name USER",
        },
        "tip": "VLAN 이름을 표준화해 두면 이름으로 참조하는 Junos 등으로 옮길 때 편합니다.",
    },
    {
        "topic": "Access 포트 설정",
        "keys": ["access", "액세스", "엑세스", "포트 vlan 할당", "access port"],
        "cmd": {
            "cisco_ios": "interface GigabitEthernet1/0/1\n switchport mode access\n switchport access vlan 10",
            "cisco_nxos": "interface Ethernet1/1\n switchport\n switchport mode access\n switchport access vlan 10",
            "arista_eos": "interface Ethernet1\n switchport mode access\n switchport access vlan 10",
            "juniper_junos": "set interfaces ge-0/0/0 unit 0 family ethernet-switching interface-mode access\nset interfaces ge-0/0/0 unit 0 family ethernet-switching vlan members USER",
            "huawei_vrp": "interface GigabitEthernet0/0/1\n port link-type access\n port default vlan 10",
            "aruba_cx": "interface 1/1/1\n no shutdown\n no routing\n vlan access 10",
        },
        "tip": "NX-OS·AOS-CX 는 포트 기본값이 L3 일 수 있어 switchport / no routing 을 명시합니다.",
    },
    {
        "topic": "Trunk 포트 설정",
        "keys": ["trunk", "트렁크", "태그", "tagged", "native"],
        "cmd": {
            "cisco_ios": "interface GigabitEthernet1/0/48\n switchport trunk encapsulation dot1q   ! 구형 모델만\n switchport mode trunk\n switchport trunk allowed vlan 10,20\n switchport trunk native vlan 99",
            "cisco_nxos": "interface Ethernet1/48\n switchport\n switchport mode trunk\n switchport trunk allowed vlan 10,20\n switchport trunk native vlan 99",
            "arista_eos": "interface Ethernet48\n switchport mode trunk\n switchport trunk allowed vlan 10,20\n switchport trunk native vlan 99",
            "juniper_junos": "set interfaces xe-0/0/0 unit 0 family ethernet-switching interface-mode trunk\nset interfaces xe-0/0/0 unit 0 family ethernet-switching vlan members [ USER SERVER ]\nset interfaces xe-0/0/0 native-vlan-id 99",
            "huawei_vrp": "interface GigabitEthernet0/0/24\n port link-type trunk\n port trunk allow-pass vlan 10 20\n port trunk pvid vlan 99",
            "aruba_cx": "interface 1/1/48\n no routing\n vlan trunk native 99\n vlan trunk allowed 10,20",
        },
        "tip": "Huawei 트렁크는 기본으로 VLAN 1 만 허용하므로 allow-pass 를 반드시 지정하세요.",
    },
    {
        "topic": "LACP 링크 집선 (Port-channel / LAG)",
        "keys": ["lacp", "port-channel", "포트채널", "lag", "eth-trunk", "본딩", "집선", "etherchannel", "ae0"],
        "cmd": {
            "cisco_ios": "interface range TenGigabitEthernet1/1/1 - 2\n channel-group 1 mode active\ninterface Port-channel1\n switchport mode trunk",
            "cisco_nxos": "feature lacp\ninterface Ethernet1/49-50\n channel-group 1 mode active\ninterface port-channel1\n switchport\n switchport mode trunk",
            "arista_eos": "interface Ethernet49-50\n channel-group 1 mode active\ninterface Port-Channel1\n switchport mode trunk",
            "juniper_junos": "set chassis aggregated-devices ethernet device-count 1\nset interfaces xe-0/0/0 ether-options 802.3ad ae0\nset interfaces xe-0/0/1 ether-options 802.3ad ae0\nset interfaces ae0 aggregated-ether-options lacp active",
            "huawei_vrp": "interface Eth-Trunk1\n mode lacp   ! 구형: mode lacp-static\ninterface XGigabitEthernet0/0/1\n eth-trunk 1\ninterface XGigabitEthernet0/0/2\n eth-trunk 1",
            "aruba_cx": "interface lag 1\n no shutdown\n lacp mode active\ninterface 1/1/49\n no shutdown\n lag 1",
        },
        "tip": "양쪽 장비의 LACP 모드(active/passive)와 멤버 속도가 같아야 합니다.",
    },
    {
        "topic": "SVI / 인터페이스 IP 설정",
        "keys": ["svi", "vlanif", "irb", "인터페이스 ip", "ip 설정", "ip address", "게이트웨이 ip", "l3"],
        "cmd": {
            "cisco_ios": "ip routing\ninterface Vlan10\n ip address 192.168.10.1 255.255.255.0\n no shutdown",
            "cisco_nxos": "feature interface-vlan\ninterface Vlan10\n ip address 192.168.10.1/24\n no shutdown",
            "arista_eos": "ip routing\ninterface Vlan10\n ip address 192.168.10.1/24",
            "juniper_junos": "set interfaces irb unit 10 family inet address 192.168.10.1/24\nset vlans USER l3-interface irb.10",
            "huawei_vrp": "interface Vlanif10\n ip address 192.168.10.1 255.255.255.0",
            "aruba_cx": "interface vlan 10\n ip address 192.168.10.1/24",
        },
        "tip": "Cisco/Arista 는 'ip routing' 이 없으면 SVI 간 라우팅이 되지 않습니다.",
    },
    {
        "topic": "정적 경로 / 기본 게이트웨이",
        "keys": ["static", "정적", "스태틱", "default route", "기본 경로", "디폴트", "게이트웨이", "route"],
        "cmd": {
            "cisco_ios": "ip route 0.0.0.0 0.0.0.0 192.168.1.254",
            "cisco_nxos": "ip route 0.0.0.0/0 192.168.1.254",
            "arista_eos": "ip route 0.0.0.0/0 192.168.1.254",
            "juniper_junos": "set routing-options static route 0.0.0.0/0 next-hop 192.168.1.254",
            "huawei_vrp": "ip route-static 0.0.0.0 0.0.0.0 192.168.1.254",
            "aruba_cx": "ip route 0.0.0.0/0 192.168.1.254",
        },
        "tip": "L2 전용 스위치(Cisco)는 'ip default-gateway' 를 사용합니다.",
    },
    {
        "topic": "OSPF 기본 설정",
        "keys": ["ospf"],
        "cmd": {
            "cisco_ios": "router ospf 1\n router-id 1.1.1.1\n network 10.0.0.0 0.0.0.255 area 0",
            "cisco_nxos": "feature ospf\nrouter ospf 1\n router-id 1.1.1.1\ninterface Vlan10\n ip router ospf 1 area 0.0.0.0",
            "arista_eos": "router ospf 1\n router-id 1.1.1.1\n network 10.0.0.0/24 area 0.0.0.0",
            "juniper_junos": "set routing-options router-id 1.1.1.1\nset protocols ospf area 0.0.0.0 interface irb.10",
            "huawei_vrp": "ospf 1 router-id 1.1.1.1\n area 0.0.0.0\n  network 10.0.0.0 0.0.0.255",
            "aruba_cx": "router ospf 1\n router-id 1.1.1.1\n area 0.0.0.0\ninterface vlan 10\n ip ospf 1 area 0.0.0.0",
        },
        "tip": "Junos·NX-OS·AOS-CX 는 network 문 대신 인터페이스 단위로 OSPF 를 활성화합니다.",
    },
    {
        "topic": "BGP 기본 설정",
        "keys": ["bgp", "ebgp", "ibgp", "neighbor", "peer"],
        "cmd": {
            "cisco_ios": "router bgp 65001\n bgp router-id 1.1.1.1\n neighbor 10.0.0.2 remote-as 65002\n network 192.168.10.0 mask 255.255.255.0",
            "cisco_nxos": "feature bgp\nrouter bgp 65001\n router-id 1.1.1.1\n address-family ipv4 unicast\n  network 192.168.10.0/24\n neighbor 10.0.0.2\n  remote-as 65002\n  address-family ipv4 unicast",
            "arista_eos": "router bgp 65001\n router-id 1.1.1.1\n neighbor 10.0.0.2 remote-as 65002\n network 192.168.10.0/24",
            "juniper_junos": "set routing-options autonomous-system 65001\nset protocols bgp group EBGP type external\nset protocols bgp group EBGP peer-as 65002\nset protocols bgp group EBGP neighbor 10.0.0.2\n# 경로 광고는 policy-statement 를 만들어 export 로 적용",
            "huawei_vrp": "bgp 65001\n router-id 1.1.1.1\n peer 10.0.0.2 as-number 65002\n ipv4-family unicast\n  network 192.168.10.0 255.255.255.0",
            "aruba_cx": "router bgp 65001\n bgp router-id 1.1.1.1\n neighbor 10.0.0.2 remote-as 65002\n address-family ipv4 unicast\n  neighbor 10.0.0.2 activate\n  network 192.168.10.0/24",
        },
        "tip": "Junos 는 기본적으로 BGP 경로를 광고하지 않으므로 export 정책이 필요합니다.",
    },
    {
        "topic": "SSH 원격 접속",
        "keys": ["ssh", "원격", "telnet", "텔넷", "vty", "접속 계정", "계정", "사용자"],
        "cmd": {
            "cisco_ios": "ip domain-name corp.local\ncrypto key generate rsa modulus 2048\nip ssh version 2\nusername admin privilege 15 secret <PW>\nline vty 0 15\n login local\n transport input ssh",
            "cisco_nxos": "feature ssh\nusername admin password <PW> role network-admin",
            "arista_eos": "username admin privilege 15 role network-admin secret <PW>\nmanagement ssh\n no shutdown",
            "juniper_junos": "set system services ssh\nset system login user admin class super-user authentication plain-text-password",
            "huawei_vrp": "stelnet server enable\nrsa local-key-pair create\naaa\n local-user admin password irreversible-cipher <PW>\n local-user admin service-type ssh\n local-user admin privilege level 15\nuser-interface vty 0 4\n authentication-mode aaa\n protocol inbound ssh\nssh user admin authentication-type password\nssh user admin service-type stelnet",
            "aruba_cx": "user admin group administrators password plaintext <PW>\nssh server vrf mgmt",
        },
        "tip": "비밀번호 해시는 벤더 간 호환되지 않으므로 교체 시 반드시 재설정하세요.",
    },
    {
        "topic": "NTP 시간 동기화",
        "keys": ["ntp", "시간", "time", "clock"],
        "cmd": {
            "cisco_ios": "ntp server 10.0.0.1",
            "cisco_nxos": "ntp server 10.0.0.1 use-vrf management",
            "arista_eos": "ntp server 10.0.0.1",
            "juniper_junos": "set system ntp server 10.0.0.1",
            "huawei_vrp": "ntp-service unicast-server 10.0.0.1",
            "aruba_cx": "ntp server 10.0.0.1 iburst\nntp enable",
        },
        "tip": "관리망이 별도 VRF 이면 VRF 지정 옵션(use-vrf, vrf mgmt)을 확인하세요.",
    },
    {
        "topic": "SNMP 설정",
        "keys": ["snmp", "community", "커뮤니티", "모니터링", "nms"],
        "cmd": {
            "cisco_ios": "snmp-server community <STR> RO\nsnmp-server location IDC-1F",
            "cisco_nxos": "snmp-server community <STR> group network-operator",
            "arista_eos": "snmp-server community <STR> ro",
            "juniper_junos": "set snmp community <STR> authorization read-only",
            "huawei_vrp": "snmp-agent\nsnmp-agent sys-info version v2c\nsnmp-agent community read cipher <STR>",
            "aruba_cx": "snmp-server vrf default\nsnmp-server community <STR>",
        },
        "tip": "가능하면 SNMPv3 와 접근 ACL 을 함께 적용하세요.",
    },
    {
        "topic": "Syslog 서버",
        "keys": ["syslog", "로그", "logging", "log"],
        "cmd": {
            "cisco_ios": "logging host 10.0.0.5",
            "cisco_nxos": "logging server 10.0.0.5 6 use-vrf management",
            "arista_eos": "logging host 10.0.0.5",
            "juniper_junos": "set system syslog host 10.0.0.5 any notice",
            "huawei_vrp": "info-center loghost 10.0.0.5",
            "aruba_cx": "logging 10.0.0.5",
        },
        "tip": "로그 시각이 맞도록 NTP 를 먼저 설정하세요.",
    },
    {
        "topic": "STP (Spanning Tree) / Edge 포트",
        "keys": ["stp", "spanning", "스패닝", "portfast", "edge", "루프", "rstp", "mstp"],
        "cmd": {
            "cisco_ios": "spanning-tree mode rapid-pvst\nspanning-tree vlan 1-4094 priority 4096\ninterface GigabitEthernet1/0/1\n spanning-tree portfast",
            "cisco_nxos": "spanning-tree mode rapid-pvst\ninterface Ethernet1/1\n spanning-tree port type edge",
            "arista_eos": "spanning-tree mode rapid-pvst   ! EOS 기본은 mstp\ninterface Ethernet1\n spanning-tree portfast",
            "juniper_junos": "set protocols rstp bridge-priority 4k\nset protocols rstp interface ge-0/0/0 edge",
            "huawei_vrp": "stp mode rstp\nstp priority 4096\ninterface GigabitEthernet0/0/1\n stp edged-port enable",
            "aruba_cx": "spanning-tree\nspanning-tree mode rpvst   ! 기본은 mstp\ninterface 1/1/1\n spanning-tree port-type admin-edge",
        },
        "tip": "이기종 혼재 구간은 PVST+ 와 MSTP 간 호환성을 반드시 확인하세요 (공통 MSTP 권장).",
    },
    {
        "topic": "ACL (접근 제어)",
        "keys": ["acl", "access-list", "필터", "filter", "차단", "허용", "traffic-filter"],
        "cmd": {
            "cisco_ios": "ip access-list extended BLOCK\n deny tcp any host 10.0.0.10 eq 23\n permit ip any any\ninterface Vlan10\n ip access-group BLOCK in",
            "cisco_nxos": "ip access-list BLOCK\n 10 deny tcp any 10.0.0.10/32 eq 23\n 20 permit ip any any\ninterface Vlan10\n ip access-group BLOCK in",
            "arista_eos": "ip access-list BLOCK\n deny tcp any host 10.0.0.10 eq telnet\n permit ip any any\ninterface Vlan10\n ip access-group BLOCK in",
            "juniper_junos": "set firewall family inet filter BLOCK term T1 from destination-address 10.0.0.10/32\nset firewall family inet filter BLOCK term T1 from protocol tcp\nset firewall family inet filter BLOCK term T1 from destination-port 23\nset firewall family inet filter BLOCK term T1 then discard\nset firewall family inet filter BLOCK term ALL then accept\nset interfaces irb unit 10 family inet filter input BLOCK",
            "huawei_vrp": "acl number 3000\n rule 5 deny tcp destination 10.0.0.10 0 destination-port eq 23\n rule 10 permit ip\ninterface Vlanif10\n traffic-filter inbound acl 3000",
            "aruba_cx": "access-list ip BLOCK\n 10 deny tcp any 10.0.0.10 eq 23\n 20 permit any any any\ninterface vlan 10\n apply access-list ip BLOCK in",
        },
        "tip": "모든 벤더는 ACL 끝에 암묵적 deny 가 있으므로 permit 규칙을 마지막에 명시하세요.",
    },
    {
        "topic": "설정 저장",
        "keys": ["저장", "save", "write", "commit", "반영"],
        "cmd": {
            "cisco_ios": "copy running-config startup-config   ! 또는 write memory",
            "cisco_nxos": "copy running-config startup-config",
            "arista_eos": "write memory",
            "juniper_junos": "commit check\ncommit confirmed 5   ! 5분 내 재확인 없으면 자동 롤백\ncommit",
            "huawei_vrp": "save",
            "aruba_cx": "write memory",
        },
        "tip": "Junos 는 commit 전까지 설정이 반영되지 않습니다.",
    },
    {
        "topic": "설정·상태 확인 명령",
        "keys": ["show", "display", "확인", "조회", "상태", "보기"],
        "cmd": {
            "cisco_ios": "show running-config\nshow ip interface brief\nshow vlan brief\nshow interfaces status\nshow etherchannel summary",
            "cisco_nxos": "show running-config\nshow interface brief\nshow vlan brief\nshow port-channel summary",
            "arista_eos": "show running-config\nshow ip interface brief\nshow vlan\nshow interfaces status\nshow port-channel summary",
            "juniper_junos": "show configuration | display set\nshow interfaces terse\nshow vlans\nshow ethernet-switching table\nshow lacp interfaces",
            "huawei_vrp": "display current-configuration\ndisplay ip interface brief\ndisplay vlan\ndisplay interface brief\ndisplay eth-trunk",
            "aruba_cx": "show running-config\nshow interface brief\nshow vlan\nshow lacp aggregates",
        },
        "tip": "교체 전후 같은 확인 명령 결과를 저장해 비교하면 누락 확인이 쉽습니다.",
    },
    {
        "topic": "설정 백업",
        "keys": ["백업", "backup", "tftp", "scp", "복사"],
        "cmd": {
            "cisco_ios": "copy running-config tftp://10.0.0.9/sw01.cfg",
            "cisco_nxos": "copy running-config scp://user@10.0.0.9/sw01.cfg vrf management",
            "arista_eos": "copy running-config scp:user@10.0.0.9/sw01.cfg",
            "juniper_junos": "save /var/tmp/sw01.conf\nfile copy /var/tmp/sw01.conf scp://user@10.0.0.9/",
            "huawei_vrp": "save sw01.cfg\ntftp 10.0.0.9 put sw01.cfg",
            "aruba_cx": "copy running-config tftp://10.0.0.9/sw01.cfg cli",
        },
        "tip": "교체 전에 원본 장비 설정을 반드시 백업해 두세요.",
    },
]


def _score(q: str, entry: dict) -> int:
    s = 0
    for k in entry["keys"]:
        weak = k.startswith("~")          # '~' 로 시작하는 키워드는 약한 가중치
        k = k.lstrip("~")
        if k in q:
            s += 1 if weak else (3 if " " in k else 2)
    return s


def answer(question: str, vendor: str, compare: bool = True) -> dict:
    q = re.sub(r"\s+", " ", question.lower()).strip()
    if vendor not in VENDORS:
        raise ValueError("지원하지 않는 벤더입니다.")
    ranked = sorted(((_score(q, e), e) for e in KB), key=lambda x: -x[0])
    hits = [e for s, e in ranked if s > 0][:2]
    label = VENDORS[vendor]["label"]

    if not hits:
        return {
            "answer": f"'{question}' 에 해당하는 내장 Q&A를 찾지 못했습니다.\n"
                      f"질문에 기능 키워드(예: VLAN, trunk, LACP, OSPF, BGP, SSH, NTP, SNMP, ACL, 저장)를 넣어 다시 물어보시거나, "
                      f"AI 모드를 켜면 {label} 공식 매뉴얼·커뮤니티를 웹 검색해 답변합니다.",
            "reasoning": ["질문 분석: 기능 키워드 미검출", "내장 KB 매칭 실패 → 참고 사이트 안내"],
            "sources": refs_for(vendor),
            "engine": "builtin",
        }

    main = hits[0]
    parts = [f"■ {label} — {main['topic']}", "", main["cmd"][vendor], "", f"※ {main['tip']}"]
    if len(hits) > 1:
        sub = hits[1]
        parts += ["", f"■ 관련 항목 — {sub['topic']}", "", sub["cmd"][vendor]]
    comparison = []
    if compare:
        comparison = [{"vendor": VENDORS[v]["label"], "cmd": main["cmd"][v]} for v in V if v != vendor]
    return {
        "answer": "\n".join(parts),
        "reasoning": [
            f"질문 의도: {main['topic']}",
            f"대상 벤더: {label}",
            f"근거: {label} 공식 설정 가이드의 대표 예시 (내장 KB)",
            f"주의: {main['tip']}",
        ],
        "comparison": comparison,
        "sources": refs_for(vendor),
        "engine": "builtin",
    }
