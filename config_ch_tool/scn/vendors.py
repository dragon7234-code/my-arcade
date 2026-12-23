"""벤더(제조사/OS) 메타데이터: 표시명, 주석 문자, 공식 문서·커뮤니티 링크."""

VENDORS = {
    "cisco_ios": {
        "label": "Cisco IOS / IOS-XE",
        "comment": "!",
        "refs": [
            ("Cisco 공식 지원·매뉴얼", "https://www.cisco.com/c/en/us/support/index.html"),
            ("Cisco Community Q&A", "https://community.cisco.com/"),
        ],
    },
    "cisco_nxos": {
        "label": "Cisco NX-OS",
        "comment": "!",
        "refs": [
            ("Nexus 설정 가이드", "https://www.cisco.com/c/en/us/support/switches/nexus-9000-series-switches/series.html"),
            ("Cisco Community Q&A", "https://community.cisco.com/"),
        ],
    },
    "arista_eos": {
        "label": "Arista EOS",
        "comment": "!",
        "refs": [
            ("EOS User Manual", "https://www.arista.com/en/um-eos"),
            ("Arista 지원", "https://www.arista.com/en/support"),
        ],
    },
    "juniper_junos": {
        "label": "Juniper Junos (set)",
        "comment": "#",
        "refs": [
            ("Juniper TechLibrary", "https://www.juniper.net/documentation/"),
            ("Juniper Elevate Community", "https://community.juniper.net/"),
        ],
    },
    "huawei_vrp": {
        "label": "Huawei VRP",
        "comment": "#",
        "refs": [
            ("Huawei Enterprise 지원", "https://support.huawei.com/enterprise/"),
            ("Huawei Enterprise Forum", "https://forum.huawei.com/enterprise/"),
        ],
    },
    "aruba_cx": {
        "label": "HPE Aruba AOS-CX",
        "comment": "!",
        "refs": [
            ("HPE Aruba Networking 문서", "https://arubanetworking.hpe.com/techdocs/"),
            ("HPE Support Center", "https://support.hpe.com/"),
        ],
    },
}

# 벤더 공통 참고 커뮤니티 (블로그·소셜 Q&A)
COMMON_REFS = [
    ("Network Engineering Stack Exchange", "https://networkengineering.stackexchange.com/"),
    ("Reddit r/networking", "https://www.reddit.com/r/networking/"),
]


def vendor_list():
    return [{"id": k, "label": v["label"]} for k, v in VENDORS.items()]


def refs_for(vendor_id):
    v = VENDORS.get(vendor_id)
    items = list(v["refs"]) if v else []
    items += COMMON_REFS
    return [{"title": t, "url": u} for t, u in items]
