# NMS Infrastructure Backup — Head Office (APS)

Repositori Infrastructure-as-Code (IaC) dan dokumentasi pemulihan (Disaster Recovery) untuk sistem monitoring jaringan terpusat PT Angkasa Pura Support (APS).

## Arsitektur Stack
- **LibreNMS**: SNMP polling (v2c), LLDP discovery, dan alerting perangkat jaringan.
- **NetBox**: IP Address Management (IPAM) dan inventaris perangkat/interface.
- **Grafana**: Centralized NOC Dashboard dengan topologi interaktif berbasis Apache ECharts (Business Charts).

## Daftar Perangkat Terpantau
| Perangkat | Peran | IP Manajemen |
| :--- | :--- | :--- |
| APS-FW1 | Firewall Utama (HA Active) | 192.168.2.1 |
| APS-CSW1 | Core Switch | 192.168.11.1 |
| APS-SW-POE | Access Switch PoE | 192.168.11.2 |
| APS-SW-SFP | Distribution / Access Switch SFP | 192.168.11.3 |
| APS-WLC | Wireless LAN Controller | 192.168.11.5 |
| SVR-Farm SW 1 | Server Farm Switch | 192.168.2.160 |

## Prosedur Restore Cepat (Disaster Recovery)
1. Clone repositori ke server Ubuntu baru: `git clone [https://github.com/denny-dj/NMS-Backup---Head-Office.git](https://github.com/denny-dj/NMS-Backup---Head-Office.git) ~/noc-stack`
2. Salin `sync/.env.example` menjadi `sync/.env` dan isi kredensial database serta API token.
3. Jalankan kontainer: `docker compose up -d`
4. Pasang plugin topologi Grafana dan impor dashboard dari `grafana/dashboards/noc-overview.json`.
