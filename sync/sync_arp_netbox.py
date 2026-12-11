import os
import requests
import pynetbox
import urllib3
import ipaddress

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def load_env(filepath=".env"):
    if os.path.exists(filepath):
        with open(filepath) as f:
            for line in f:
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.strip().split("=", 1)
                    os.environ[k] = v

load_env(os.path.join(os.path.dirname(__file__), ".env"))

LIBRENMS_URL = os.getenv("LIBRENMS_URL", "http://127.0.0.1:8000").rstrip("/").removesuffix("/api/v0")
LIBRENMS_TOKEN = os.getenv("LIBRENMS_TOKEN")
NETBOX_URL = os.getenv("NETBOX_URL", "http://127.0.0.1:8001").rstrip("/")
NETBOX_TOKEN = os.getenv("NETBOX_TOKEN")

nb = pynetbox.api(NETBOX_URL, token=NETBOX_TOKEN)
nb.http_session.verify = False
headers = {"X-Auth-Token": LIBRENMS_TOKEN}

def sync_arp():
    prefixes = [ipaddress.ip_network(p.prefix) for p in nb.ipam.prefixes.all()]
    dev_resp = requests.get(f"{LIBRENMS_URL}/api/v0/devices", headers=headers, verify=False)
    dev_resp.raise_for_status()
    devices = dev_resp.json().get("devices", [])

    seen_ips = set()
    added = 0
    total_arps = 0

    for d in devices:
        dev_id = d.get("device_id")
        dev_name = d.get("sysName") or d.get("hostname")
        arp_resp = requests.get(f"{LIBRENMS_URL}/api/v0/devices/{dev_id}/arp", headers=headers, verify=False)
        if arp_resp.status_code != 200:
            continue

        arps = arp_resp.json().get("arp", [])
        total_arps += len(arps)

        for entry in arps:
            ip_str = entry.get("ipv4_address") or entry.get("ip")
            mac_str = entry.get("mac_address") or entry.get("mac") or ""
            if not ip_str or ip_str in seen_ips:
                continue
            seen_ips.add(ip_str)

            try:
                ip_obj = ipaddress.ip_address(ip_str)
            except ValueError:
                continue

            matched_net = next(
                (net for net in prefixes if ip_obj in net and ip_obj != net.network_address and ip_obj != net.broadcast_address),
                None
            )
            if not matched_net:
                continue

            if not list(nb.ipam.ip_addresses.filter(address=ip_str)):
                nb.ipam.ip_addresses.create(
                    address=f"{ip_str}/{matched_net.prefixlen}",
                    status="active",
                    description=f"ARP via {dev_name} (MAC: {mac_str})"[:200]
                )
                added += 1

    print(f"Ditemukan {total_arps} entri ARP dari {len(devices)} perangkat. {added} IP endpoint baru ditambahkan ke NetBox.")

if __name__ == "__main__":
    sync_arp()
