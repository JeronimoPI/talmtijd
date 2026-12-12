"""Local network management: status, operating modes (existing network / own access point / remote VPN).

Changing the network needs root: the backend writes the desired config to DATA_DIR/network.json (mode 600)
and calls the root helper `talmtijd-net` via sudo (installed by deploy/pi/install.sh). Without the helper
(desktop, preview) the config is stored and validated but not applied.
"""
import asyncio
import ipaddress
import json
import os
import secrets
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Optional

import psutil
from pydantic import BaseModel, Field

MODES = ("existing", "ap", "remote")
DEFAULT = {
    "mode": "existing", "fallback_ap": True, "fallback_after_s": 60,
    "ap": {"ssid": "Atletiek-Timing", "password": "", "ip": "192.168.10.100", "netmask": "255.255.255.0",
           "dhcp_start": "192.168.10.110", "dhcp_end": "192.168.10.250", "channel": 6, "interface": "wlan0"},
    "existing": {"wifi_ssid": "", "wifi_password": "", "eth_method": "auto", "eth_ip": "", "eth_netmask": "255.255.255.0",
                 "eth_gateway": "", "eth_dns": ""},
    "remote": {"wg_enabled": False},
}
SECRET_FIELDS = (("existing", "wifi_password"),)  # AP password stays visible to the admin: tablets need it to join


class APIn(BaseModel):
    ssid: str = Field(min_length=1, max_length=32)
    password: Optional[str] = Field(None, max_length=63)
    ip: str
    netmask: str = "255.255.255.0"
    dhcp_start: str
    dhcp_end: str
    channel: int = Field(6, ge=1, le=13)
    interface: str = Field("wlan0", pattern=r"^[a-z0-9]{2,15}$")


class ExistingIn(BaseModel):
    wifi_ssid: str = Field("", max_length=32)
    wifi_password: Optional[str] = Field(None, max_length=63)
    eth_method: str = Field("auto", pattern="^(auto|manual)$")
    eth_ip: str = ""
    eth_netmask: str = "255.255.255.0"
    eth_gateway: str = ""
    eth_dns: str = ""


class NetworkIn(BaseModel):
    mode: str = Field(pattern="^(existing|ap|remote)$")
    fallback_ap: bool = True
    ap: APIn
    existing: ExistingIn
    remote: dict = {}


class NetError(Exception):
    pass


def _ip(v, field):
    try:
        return ipaddress.IPv4Address(v)
    except ValueError:
        raise NetError(f"invalid_ip:{field}")


def interfaces():
    """Physical/virtual interfaces with IPv4 address and link state."""
    out = []
    stats = psutil.net_if_stats()
    for name, addrs in psutil.net_if_addrs().items():
        if name == "lo" or name.startswith(("docker", "veth", "br-")):
            continue
        v4 = [a for a in addrs if a.family == socket.AF_INET]
        kind = "ethernet" if name.startswith(("eth", "en")) else "wifi" if name.startswith(("wlan", "wl")) else "vpn" if name.startswith(("wg", "tun", "tailscale")) else "other"
        st = stats.get(name)
        out.append({"name": name, "kind": kind, "up": bool(st and st.isup), "speed_mbps": st.speed if st else None,
                    "ipv4": [{"ip": a.address, "netmask": a.netmask} for a in v4]})
    return out


def validate(cfg: dict, current_ifaces: list):
    ap = cfg["ap"]
    if cfg["mode"] == "ap" or cfg.get("fallback_ap"):
        ip = _ip(ap["ip"], "ap.ip")
        try:
            net = ipaddress.IPv4Network(f"{ap['ip']}/{ap['netmask']}", strict=False)
        except ValueError:
            raise NetError("invalid_netmask")
        start, end = _ip(ap["dhcp_start"], "ap.dhcp_start"), _ip(ap["dhcp_end"], "ap.dhcp_end")
        if start not in net or end not in net or start > end:
            raise NetError("dhcp_range_outside_subnet")
        if start <= ip <= end:
            raise NetError("master_ip_in_dhcp_range")
        if ip in (net.network_address, net.broadcast_address):
            raise NetError("invalid_ip:ap.ip")
        if not ap.get("password") or len(ap["password"]) < 8:
            raise NetError("ap_password_min_8")
        # never hand out addresses on a subnet another interface already uses (DHCP conflict)
        for itf in current_ifaces:
            if itf["name"] == ap.get("interface"):
                continue
            for a in itf["ipv4"]:
                other = ipaddress.IPv4Network(f"{a['ip']}/{a['netmask']}", strict=False)
                if other.overlaps(net):
                    raise NetError(f"subnet_conflict:{itf['name']}:{other}")
    ex = cfg["existing"]
    if cfg["mode"] == "existing" and ex.get("eth_method") == "manual":
        _ip(ex["eth_ip"], "existing.eth_ip")
        if ex.get("eth_gateway"):
            _ip(ex["eth_gateway"], "existing.eth_gateway")
    if cfg["mode"] == "existing" and ex.get("wifi_ssid") and ex.get("wifi_password") and len(ex["wifi_password"]) < 8:
        raise NetError("wifi_password_min_8")


