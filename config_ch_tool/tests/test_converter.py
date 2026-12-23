"""변환 엔진·Wiki 단위 테스트 (python -m unittest)."""
import unittest

from scn import ai, wiki
from scn.converter import GENERATORS, compress_vlans, convert, detect, expand_vlans
from scn.samples import CISCO_IOS, HUAWEI, JUNOS


class DetectTest(unittest.TestCase):
    def test_detect_vendors(self):
        self.assertEqual(detect(CISCO_IOS)["vendor"], "cisco_ios")
        self.assertEqual(detect(JUNOS)["vendor"], "juniper_junos")
        self.assertEqual(detect(HUAWEI)["vendor"], "huawei_vrp")
        self.assertEqual(detect("feature lacp\ninterface Ethernet1/1\n")["vendor"], "cisco_nxos")
        self.assertEqual(detect("interface 1/1/1\n    no routing\n    vlan access 10\n")["vendor"], "aruba_cx")


class UtilTest(unittest.TestCase):
    def test_vlan_ranges(self):
        self.assertEqual(expand_vlans("10,20,30-32"), [10, 20, 30, 31, 32])
        self.assertEqual(expand_vlans("10 20 30 to 32"), [10, 20, 30, 31, 32])
        self.assertEqual(compress_vlans([10, 20, 30, 31, 32]), "10,20,30-32")
        self.assertEqual(compress_vlans([10, 30, 31], " ", " to "), "10 30 to 31")


class ConvertTest(unittest.TestCase):
    def test_all_pairs_run(self):
        for text in (CISCO_IOS, JUNOS, HUAWEI):
            for tgt in GENERATORS:
                r = convert(text, "auto", tgt)
                self.assertTrue(r["output"].strip())
                self.assertGreater(r["stats"]["rate"], 80)

    def test_cisco_to_junos(self):
        out = convert(CISCO_IOS, "auto", "juniper_junos")["output"]
        self.assertIn("set vlans USER vlan-id 10", out)
        self.assertIn("set interfaces ge-0/0/0 unit 0 family ethernet-switching vlan members USER", out)
        self.assertIn("set interfaces xe-0/0/3 ether-options 802.3ad ae0", out)
        self.assertIn("set interfaces ae0 aggregated-ether-options lacp active", out)
        self.assertIn("set interfaces irb unit 10 family inet address 192.168.10.1/24", out)
        self.assertIn("set routing-options static route 172.16.0.0/16 next-hop 192.168.20.254", out)
        self.assertIn("set interfaces ge-0/0/1 disable", out)
        self.assertNotIn("demoRO", out)            # 기본 마스킹

    def test_huawei_to_cisco(self):
        out = convert(HUAWEI, "auto", "cisco_ios")["output"]
        self.assertIn("interface Port-channel1", out)
        self.assertIn(" switchport trunk allowed vlan 10,20,99", out)
        self.assertIn(" channel-group 1 mode active", out)
        self.assertIn("ip route 0.0.0.0 0.0.0.0 10.99.0.1", out)
        self.assertEqual(out.count("interface Port-channel1"), 1)   # LAG 중복 없음

    def test_junos_to_huawei_vlan_names(self):
        out = convert(JUNOS, "auto", "huawei_vrp")["output"]
        self.assertIn("vlan batch 10 20", out)
        self.assertIn(" port trunk allow-pass vlan 10 20", out)
        self.assertIn(" port default vlan 20", out)

    def test_unsupported_reported(self):
        r = convert(CISCO_IOS, "auto", "arista_eos")
        texts = [u["text"].strip() for u in r["unsupported"]]
        self.assertIn("speed 1000", texts)
        self.assertNotIn("router ospf 1", texts)

    def test_mapping_override(self):
        r = convert(CISCO_IOS, "auto", "arista_eos", {"mapping": {"GigabitEthernet1/0/1": "Ethernet48"}})
        self.assertIn("interface Ethernet48", r["output"])

    def test_mask_off(self):
        out = convert(CISCO_IOS, "auto", "arista_eos", {"mask": False})["output"]
        self.assertIn("snmp-server community demoRO ro", out)


