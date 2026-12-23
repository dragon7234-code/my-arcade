"""데모용 샘플 설정 (가상의 IP·이름·키 — 실제 장비 정보 아님)."""

CISCO_IOS = """!
version 15.2
hostname CORE-SW01
!
ip domain-name corp.local
ip name-server 10.0.0.53 10.0.0.54
!
username admin privilege 15 secret 9 $9$abcdefghijk
enable secret 9 $9$zyxwvut
!
spanning-tree mode rapid-pvst
!
vlan 10
 name USER
vlan 20
 name SERVER
vlan 99
 name MGMT
!
interface Port-channel1
 description UPLINK-TO-DIST
 switchport trunk allowed vlan 10,20,99
 switchport mode trunk
!
interface GigabitEthernet1/0/1
 description PC-01
 switchport access vlan 10
 switchport mode access
 spanning-tree portfast
!
interface GigabitEthernet1/0/2
 description PRINTER
 switchport access vlan 10
 switchport mode access
 shutdown
!
interface GigabitEthernet1/0/3
 description SERVER-A
 switchport access vlan 20
 switchport mode access
 speed 1000
!
interface TenGigabitEthernet1/1/1
 description UPLINK-A
 switchport trunk allowed vlan 10,20,99
 switchport mode trunk
 channel-group 1 mode active
!
interface TenGigabitEthernet1/1/2
 description UPLINK-B
 switchport trunk allowed vlan 10,20,99
 switchport mode trunk
 channel-group 1 mode active
!
interface Vlan10
 description USER-GW
 ip address 192.168.10.1 255.255.255.0
!
interface Vlan20
 ip address 192.168.20.1 255.255.255.0
!
interface Vlan99
 ip address 10.99.0.10 255.255.255.0
 ip ospf network point-to-point
 ip ospf cost 10
!
interface Loopback0
 ip address 1.1.1.1 255.255.255.255
!
ip route 0.0.0.0 0.0.0.0 10.99.0.1
ip route 172.16.0.0 255.255.0.0 192.168.20.254
!
ntp server 10.0.0.1
logging host 10.0.0.5
snmp-server community demoRO RO
snmp-server location IDC-1F
!
router ospf 1
 router-id 1.1.1.1
 log-adjacency-changes
 passive-interface default
 no passive-interface Vlan99
 network 1.1.1.1 0.0.0.0 area 0
 network 10.99.0.0 0.0.0.255 area 0
 network 192.168.0.0 0.0.255.255 area 10
 redistribute static subnets
 default-information originate
!
router bgp 65001
 bgp router-id 1.1.1.1
 bgp log-neighbor-changes
 neighbor 2.2.2.2 remote-as 65001
 neighbor 2.2.2.2 description IBGP-CORE-SW02
 neighbor 2.2.2.2 update-source Loopback0
 neighbor 2.2.2.2 next-hop-self
 neighbor 203.0.113.1 remote-as 64512
 neighbor 203.0.113.1 description ISP-A
 neighbor 203.0.113.1 password 7 0822455D0A16
 neighbor 203.0.113.1 ebgp-multihop 2
 network 192.168.10.0 mask 255.255.255.0
 network 192.168.20.0 mask 255.255.255.0
 redistribute connected
!
banner motd ^C Authorized access only ^C
!
line vty 0 15
 login local
 transport input ssh
!
end
"""