class Network:
    def __init__(self, data_dir: Path, install_root: str):
        self.file = data_dir / "network.json"
        self.wg_file = data_dir / "wg0.conf"
        self.helper = Path(install_root or "/opt/talmtijd") / "bin" / "talmtijd-net"
        self._inet = {"ok": None, "checked": 0.0}
        self.last_apply = None

    def ensure_default(self):
        """First start: a usable fallback access point config with a random WiFi password."""
        if self.file.exists():
            return
        cfg = json.loads(json.dumps(DEFAULT))
        cfg["ap"]["password"] = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(10))
        self.file.write_text(json.dumps(cfg, indent=2), "utf-8")
        os.chmod(self.file, 0o600)

    def load(self) -> dict:
        cfg = json.loads(json.dumps(DEFAULT))
        if self.file.exists():
            saved = json.loads(self.file.read_text("utf-8"))
            for k, v in saved.items():
                cfg[k] = {**cfg[k], **v} if isinstance(v, dict) and isinstance(cfg.get(k), dict) else v
        return cfg

    def public(self, cfg: dict) -> dict:
        out = json.loads(json.dumps(cfg))
        for sec, f in SECRET_FIELDS:
            out[sec][f"has_{f}"] = bool(out[sec].pop(f, ""))
        out["remote"]["wg_config_present"] = self.wg_file.exists()
        return out

    def save(self, body: NetworkIn) -> dict:
        cur = self.load()
        new = body.model_dump()
        if not new["ap"].get("password"):  # empty = keep the stored one
            new["ap"]["password"] = cur["ap"].get("password", "")
        ex = new["existing"]
        if not ex.get("wifi_password") and ex.get("wifi_ssid") and ex["wifi_ssid"] == cur["existing"].get("wifi_ssid"):
            ex["wifi_password"] = cur["existing"].get("wifi_password", "")  # same SSID, empty field = keep; new/empty SSID = cleared
        new["fallback_after_s"] = cur.get("fallback_after_s", 60)
        new["remote"] = {**cur["remote"], **{k: v for k, v in (body.remote or {}).items() if k == "wg_enabled"}}
        validate(new, interfaces())
        self.file.write_text(json.dumps(new, indent=2), "utf-8")
        os.chmod(self.file, 0o600)
        return new

    def save_wireguard(self, data: bytes):
        text = data.decode("utf-8", "strict")
        if "[Interface]" not in text or "PrivateKey" not in text or "[Peer]" not in text:
            raise NetError("invalid_wireguard_config")
        self.wg_file.write_text(text, "utf-8")
        os.chmod(self.wg_file, 0o600)

    def can_apply(self):
        if not self.helper.exists():
            return False, "not_configured"
        if not shutil.which("nmcli"):
            return False, "no_networkmanager"
        return True, ""

    def apply(self, action: str = "apply") -> dict:
        ok, reason = self.can_apply()
        if not ok:
            raise NetError(reason)
        res = subprocess.run(["sudo", "-n", str(self.helper), action, str(self.file), str(self.wg_file)],
                             capture_output=True, text=True, timeout=90)
        self.last_apply = {"at": time.time(), "action": action, "ok": res.returncode == 0,
                           "output": (res.stdout + res.stderr)[-3000:]}
        if res.returncode != 0:
            raise NetError("apply_failed")
        return self.last_apply

    def ap_active(self) -> Optional[bool]:
        if not shutil.which("nmcli"):
            return None
        try:
            out = subprocess.run(["nmcli", "-t", "-f", "NAME", "connection", "show", "--active"], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.TimeoutExpired):
            return None
        return "talmtijd-ap" in out.split()

    async def internet(self) -> Optional[bool]:
        """Informational only; never required. Cached 30 s."""
        if time.time() - self._inet["checked"] < 30:
            return self._inet["ok"]

        async def probe(host):
            try:
                _, w = await asyncio.wait_for(asyncio.open_connection(host, 53), 1.5)
                w.close()
                return True
            except (OSError, asyncio.TimeoutError):
                return False

        ok = any(await asyncio.gather(probe("1.1.1.1"), probe("8.8.8.8")))
        self._inet = {"ok": ok, "checked": time.time()}
        return ok