class RoutingTest(unittest.TestCase):
    def test_ios_ospf_to_junos_interfaces(self):
        out = convert(CISCO_IOS, "auto", "juniper_junos")["output"]
        self.assertIn("set protocols ospf area 0.0.0.10 interface irb.10", out)
        self.assertIn("set protocols ospf area 0.0.0.10 interface irb.10 passive", out)
        self.assertNotIn("interface irb.99 passive", out)          # no passive-interface Vlan99
        self.assertIn("set protocols ospf area 0.0.0.0 interface irb.99 metric 10", out)
        self.assertIn("set protocols ospf area 0.0.0.0 interface irb.99 interface-type p2p", out)
        self.assertIn("set protocols ospf export SCN-OSPF-EXPORT", out)

    def test_ios_bgp_to_junos(self):
        out = convert(CISCO_IOS, "auto", "juniper_junos")["output"]
        self.assertIn("set routing-options autonomous-system 65001", out)
        self.assertIn("set protocols bgp group IBGP neighbor 2.2.2.2 local-address 1.1.1.1", out)
        self.assertIn("set protocols bgp group IBGP neighbor 2.2.2.2 export [ SCN-NHS SCN-BGP-EXPORT ]", out)
        self.assertIn("set protocols bgp group EBGP-64512 peer-as 64512", out)
        self.assertIn("route-filter 192.168.20.0/24 exact", out)
        self.assertIn('authentication-key "<BGP_PASSWORD>"', out)

    def test_ios_to_nxos_interface_ospf(self):
        out = convert(CISCO_IOS, "auto", "cisco_nxos")["output"]
        self.assertIn("feature ospf", out)
        self.assertIn("feature bgp", out)
        self.assertIn(" ip router ospf 1 area 0.0.0.10", out)
        self.assertIn("redistribute static route-map SCN-ALLOW-ALL", out)
        self.assertIn("route-map SCN-ALLOW-ALL permit 10", out)

    def test_junos_to_ios_networks(self):
        out = convert(JUNOS, "auto", "cisco_ios")["output"]
        self.assertIn("network 192.168.10.0 0.0.0.255 area 0", out)
        self.assertIn("passive-interface Loopback0", out)
        self.assertIn("neighbor 1.1.1.2 update-source Loopback0", out)
        self.assertIn("neighbor 1.1.1.2 next-hop-self", out)
        self.assertIn("network 192.168.10.0 mask 255.255.255.0", out)
        self.assertIn("redistribute static subnets", out)

    def test_huawei_to_eos(self):
        out = convert(HUAWEI, "auto", "arista_eos")["output"]
        self.assertIn("passive-interface default", out)
        self.assertIn("no passive-interface Vlan99", out)
        self.assertIn("network 10.99.0.0/24 area 0.0.0.0", out)
        self.assertIn("neighbor 10.99.0.1 remote-as 65000", out)
        self.assertIn("redistribute connected", out)

    def test_nxos_style_bgp_parse(self):
        nx = """feature bgp
router bgp 65100
  router-id 9.9.9.9
  address-family ipv4 unicast
    network 10.1.0.0/16
  neighbor 10.0.0.2
    remote-as 65200
    description PEER
    address-family ipv4 unicast
      next-hop-self
"""
        out = convert(nx, "cisco_nxos", "huawei_vrp")["output"]
        self.assertIn("peer 10.0.0.2 as-number 65200", out)
        self.assertIn("peer 10.0.0.2 description PEER", out)
        self.assertIn("network 10.1.0.0 255.255.0.0", out)
        self.assertIn("peer 10.0.0.2 next-hop-local", out)


class WikiTest(unittest.TestCase):
    def test_answer(self):
        a = wiki.answer("LACP로 업링크 묶는 방법", "huawei_vrp")
        self.assertIn("Eth-Trunk1", a["answer"])
        self.assertTrue(a["reasoning"])
        t = wiki.answer("trunk allowed vlan 설정", "cisco_ios")
        self.assertIn("Trunk", t["reasoning"][0])

    def test_no_match(self):
        a = wiki.answer("점심 메뉴 추천", "cisco_ios")
        self.assertIn("찾지 못했습니다", a["answer"])


class MaskTest(unittest.TestCase):
    def test_mask(self):
        m = ai.mask_secrets("snmp-server community secret1 RO\nusername a secret 9 $9$x\ncrypto key generate rsa")
        self.assertNotIn("secret1", m)
        self.assertNotIn("$9$x", m)
        self.assertIn("crypto key generate rsa", m)


if __name__ == "__main__":
    unittest.main()
