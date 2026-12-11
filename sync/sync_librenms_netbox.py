import os
import requests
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

LIBRENMS_URL = os.getenv("LIBRENMS_URL", "http://127.0.0.1:8000").rstrip("/").removesuffix("/api/v0")
LIBRENMS_TOKEN = os.getenv("LIBRENMS_TOKEN")
NETBOX_URL = os.getenv("NETBOX_URL", "http://127.0.0.1:8001").rstrip("/")
NETBOX_TOKEN = os.getenv("NETBOX_TOKEN")

nb = pynetbox.api(NETBOX_URL, token=NETBOX_TOKEN)
nb.http_session.verify = False

headers = {"X-Auth-Token": LIBRENMS_TOKEN}

def get_or_create_defaults():
    site = nb.dcim.sites.get(slug="kantor-pusat") or nb.dcim.sites.create(
        name="Kantor Pusat (APS)", slug="kantor-pusat", status="active"
    )
    mfg = nb.dcim.manufacturers.get(slug="generic") or nb.dcim.manufacturers.create(
        name="Generic", slug="generic"
    )
    dtype = nb.dcim.device_types.get(slug="network-device") or nb.dcim.device_types.create(
        manufacturer=mfg.id, model="Network Device", slug="network-device"
    )
    role = nb.dcim.device_roles.get(slug="distribution-access-switch") or nb.dcim.device_roles.create(
        name="Distribution/Access Switch", slug="distribution-access-switch", color="16a34a"
    )
    return site, dtype, role

def sync_devices_and_interfaces():
    resp = requests.get(f"{LIBRENMS_URL}/api/v0/devices", headers=headers, verify=False)
    resp.raise_for_status()
    devices = resp.json().get("devices", [])
    print(f"Ditemukan {len(devices)} perangkat di LibreNMS.")

    site, dtype, role = get_or_create_defaults()

    for d in devices:
        raw_name = d.get("sysName") or d.get("hostname")
        dev_name = raw_name.split(".")[0] if raw_name else d.get("hostname")
        ip_addr = d.get("ip") or d.get("hostname")
        dev_id = d.get("device_id")

        if not dev_name or not ip_addr:
            continue

        # 1. Cari perangkat berdasarkan nama (case-insensitive) atau IP yang terpasang
        nb_dev = nb.dcim.devices.get(name=dev_name) or nb.dcim.devices.get(name=dev_name.upper())
        if not nb_dev:
            existing_ips = list(nb.ipam.ip_addresses.filter(address=ip_addr))
            if existing_ips and existing_ips[0].assigned_object:
                nb_dev = nb.dcim.devices.get(id=existing_ips[0].assigned_object.device.id)

        if not nb_dev:
            nb_dev = nb.dcim.devices.create(
                name=dev_name,
                device_type=dtype.id,
                role=role.id,
                site=site.id,
                status="staged"
            )
            print(f"[+] Perangkat baru ditambahkan: {dev_name}")
        else:
            print(f"[=] Perangkat cocok di NetBox: {nb_dev.name} (LibreNMS: {dev_name})")

        # 2. Pastikan interface mgmt0 tersedia di perangkat ini
        mgmt_if = nb.dcim.interfaces.get(device_id=nb_dev.id, name="mgmt0")
        if not mgmt_if:
            mgmt_if = nb.dcim.interfaces.create(
                device=nb_dev.id, name="mgmt0", type="virtual", enabled=True
            )

        # 3. Cek IP dan pastikan tertaut ke interface perangkat sebelum set primary_ip4
        existing_ips = list(nb.ipam.ip_addresses.filter(address=ip_addr))
        if existing_ips:
            nb_ip = existing_ips[0]
            if not nb_ip.assigned_object_id:
                nb_ip.assigned_object_type = "dcim.interface"
                nb_ip.assigned_object_id = mgmt_if.id
                nb_ip.save()
        else:
            nb_ip = nb.ipam.ip_addresses.create(
                address=f"{ip_addr}/32",
                status="active",
                assigned_object_type="dcim.interface",
                assigned_object_id=mgmt_if.id
            )
            print(f"    [+] IP {ip_addr}/32 ditambahkan ke {nb_dev.name}.")

        # Hanya set primary_ip4 jika IP benar-benar tertaut ke perangkat ini
        if not nb_dev.primary_ip4 and nb_ip.assigned_object and nb_ip.assigned_object.device.id == nb_dev.id:
            nb_dev.primary_ip4 = nb_ip.id
            nb_dev.save()

        # 4. Sinkronkan daftar port fisik dari LibreNMS ke NetBox
        p_resp = requests.get(f"{LIBRENMS_URL}/api/v0/devices/{dev_id}/ports", headers=headers, verify=False)
        if p_resp.status_code == 200:
            ports = p_resp.json().get("ports", [])
            added_ports = 0
            for p in ports:
                if_name = p.get("ifName") or p.get("ifDescr")
                if not if_name or len(if_name) > 64:
                    continue
                if not nb.dcim.interfaces.get(device_id=nb_dev.id, name=if_name):
                    nb.dcim.interfaces.create(
                        device=nb_dev.id,
                        name=if_name,
                        type="1000base-t",
                        enabled=(p.get("ifAdminStatus") == "up"),
                        description=(p.get("ifAlias") or "")[:200]
                    )
                    added_ports += 1
            if added_ports > 0:
                print(f"    [+] {added_ports} interface fisik disinkronkan ke {nb_dev.name}.")

    print("Sinkronisasi LibreNMS -> NetBox selesai!")

if __name__ == "__main__":
    sync_devices_and_interfaces()
