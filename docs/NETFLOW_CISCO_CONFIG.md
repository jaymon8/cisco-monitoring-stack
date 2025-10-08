# Cisco NetFlow/IPFIX Configuration Guide

This guide provides configuration examples for enabling NetFlow/IPFIX export on various Cisco platforms.

## Table of Contents

- [IOS/IOS-XE (Routers & Switches)](#iosios-xe-routers--switches)
- [IOS-XR (ASR 9000, NCS, etc.)](#ios-xr-asr-9000-ncs-etc)
- [NX-OS (Nexus Switches)](#nx-os-nexus-switches)
- [SD-WAN (vEdge/cEdge)](#sd-wan-vedgecedge)
- [ASA/Firepower](#asafirepower)

---

## IOS/IOS-XE (Routers & Switches)

### NetFlow v9 Configuration (Recommended)

```cisco
! Configure NetFlow version 9
ip flow-export version 9

! Define the NetFlow collector (your GoFlow2 server)
ip flow-export destination <COLLECTOR_IP> 2056
ip flow-export source <INTERFACE>

! Optional: Configure export parameters
ip flow-export template timeout-rate 1
ip flow-export template refresh-rate 20

! Enable NetFlow on interfaces
interface GigabitEthernet0/0
  description WAN Interface
  ip flow ingress
  ip flow egress

interface GigabitEthernet0/1
  description LAN Interface
  ip flow ingress
  ip flow egress
```

### NetFlow v5 Configuration (Legacy)

```cisco
! Configure NetFlow version 5
ip flow-export version 5

! Define the NetFlow collector
ip flow-export destination <COLLECTOR_IP> 2055
ip flow-export source <INTERFACE>

! Enable NetFlow on interfaces
interface GigabitEthernet0/0
  ip route-cache flow
```

### Flexible NetFlow (IOS-XE 15.x+)

```cisco
! Define a flow record
flow record NETFLOW-RECORD
  description Custom NetFlow Record
  match ipv4 protocol
  match ipv4 source address
  match ipv4 destination address
  match transport source-port
  match transport destination-port
  match interface input
  collect counter bytes
  collect counter packets
  collect timestamp sys-uptime first
  collect timestamp sys-uptime last

! Define a flow exporter
flow exporter NETFLOW-EXPORTER
  description Export to GoFlow2
  destination <COLLECTOR_IP>
  source <INTERFACE>
  transport udp 2056
  template data timeout 60
  option application-table timeout 60

! Define a flow monitor
flow monitor NETFLOW-MONITOR
  description Monitor all traffic
  exporter NETFLOW-EXPORTER
  record NETFLOW-RECORD
  cache timeout active 60

! Apply to interfaces
interface GigabitEthernet0/0
  ip flow monitor NETFLOW-MONITOR input
  ip flow monitor NETFLOW-MONITOR output

interface GigabitEthernet0/1
  ip flow monitor NETFLOW-MONITOR input
  ip flow monitor NETFLOW-MONITOR output
```

### Verification Commands

```cisco
! Show NetFlow statistics
show ip flow export
show ip cache flow

! Show Flexible NetFlow (FNF)
show flow monitor NETFLOW-MONITOR cache
show flow monitor NETFLOW-MONITOR statistics
show flow exporter NETFLOW-EXPORTER statistics
```

---

## IOS-XR (ASR 9000, NCS, etc.)

### NetFlow v9 Configuration

```cisco
! Configure flow monitor-map
flow monitor-map NETFLOW-MONITOR
 record ipv4
 exporter NETFLOW-EXPORTER
 cache entries 65535
 cache timeout active 60
 cache timeout inactive 15

! Configure flow exporter-map
flow exporter-map NETFLOW-EXPORTER
 version v9
 transport udp 2056
 source <INTERFACE>
 destination <COLLECTOR_IP>
 template data timeout 60
 option application-table timeout 60

! Configure sampler (optional, for high-traffic links)
sampler-map NETFLOW-SAMPLER
 random 1 out-of 1000

! Apply to interfaces
interface GigabitEthernet0/0/0/0
 flow ipv4 monitor NETFLOW-MONITOR sampler NETFLOW-SAMPLER ingress
 flow ipv4 monitor NETFLOW-MONITOR sampler NETFLOW-SAMPLER egress
```

### IPFIX Configuration (IOS-XR 6.0+)

```cisco
! Configure IPFIX flow monitor
flow monitor-map IPFIX-MONITOR
 record ipv4
 exporter IPFIX-EXPORTER
 cache entries 65535
 cache timeout active 60

! Configure IPFIX exporter
flow exporter-map IPFIX-EXPORTER
 version ipfix
 transport udp 4739
 source <INTERFACE>
 destination <COLLECTOR_IP>

! Apply to interfaces
interface GigabitEthernet0/0/0/0
 flow ipv4 monitor IPFIX-MONITOR ingress
 flow ipv4 monitor IPFIX-MONITOR egress
```

### Verification Commands

```cisco
show flow monitor NETFLOW-MONITOR cache
show flow exporter NETFLOW-EXPORTER statistics
show sampler NETFLOW-SAMPLER
```

---

## NX-OS (Nexus Switches)

### NetFlow Configuration

```cisco
! Enable NetFlow feature
feature netflow

! Configure flow record
flow record NETFLOW-RECORD
  description Custom Flow Record
  match ipv4 source address
  match ipv4 destination address
  match ip protocol
  match transport source-port
  match transport destination-port
  collect counter bytes
  collect counter packets
  collect timestamp sys-uptime first
  collect timestamp sys-uptime last

! Configure flow exporter
flow exporter NETFLOW-EXPORTER
  description Export to GoFlow2
  destination <COLLECTOR_IP> use-vrf default
  source <INTERFACE>
  transport udp 2056
  version 9

! Configure flow monitor
flow monitor NETFLOW-MONITOR
  description Monitor Network Traffic
  record NETFLOW-RECORD
  exporter NETFLOW-EXPORTER

! Apply to interfaces
interface Ethernet1/1
  ip flow monitor NETFLOW-MONITOR input
  ip flow monitor NETFLOW-MONITOR output

interface Ethernet1/2
  ip flow monitor NETFLOW-MONITOR input
  ip flow monitor NETFLOW-MONITOR output
```

### Verification Commands

```cisco
show flow exporter NETFLOW-EXPORTER
show flow monitor NETFLOW-MONITOR
show flow record NETFLOW-RECORD
```

---

## SD-WAN (vEdge/cEdge)

### vManage Template (GUI)

1. Navigate to **Configuration > Templates**
2. Create **Feature Template** > **Other Templates** > **Netflow**
3. Configure:
   - **Server IP**: `<COLLECTOR_IP>`
   - **Port**: `2056` (NetFlow v9) or `4739` (IPFIX)
   - **Version**: `9` or `ipfix`
   - **Source Interface**: Select interface
   - **Export Interval**: `60` seconds

### CLI Configuration (cEdge)

```cisco
! Configure NetFlow on cEdge (IOS-XE)
flow exporter SDWAN-NETFLOW
 destination <COLLECTOR_IP>
 source <VPN-INTERFACE>
 transport udp 2056

flow monitor SDWAN-MONITOR
 exporter SDWAN-NETFLOW
 record netflow-original

! Apply to VPN interfaces
interface GigabitEthernet1
 ip flow monitor SDWAN-MONITOR input
 ip flow monitor SDWAN-MONITOR output
```

### vEdge Configuration

```
! Configure NetFlow on vEdge
vpn 0
  interface ge0/0
    ip flow-export
      destination <COLLECTOR_IP> 2056
      version 9
      source-interface ge0/0
```

---

## ASA/Firepower

### NetFlow on ASA

```cisco
! Enable NetFlow feature
flow-export destination inside <COLLECTOR_IP> 2055
flow-export template timeout-rate 1
flow-export delay flow-create 60

! Enable on interfaces
interface GigabitEthernet0/0
  nameif outside
  flow-export event-type all destination <COLLECTOR_IP>

interface GigabitEthernet0/1
  nameif inside
  flow-export event-type all destination <COLLECTOR_IP>
```

### Firepower (FTD)

Configure via FMC (Firepower Management Center):

1. Navigate to **Devices > Platform Settings**
2. Create new **NetFlow Policy**
3. Add **NetFlow Collector**: `<COLLECTOR_IP>:2055`
4. Set **Version**: `9`
5. Apply policy to device

---

## Advanced Configuration Tips

### Sampling (for High-Traffic Links)

Sampling reduces the number of packets examined, useful for high-bandwidth links:

```cisco
! IOS/IOS-XE
flow monitor NETFLOW-MONITOR
  cache timeout active 60
  statistics packet protocol
  statistics packet size

sampler NETFLOW-SAMPLER
  mode random 1 out-of 1000

interface GigabitEthernet0/0
  ip flow monitor NETFLOW-MONITOR sampler NETFLOW-SAMPLER input
```

### Application Recognition (NBAR)

Combine with NBAR for application-level visibility:

```cisco
! Enable NBAR
ip nbar protocol-discovery

! Add to flow record
flow record NETFLOW-RECORD
  match application name
  collect application name
```

### IPv6 NetFlow

```cisco
! IPv6 flow record
flow record NETFLOW-V6-RECORD
  match ipv6 source address
  match ipv6 destination address
  match ipv6 protocol
  match transport source-port
  match transport destination-port
  collect counter bytes
  collect counter packets

! Apply to interfaces
interface GigabitEthernet0/0
  ipv6 flow monitor NETFLOW-MONITOR input
```

---

## Troubleshooting

### Common Issues

1. **No flows received**:
   ```cisco
   ! Verify exporter is configured
   show flow exporter statistics

   ! Check interface has flow monitoring
   show run interface <INTERFACE>

   ! Verify network connectivity
   ping <COLLECTOR_IP> source <INTERFACE>
   ```

2. **High CPU usage**:
   - Enable sampling: `sampler random 1 out-of 100`
   - Reduce cache size
   - Increase timeout values

3. **Incomplete flows**:
   - Check MTU size (NetFlow packets can be large)
   - Verify UDP port 2055/2056/4739 is open on firewall

### Debug Commands

```cisco
! Enable NetFlow debugging (use with caution)
debug ip flow export
debug flow monitor
debug flow record

! Disable debugging
undebug all
```

---

## Security Considerations

1. **Access Control**: Restrict NetFlow exports to trusted collectors:
   ```cisco
   ip access-list extended NETFLOW-ACL
     permit udp any host <COLLECTOR_IP> eq 2056
     deny udp any any eq 2056

   flow exporter NETFLOW-EXPORTER
     destination <COLLECTOR_IP>
   ```

2. **Encryption**: For sensitive environments, consider VPN/IPsec tunnel for NetFlow data

3. **Rate Limiting**: Prevent DoS via flow export:
   ```cisco
   flow monitor NETFLOW-MONITOR
     cache entries 10000
     cache timeout active 60
   ```

---

## Performance Recommendations

| Link Speed | Sampling Rate | Cache Size | Active Timeout |
|------------|---------------|------------|----------------|
| < 100 Mbps | 1:1 (no sampling) | 4096 | 60s |
| 100 Mbps - 1 Gbps | 1:100 | 8192 | 60s |
| 1 Gbps - 10 Gbps | 1:1000 | 16384 | 30s |
| > 10 Gbps | 1:10000 | 32768 | 30s |

---

## Additional Resources

- [Cisco NetFlow Configuration Guide](https://www.cisco.com/c/en/us/td/docs/ios-xml/ios/fnetflow/configuration/15-mt/fnf-15-mt-book.html)
- [Flexible NetFlow Best Practices](https://www.cisco.com/c/en/us/support/docs/security/ios-firewall/118000-configure-fnf-00.html)
- [IOS-XR NetFlow Configuration](https://www.cisco.com/c/en/us/td/docs/routers/asr9000/software/asr9k-r6-2/netflow/configuration/guide/b-netflow-cg-asr9000-62x.html)

---

## Quick Start Example

Replace `<COLLECTOR_IP>` with your GoFlow2 server IP and `<INTERFACE>` with your source interface:

```cisco
! Minimal NetFlow v9 configuration for IOS/IOS-XE
ip flow-export version 9
ip flow-export destination <COLLECTOR_IP> 2056
ip flow-export source <INTERFACE>

interface GigabitEthernet0/0
  ip flow ingress
  ip flow egress
```

Restart your monitoring stack and verify flows in Grafana!