JUNOS = """set version 21.4R3
set system host-name EDGE-EX01
set system domain-name corp.local
set system name-server 10.0.0.53
set system ntp server 10.0.0.1
set system syslog host 10.0.0.5 any notice
set system login user admin class super-user authentication encrypted-password "$6$demo"
set system services ssh
set snmp community demoRO authorization read-only
set chassis aggregated-devices ethernet device-count 1
set vlans USER vlan-id 10
set vlans USER l3-interface irb.10
set vlans SERVER vlan-id 20
set interfaces ge-0/0/0 description "PC-01"
set interfaces ge-0/0/0 unit 0 family ethernet-switching interface-mode access
set interfaces ge-0/0/0 unit 0 family ethernet-switching vlan members USER
set interfaces ge-0/0/1 unit 0 family ethernet-switching interface-mode access
set interfaces ge-0/0/1 unit 0 family ethernet-switching vlan members SERVER
set interfaces xe-0/2/0 ether-options 802.3ad ae0
set interfaces xe-0/2/1 ether-options 802.3ad ae0
set interfaces ae0 description "UPLINK"
set interfaces ae0 aggregated-ether-options lacp active
set interfaces ae0 unit 0 family ethernet-switching interface-mode trunk
set interfaces ae0 unit 0 family ethernet-switching vlan members [ USER SERVER ]
set interfaces irb unit 10 family inet address 192.168.10.1/24
set interfaces lo0 unit 0 family inet address 1.1.1.1/32
set protocols rstp interface ge-0/0/0 edge
set routing-options static route 0.0.0.0/0 next-hop 192.168.10.254
set routing-options router-id 1.1.1.1
set routing-options autonomous-system 65010
set protocols ospf area 0.0.0.0 interface lo0.0 passive
set protocols ospf area 0.0.0.0 interface irb.10
set protocols ospf area 0.0.0.0 interface irb.10 metric 20
set protocols ospf export OSPF-OUT
set policy-options policy-statement OSPF-OUT term STATIC from protocol static
set policy-options policy-statement OSPF-OUT term STATIC then accept
set policy-options policy-statement BGP-OUT term NETS from route-filter 192.168.10.0/24 exact
set policy-options policy-statement BGP-OUT term NETS then accept
set policy-options policy-statement NHS term 1 then next-hop self
set protocols bgp group IBGP type internal
set protocols bgp group IBGP local-address 1.1.1.1
set protocols bgp group IBGP export [ NHS BGP-OUT ]
set protocols bgp group IBGP neighbor 1.1.1.2 description "EDGE-EX02"
set protocols bgp group ISP type external
set protocols bgp group ISP peer-as 64512
set protocols bgp group ISP export BGP-OUT
set protocols bgp group ISP neighbor 198.51.100.1 authentication-key "$9$demo"
"""

HUAWEI = """#
sysname ACCESS-HW01
#
vlan batch 10 20 99
#
vlan 10
 name USER
#
stp mode rstp
#
aaa
 local-user admin password irreversible-cipher $1a$demo$
 local-user admin privilege level 15
 local-user admin service-type ssh terminal
#
interface Vlanif99
 ip address 10.99.0.20 255.255.255.0
#
interface Eth-Trunk1
 description UPLINK
 port link-type trunk
 port trunk allow-pass vlan 10 20 99
 mode lacp
#
interface GigabitEthernet0/0/1
 description PC-01
 port link-type access
 port default vlan 10
 stp edged-port enable
#
interface GigabitEthernet0/0/2
 port link-type access
 port default vlan 20
 shutdown
#
interface XGigabitEthernet0/0/1
 eth-trunk 1
#
interface XGigabitEthernet0/0/2
 eth-trunk 1
#
ip route-static 0.0.0.0 0.0.0.0 10.99.0.1
#
interface LoopBack0
 ip address 3.3.3.3 255.255.255.255
#
ospf 1 router-id 3.3.3.3
 silent-interface all
 undo silent-interface Vlanif99
 import-route static
 area 0.0.0.0
  network 3.3.3.3 0.0.0.0
  network 10.99.0.0 0.0.0.255
#
bgp 65020
 router-id 3.3.3.3
 peer 10.99.0.1 as-number 65000
 peer 10.99.0.1 description DIST-SW
 #
 ipv4-family unicast
  undo synchronization
  network 3.3.3.3 255.255.255.255
  import-route direct
  peer 10.99.0.1 enable
#
ntp-service unicast-server 10.0.0.1
info-center loghost 10.0.0.5
snmp-agent community read cipher demoRO
stelnet server enable
#
return
"""

SAMPLES = {
    "cisco_ios": CISCO_IOS,
    "cisco_nxos": CISCO_IOS,
    "arista_eos": CISCO_IOS,
    "aruba_cx": CISCO_IOS,
    "juniper_junos": JUNOS,
    "huawei_vrp": HUAWEI,
}
