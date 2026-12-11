import os
import pynetbox
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def load_env(filepath=".env"):
    if os.path.exists(filepath):
        with open(filepath) as f:
            for line in f:
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.strip().split("=", 1)
                    os.environ[k] = v

load_env(os.path.join(os.path.dirname(__file__), ".env"))

nb = pynetbox.api(os.getenv("NETBOX_URL"), token=os.getenv("NETBOX_TOKEN"))
nb.http_session.verify = False

site = nb.dcim.sites.get(slug="kantor-pusat")
if not site:
    site = nb.dcim.sites.create(name="Kantor Pusat (APS)", slug="kantor-pusat", status="active")

mfg = nb.dcim.manufacturers.get(slug="generic") or nb.dcim.manufacturers.create(name="Generic", slug="generic")
dtype = nb.dcim.device_types.get(slug="network-device") or nb.dcim.device_types.create(manufacturer=mfg.id, model="Network Device", slug="network-device")

roles = {
    "Core Switch": "2563eb",
    "Distribution/Access Switch": "16a34a",
    "Wireless Controller": "9333ea"
}
role_objs = {}
for r_name, r_color in roles.items():
    r_slug = r_name.lower().replace("/", "-").replace(" ", "-")
    role_objs[r_name] = nb.dcim.device_roles.get(slug=r_slug) or nb.dcim.device_roles.create(name=r_name, slug=r_slug, color=r_color)

ip_plan = [
    {"vid": 10, "name": "Management", "prefix": "192.168.11.0/25", "desc": "VLAN 10 - Management (DHCP: NO)"},
    {"vid": 11, "name": "Management AP", "prefix": "192.168.11.128/25", "desc": "VLAN 11 - Management AP (DHCP: NO)"},
    {"vid": 20, "name": "Server", "prefix": "192.168.12.0/24", "desc": "VLAN 20 - Server (DHCP: YES)"},
    {"vid": 50, "name": "User", "prefix": "192.168.15.0/24", "desc": "VLAN 50 - User (DHCP: YES)"},
    {"vid": 60, "name": "IoT", "prefix": "192.168.16.0/24", "desc": "VLAN 60 - IoT (DHCP: YES)"},
    {"vid": 1000, "name": "WAN", "prefix": "192.168.201.0/24", "desc": "VLAN 1000 - WAN (DHCP: YES)"},
]

for item in ip_plan:
    vlan = nb.ipam.vlans.get(vid=item["vid"], site_id=site.id)
    if not vlan:
        vlan = nb.ipam.vlans.create(vid=item["vid"], name=item["name"], site=site.id, status="active", description=item["desc"])
        print(f"[+] VLAN {item['vid']} ({item['name']}) dibuat.")

    prefix = nb.ipam.prefixes.get(prefix=item["prefix"])
    if not prefix:
        nb.ipam.prefixes.create(prefix=item["prefix"], site=site.id, vlan=vlan.id, status="active", description=item["desc"])
        print(f"[+] Prefix {item['prefix']} dibuat.")

devices = [
    {"name": "APS-CSW", "ip": "192.168.11.1/25", "role": "Core Switch"},
    {"name": "APS-SW-SVR-Farm", "ip": "192.168.12.2/24", "role": "Distribution/Access Switch"},
    {"name": "APS-SW-POE", "ip": "192.168.11.2/25", "role": "Distribution/Access Switch"},
    {"name": "APS-SW-SFP", "ip": "192.168.11.3/25", "role": "Distribution/Access Switch"},
    {"name": "APS-WLC", "ip": "192.168.11.130/25", "role": "Wireless Controller"},
]

for d in devices:
    dev = nb.dcim.devices.get(name=d["name"])
    if not dev:
        dev = nb.dcim.devices.create(
            name=d["name"],
            device_type=dtype.id,
            role=role_objs[d["role"]].id,
            site=site.id,
            status="active"
        )
        print(f"[+] Device {d['name']} ditambahkan (Active).")

    iface = nb.dcim.interfaces.get(device_id=dev.id, name="mgmt0")
    if not iface:
        iface = nb.dcim.interfaces.create(device=dev.id, name="mgmt0", type="virtual", enabled=True)

    host_only = d["ip"].split("/")[0]
    existing_ips = list(nb.ipam.ip_addresses.filter(address=host_only))

    if existing_ips:
        ip_obj = existing_ips[0]
        # Lepas primary_ip4 dari perangkat lama jika sedang terpakai
        old_devs = list(nb.dcim.devices.filter(primary_ip4_id=ip_obj.id))
        for od in old_devs:
            if od.id != dev.id:
                od.primary_ip4 = None
                od.save()
                print(f"[!] Melepas Primary IP lama dari {od.name}")

        ip_obj.address = d["ip"]
        ip_obj.status = "active"
        ip_obj.assigned_object_type = "dcim.interface"
        ip_obj.assigned_object_id = iface.id
        ip_obj.dns_name = f"{d['name'].lower()}.aps.local"
        ip_obj.save()
        print(f"[~] IP {d['ip']} diperbarui dan dipasangkan ke {d['name']}.")
    else:
        ip_obj = nb.ipam.ip_addresses.create(
            address=d["ip"],
            status="active",
            assigned_object_type="dcim.interface",
            assigned_object_id=iface.id,
            dns_name=f"{d['name'].lower()}.aps.local"
        )
        print(f"[+] IP {d['ip']} dibuat dan dipasangkan ke {d['name']}.")

    if not dev.primary_ip4 or dev.primary_ip4.id != ip_obj.id:
        dev.primary_ip4 = ip_obj.id
        dev.save()

print("Selesai mengisi IP Plan dan Devices ke NetBox!")
