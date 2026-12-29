"""Gestor liviano de timbres IP para Fina Seinen.

- Descubre candidatos locales (ONVIF WS-Discovery, SSDP y, si el usuario lo
  pide, sondeo TCP de la subred).
- Guarda timbres genéricos en ``~/.config/Fina/doorbells.json`` (sin secretos
  en claro en las respuestas de la API).
- Expone snapshot/stream HTTP a través de la API local para que la UI no
  necesite credenciales del dispositivo.
- Los timbres que solo funcionan con una app propietaria (Waydroid/ADB) viven
  exclusivamente en plugins del market: aquí no hay nada de Android/Tuya.
"""
from __future__ import annotations

import concurrent.futures
import ipaddress
import json
import os
import re
import shlex
import socket
import subprocess
import sys
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import unquote, urlparse

CONFIG_FILENAME = "doorbells.json"
PLUGIN_EVENT_HOST = "127.0.0.1"
PLUGIN_EVENT_PORT = 13333
COMMON_SNAPSHOT_PATHS = (
    "/snapshot.jpg",
    "/capture",
    "/image.jpg",
    "/cgi-bin/snapshot.cgi",
    "/ISAPI/Streaming/channels/101/picture",
    "/onvif-http/snapshot",
    "/api/snapshot",
)
ACTIVE_SCAN_PORTS = (554, 8554, 8000, 2020, 8080)
DEVICE_FIELDS = (
    "id", "name", "ip", "mac", "protocol", "snapshot_url", "stream_url",
    "username", "password", "enabled", "notes",
)
_PUBLIC_FIELDS = (
    "id", "name", "ip", "mac", "protocol", "snapshot_url", "stream_url",
    "username", "enabled", "notes", "capabilities",
)

_CONFIG_LOCK = threading.Lock()


class DoorbellError(ValueError):
    """Error controlado para devolver mensajes claros a la UI."""


def get_config_dir() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) / "Fina" if xdg else Path.home() / ".config" / "Fina"
    return base


def get_config_path() -> Path:
    return get_config_dir() / CONFIG_FILENAME


def _empty_config() -> Dict[str, Any]:
    return {"devices": []}


def _read_config(path: Optional[Path] = None) -> Dict[str, Any]:
    path = path or get_config_path()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return _empty_config()
    except Exception:
        return _empty_config()
    if not isinstance(data, dict):
        return _empty_config()
    devices = data.get("devices")
    if not isinstance(devices, list):
        data["devices"] = []
    return data


def _write_config(data: Dict[str, Any], path: Optional[Path] = None) -> None:
    path = path or get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)


def _capabilities(dev: Dict[str, Any]) -> List[str]:
    caps: List[str] = ["ring"]
    if dev.get("snapshot_url"):
        caps.append("snapshot")
    if dev.get("stream_url"):
        caps.append("stream")
    return caps


def public_device(dev: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {k: dev.get(k, "") for k in _PUBLIC_FIELDS if k != "capabilities"}
    out["has_password"] = bool(dev.get("password"))
    out["capabilities"] = _capabilities(dev)
    if not out.get("protocol"):
        out["protocol"] = "generic_ip"
    if out.get("enabled") is None:
        out["enabled"] = True
    if dev.get("id"):
        if dev.get("snapshot_url"):
            out["snapshot_endpoint"] = f"/api/doorbells/{dev['id']}/snapshot"
        if dev.get("stream_url"):
            out["stream_endpoint"] = f"/api/doorbells/{dev['id']}/stream"
        out["ring_webhook"] = f"/api/doorbells/{dev['id']}/ring"
    return out


def list_devices() -> List[Dict[str, Any]]:
    with _CONFIG_LOCK:
        cfg = _read_config()
    return [public_device(d) for d in cfg.get("devices", []) if isinstance(d, dict)]


def get_device(device_id: str, include_secret: bool = False) -> Optional[Dict[str, Any]]:
    with _CONFIG_LOCK:
        cfg = _read_config()
    for dev in cfg.get("devices", []):
        if isinstance(dev, dict) and dev.get("id") == device_id:
            return dict(dev) if include_secret else public_device(dev)
    return None


def _clean_text(value: Any, limit: int = 200) -> str:
    return str(value or "").strip()[:limit]


def _clean_url(value: Any, allowed_schemes: Iterable[str]) -> str:
    url = _clean_text(value, 500)
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme.lower() not in allowed_schemes or not parsed.netloc:
        raise DoorbellError("URL inválida: usá http://, https:// o rtsp:// según corresponda.")
    return url


def _clean_host(value: Any) -> str:
    host = _clean_text(value, 120)
    if not host:
        return ""
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        pass
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,118}", host):
        return host
    raise DoorbellError("IP o host inválido.")


def _clean_mac(value: Any) -> str:
    mac = _clean_text(value, 32).upper().replace("-", ":")
    if not mac:
        return ""
    if not re.fullmatch(r"([0-9A-F]{2}:){5}[0-9A-F]{2}", mac):
        return ""
    return mac


def _clean_protocol(value: Any) -> str:
    proto = _clean_text(value, 32).lower()
    return proto if proto in ("generic_ip", "onvif") else "generic_ip"


def upsert_device(payload: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise DoorbellError("Datos de timbre inválidos.")
    name = _clean_text(payload.get("name")) or "Timbre"
    ip = _clean_host(payload.get("ip"))
    mac = _clean_mac(payload.get("mac"))
    protocol = _clean_protocol(payload.get("protocol"))
    snapshot_url = _clean_url(payload.get("snapshot_url"), ("http", "https"))
    stream_url = _clean_url(payload.get("stream_url"), ("http", "https", "rtsp"))
    username = _clean_text(payload.get("username"), 120)
    notes = _clean_text(payload.get("notes"), 400)
    enabled = bool(payload.get("enabled", True))
    if not ip and not snapshot_url and not stream_url:
        raise DoorbellError("Indicá al menos una IP, URL de snapshot o URL de stream.")

    with _CONFIG_LOCK:
        cfg = _read_config()
        devices: List[Dict[str, Any]] = [d for d in cfg.get("devices", []) if isinstance(d, dict)]
        idx = None
        req_id = _clean_text(payload.get("id"), 80)
        if req_id:
            for i, dev in enumerate(devices):
                if dev.get("id") == req_id:
                    idx = i
                    break
        if idx is None and ip:
            for i, dev in enumerate(devices):
                if dev.get("ip") == ip:
                    idx = i
                    break

        existing = devices[idx] if idx is not None else {}
        dev_id = existing.get("id") or req_id or uuid.uuid4().hex[:12]
        password = existing.get("password", "")
        if "clear_password" in payload and payload.get("clear_password"):
            password = ""
        elif "password" in payload and payload.get("password") not in (None, ""):
            password = str(payload.get("password"))

        device = {
            "id": dev_id,
            "name": name,
            "ip": ip,
            "mac": mac or existing.get("mac", ""),
            "protocol": protocol,
            "snapshot_url": snapshot_url,
            "stream_url": stream_url,
            "username": username,
            "password": password,
            "enabled": enabled,
            "notes": notes,
        }
        if idx is None:
            devices.append(device)
        else:
            devices[idx] = device
        cfg["devices"] = devices
        _write_config(cfg)
    return public_device(device)


def delete_device(device_id: str) -> bool:
    with _CONFIG_LOCK:
        cfg = _read_config()
        before = len(cfg.get("devices", []))
        cfg["devices"] = [
            d for d in cfg.get("devices", [])
            if isinstance(d, dict) and d.get("id") != device_id
        ]
        if len(cfg["devices"]) == before:
            return False
        _write_config(cfg)
    return True


def _local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.5)
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return ""


def _arp_table() -> Dict[str, str]:
    table: Dict[str, str] = {}
    try:
        res = subprocess.run(["ip", "neigh", "show"], capture_output=True, text=True, timeout=3)
        for line in (res.stdout or "").splitlines():
            parts = line.split()
            if not parts:
                continue
            ip = parts[0]
            mac = ""
            for i, token in enumerate(parts):
                if token == "lladdr" and i + 1 < len(parts):
                    mac = parts[i + 1].upper()
                    break
            if mac and re.fullmatch(r"([0-9A-F]{2}:){5}[0-9A-F]{2}", mac):
                table[ip] = mac
    except Exception:
        pass
    if not table:
        try:
            res = subprocess.run(["arp", "-an"], capture_output=True, text=True, timeout=3)
            for line in (res.stdout or "").splitlines():
                m = re.search(r"\((\d+\.\d+\.\d+\.\d+)\)\s+at\s+([0-9a-fA-F:]{17})", line)
                if m:
                    table[m.group(1)] = m.group(2).upper()
        except Exception:
            pass
    return table


def _plugin_matchers() -> List[Dict[str, Any]]:
    """Lee matchers de plugins instalados (sin ejecutar nada)."""
    matchers: List[Dict[str, Any]] = []
    roots = [get_config_dir() / "plugins"]
    try:
        roots.append(Path(__file__).resolve().parent / "plugins")
    except Exception:
        pass
    try:
        import yaml  # type: ignore
    except Exception:
        return matchers
    seen: set[str] = set()
    for root in roots:
        if not root.exists():
            continue
        patterns = ("plugin.yaml", "*/*/*/plugin.yaml", "*/*/plugin.yaml", "*/plugin.yaml")
        for pat in patterns:
            for yml in root.glob(pat):
                try:
                    key = str(yml.resolve())
                    if key in seen:
                        continue
                    seen.add(key)
                    with open(yml, "r", encoding="utf-8") as fh:
                        data = yaml.safe_load(fh) or {}
                    if not isinstance(data, dict):
                        continue
                    disc = data.get("discovery") or data.get("doorbell_discovery")
                    if not isinstance(disc, dict):
                        continue
                    ouis = [str(o).upper() for o in (disc.get("ouis") or []) if o]
                    ports = [int(p) for p in (disc.get("ports") or []) if str(p).isdigit()]
                    if ouis or ports:
                        matchers.append({
                            "plugin": _clean_text(data.get("name") or yml.parent.name, 80),
                            "version": _clean_text(data.get("version"), 40),
                            "ouis": ouis,
                            "ports": ports,
                        })
                except Exception:
                    continue
    return matchers


def list_doorbell_plugins() -> List[Dict[str, Any]]:
    """Metadatos de plugins de timbre instalados y estado de su runtime."""
    plugins: List[Dict[str, Any]] = []
    try:
        import yaml  # type: ignore
    except Exception:
        yaml = None  # type: ignore
    roots = [get_config_dir() / "plugins"]
    try:
        roots.append(Path(__file__).resolve().parent / "plugins")
    except Exception:
        pass
    seen: set[str] = set()
    for root in roots:
        if not root.exists():
            continue
        for yml in list(root.glob("plugin.yaml")) + list(root.glob("*/*/*/plugin.yaml")) + list(root.glob("*/*/plugin.yaml")) + list(root.glob("*/plugin.yaml")):
            try:
                key = str(yml.resolve())
                if key in seen:
                    continue
                seen.add(key)
                data: Dict[str, Any] = {}
                if yaml is not None:
                    with open(yml, "r", encoding="utf-8") as fh:
                        data = yaml.safe_load(fh) or {}
                if not isinstance(data, dict):
                    continue
                info = data.get("doorbell")
                if not isinstance(info, dict):
                    continue
                item: Dict[str, Any] = {
                    "name": _clean_text(data.get("name") or yml.parent.name, 80),
                    "version": _clean_text(data.get("version"), 40),
                    "runtime": _clean_text(info.get("runtime") or "app", 40),
                    "installed": True,
                    "path": str(yml.parent),
                }
                status_script = _clean_text(info.get("status_script"), 120)
                if status_script:
                    script = (yml.parent / status_script).resolve()
                    try:
                        script.relative_to(yml.parent.resolve())
                        if script.is_file():
                            res = subprocess.run(
                                [sys.executable, str(script), "--status"],
                                cwd=str(yml.parent), capture_output=True, text=True, timeout=8,
                            )
                            stdout = (res.stdout or "").strip().splitlines()
                            payload = None
                            for line in reversed(stdout):
                                line = line.strip()
                                if line.startswith("{") and line.endswith("}"):
                                    try:
                                        payload = json.loads(line)
                                        break
                                    except Exception:
                                        continue
                            if isinstance(payload, dict):
                                item["runtime_status"] = payload
                            else:
                                item["runtime_status"] = {"state": "unknown", "detail": (res.stdout or res.stderr or "")[-300:]}
                    except Exception as exc:
                        item["runtime_status"] = {"state": "unknown", "detail": str(exc)}
                plugins.append(item)
            except Exception:
                continue
    return plugins


ALLOWED_PLUGIN_HOOKS = ("hangup_script", "liveview_script", "monitor_script")


def run_plugin_hook(hook: str = "hangup_script", extra_args: Optional[List[str]] = None) -> Dict[str, Any]:
    """Ejecuta un hook declarado por un plugin de timbre instalado.

    El core sólo conoce el contrato genérico de ``plugin.yaml`` (bloque
    ``doorbell``); no necesita saber si el plugin usa Waydroid, ADB u otra app.
    """
    hook = _clean_text(hook, 40) or "hangup_script"
    if hook not in ALLOWED_PLUGIN_HOOKS:
        raise DoorbellError("Hook de plugin inválido.")
    try:
        import yaml  # type: ignore
    except Exception:
        return {"started": False, "detail": "PyYAML no disponible."}
    roots = [get_config_dir() / "plugins"]
    try:
        roots.append(Path(__file__).resolve().parent / "plugins")
    except Exception:
        pass
    seen: set[str] = set()
    for root in roots:
        if not root.exists():
            continue
        for yml in list(root.glob("plugin.yaml")) + list(root.glob("*/*/*/plugin.yaml")) + list(root.glob("*/*/plugin.yaml")) + list(root.glob("*/plugin.yaml")):
            try:
                key = str(yml.resolve())
                if key in seen:
                    continue
                seen.add(key)
                with open(yml, "r", encoding="utf-8") as fh:
                    data = yaml.safe_load(fh) or {}
                if not isinstance(data, dict):
                    continue
                info = data.get("doorbell")
                if not isinstance(info, dict):
                    continue
                raw_script = str(info.get(hook) or "").strip()
                if not raw_script:
                    continue
                parts = shlex.split(raw_script)
                if not parts:
                    continue
                script = (yml.parent / parts[0]).resolve()
                script.relative_to(yml.parent.resolve())
                if not script.is_file():
                    continue
                cmd = [sys.executable, str(script), *parts[1:], *(extra_args or [])]
                subprocess.Popen(
                    cmd, cwd=str(yml.parent), stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, start_new_session=True,
                )
                return {
                    "started": True,
                    "hook": hook,
                    "plugin": _clean_text(data.get("name") or yml.parent.name, 80),
                }
            except Exception:
                continue
    return {"started": False, "hook": hook, "detail": "Ningún plugin de timbre declaró ese hook."}


def _onvif_discover(timeout: float = 2.0) -> Dict[str, Dict[str, Any]]:
    found: Dict[str, Dict[str, Any]] = {}
    probe = f'''<?xml version="1.0" encoding="UTF-8"?>
<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope"
 xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing"
 xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery"
 xmlns:dn="http://www.onvif.org/ver10/network/wsdl">
 <e:Header>
  <w:MessageID>uuid:{uuid.uuid4()}</w:MessageID>
  <w:To e:mustUnderstand="true">urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>
  <w:Action e:mustUnderstand="true">http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action>
 </e:Header>
 <e:Body>
  <d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe>
 </e:Body>
</e:Envelope>'''
    xml_payload = probe.encode("utf-8")
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        sock.settimeout(0.3)
        try:
            sock.sendto(xml_payload, ("239.255.255.250", 3702))
        except OSError:
            sock.close()
            return found
        deadline = time.time() + max(0.5, timeout)
        while time.time() < deadline:
            try:
                data, addr = sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                break
            info = _parse_onvif_response(data)
            if not info:
                continue
            ip = info.get("ip") or addr[0]
            found[ip] = info
            found[ip]["ip"] = ip
        sock.close()
    except Exception:
        pass
    return found


def _parse_onvif_response(data: bytes) -> Optional[Dict[str, Any]]:
    try:
        root = ET.fromstring(data)
    except Exception:
        return None
    values: Dict[str, str] = {}
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag in ("XAddrs", "Scopes", "Types") and elem.text:
            values[tag] = (values.get(tag, "") + " " + elem.text).strip()
    xaddrs = values.get("XAddrs", "")
    if not xaddrs:
        return None
    host = ""
    for url in xaddrs.split():
        try:
            parsed = urlparse(url if "://" in url else f"http://{url}")
            candidate = parsed.hostname or ""
            if not candidate:
                continue
            ipaddress.ip_address(candidate)
            host = candidate
            break
        except Exception:
            try:
                parsed = urlparse(url if "://" in url else f"http://{url}")
                if parsed.hostname:
                    host = socket.gethostbyname(parsed.hostname)
                    break
            except Exception:
                continue
    name = ""
    scopes_raw = values.get("Scopes", "")
    for scope in scopes_raw.split():
        if "/name/" in scope:
            name = unquote(scope.split("/name/", 1)[1])
            break
    return {
        "ip": host,
        "xaddrs": xaddrs[:500],
        "scopes": scopes_raw[:500],
        "name": _clean_text(name, 80),
        "protocol": "onvif",
        "source": "onvif",
        "detected_protocols": ["onvif"],
    }


def _ssdp_discover(timeout: float = 1.5) -> Dict[str, Dict[str, Any]]:
    found: Dict[str, Dict[str, Any]] = {}
    msg = (
        "M-SEARCH * HTTP/1.1\r\n"
        "HOST: 239.255.255.250:1900\r\n"
        'MAN: "ssdp:discover"\r\n'
        "MX: 1\r\n"
        "ST: urn:schemas-upnp-org:device:Basic:1\r\n\r\n"
    ).encode("ascii")
    keywords = ("onvif", "camera", "doorbell", "intercom", "videophone", "camara", "timbre")
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        sock.settimeout(0.3)
        sock.sendto(msg, ("239.255.255.250", 1900))
        deadline = time.time() + max(0.5, timeout)
        while time.time() < deadline:
            try:
                data, addr = sock.recvfrom(8192)
            except socket.timeout:
                continue
            except OSError:
                break
            text = data.decode("utf-8", errors="ignore")
            lower = text.lower()
            if not any(k in lower for k in keywords):
                continue
            host = addr[0]
            m = re.search(r"(?im)^LOCATION:\s*(\S+)", text)
            if m:
                try:
                    parsed = urlparse(m.group(1))
                    if parsed.hostname:
                        ipaddress.ip_address(parsed.hostname)
                        host = parsed.hostname
                except Exception:
                    pass
            found[host] = {
                "ip": host,
                "source": "ssdp",
                "protocol": "generic_ip",
                "detected_protocols": ["ssdp"],
                "location": m.group(1) if m else "",
            }
        sock.close()
    except Exception:
        pass
    return found


def _tcp_probe(ip: str, port: int, timeout: float) -> Optional[int]:
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return port
    except OSError:
        return None


def _active_scan(ports: Iterable[int] = ACTIVE_SCAN_PORTS, timeout: float = 0.25) -> Dict[str, List[int]]:
    local_ip = _local_ip()
    if not local_ip:
        return {}
    try:
        iface = ipaddress.IPv4Interface(f"{local_ip}/24")
    except Exception:
        return {}
    net = iface.network
    hosts = [str(h) for h in net.hosts() if str(h) != local_ip]
    found: Dict[str, List[int]] = {}
    port_list = tuple(ports)

    def probe_host(host: str) -> Tuple[str, List[int]]:
        opened: List[int] = []
        for port in port_list:
            if _tcp_probe(host, port, timeout) is not None:
                opened.append(port)
        return host, opened

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=48) as pool:
            for host, opened in pool.map(probe_host, hosts):
                if opened:
                    found[host] = opened
    except Exception:
        pass
    return found


def discover(active: bool = False, timeout: float = 2.0) -> Dict[str, Any]:
    """Busca candidatos a timbre IP en la red local.

    ``active=True`` hace además un sondeo TCP explícito a la subred /24.
    """
    local_ip = _local_ip()
    arp = _arp_table()
    matchers = _plugin_matchers()
    existing_by_ip = {d.get("ip"): d for d in _read_config().get("devices", []) if isinstance(d, dict) and d.get("ip")}

    onvif = _onvif_discover(timeout=min(3.0, max(0.5, timeout)))
    ssdp = _ssdp_discover(timeout=min(2.0, max(0.5, timeout)))
    active_ports = _active_scan() if active else {}

    evidence: Dict[str, Dict[str, Any]] = {}
    for ip, info in onvif.items():
        if ip:
            evidence[ip] = dict(info)
    for ip, info in ssdp.items():
        if ip and ip not in evidence:
            evidence[ip] = dict(info)
    for ip, ports in active_ports.items():
        entry = evidence.setdefault(ip, {
            "ip": ip, "protocol": "generic_ip", "source": "active_scan",
            "detected_protocols": [],
        })
        entry["ports"] = ports
        if any(p in (554, 8554) for p in ports):
            entry["detected_protocols"] = sorted(set(entry.get("detected_protocols", []) + ["rtsp"]))
        if 8000 in ports or 2020 in ports:
            entry["detected_protocols"] = sorted(set(entry.get("detected_protocols", []) + ["http"]))

    # Matchers de plugins instalados (p. ej. OUI de timbres con app).
    for ip, mac in arp.items():
        for matcher in matchers:
            if any(mac.startswith(oui) for oui in matcher.get("ouis", [])):
                entry = evidence.setdefault(ip, {
                    "ip": ip, "protocol": "app", "source": "plugin_matcher",
                    "detected_protocols": [],
                })
                entry["protocol"] = "app"
                entry["needs_plugin"] = True
                entry["suggested_plugin"] = matcher.get("plugin", "")
                entry["suggested_plugin_version"] = matcher.get("version", "")

    for port in ACTIVE_SCAN_PORTS:
        for matcher in matchers:
            if port in matcher.get("ports", []):
                for ip, ports in active_ports.items():
                    if port in ports:
                        entry = evidence.setdefault(ip, {"ip": ip, "protocol": "app", "source": "plugin_matcher"})
                        entry["protocol"] = "app"
                        entry["needs_plugin"] = True
                        entry["suggested_plugin"] = matcher.get("plugin", "")

    candidates: List[Dict[str, Any]] = []
    for ip, raw in evidence.items():
        if not ip or ip == local_ip:
            continue
        dev = dict(raw)
        dev["ip"] = ip
        dev["mac"] = arp.get(ip, "")
        dev.setdefault("protocol", "generic_ip")
        dev.setdefault("source", "network")
        dev.setdefault("detected_protocols", [])
        dev.setdefault("needs_plugin", dev.get("protocol") == "app")
        dev.setdefault("name", dev.get("name") or f"Timbre en {ip}")
        existing = existing_by_ip.get(ip)
        dev["configured"] = bool(existing)
        if existing:
            dev["existing_id"] = existing.get("id", "")
            dev["existing_name"] = existing.get("name", "")
        # No exponer datos internos innecesarios.
        for key in ("xaddrs", "scopes", "location"):
            if key in dev and not dev[key]:
                dev.pop(key, None)
        candidates.append(dev)
    candidates.sort(key=lambda d: (not d.get("configured"), d.get("protocol") != "onvif", d.get("ip", "")))
    return {
        "candidates": candidates,
        "scanned_at": time.time(),
        "active": bool(active),
        "local_ip": local_ip,
        "plugins": list_doorbell_plugins(),
    }


def _requests():
    import requests  # import diferido para no cargar requests en el import base
    return requests


def fetch_snapshot(device: Dict[str, Any], timeout: float = 6.0) -> Tuple[bytes, str]:
    url = _clean_url(device.get("snapshot_url"), ("http", "https"))
    if not url:
        raise DoorbellError("Este timbre no tiene URL de snapshot configurada.")
    auth = None
    if device.get("username"):
        auth = (device.get("username", ""), device.get("password", ""))
    try:
        res = _requests().get(url, auth=auth, timeout=timeout)
    except Exception as exc:
        raise DoorbellError(f"No se pudo obtener la imagen: {exc}") from exc
    if res.status_code >= 400:
        raise DoorbellError(f"El timbre respondió HTTP {res.status_code}.")
    ctype = res.headers.get("Content-Type", "image/jpeg").split(";")[0].strip() or "image/jpeg"
    if len(res.content) > 15 * 1024 * 1024:
        raise DoorbellError("La imagen del timbre es demasiado grande.")
    return res.content, ctype


def _url_ok(url: str, auth: Optional[Tuple[str, str]], timeout: float = 2.5) -> bool:
    try:
        res = _requests().get(url, auth=auth, timeout=timeout, stream=True)
        try:
            ctype = (res.headers.get("Content-Type") or "").lower()
            if res.status_code >= 400:
                return False
            if "image" in ctype or "multipart" in ctype or "octet-stream" in ctype:
                return True
            chunk = next(res.iter_content(32), b"")
            return chunk.startswith((b"\xff\xd8", b"\x89PNG", b"GIF8", b"RIFF"))
        finally:
            res.close()
    except Exception:
        return False


def probe_snapshot(device_id: str, extra_paths: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """Prueba rutas comunes de snapshot y guarda la primera que responda imagen."""
    dev = get_device(device_id, include_secret=True)
    if not dev:
        raise DoorbellError("Timbre no encontrado.")
    urls: List[str] = []
    if dev.get("snapshot_url"):
        urls.append(dev["snapshot_url"])
    host = dev.get("ip") or ""
    if host:
        base = f"http://{host}"
        if host and not str(host).startswith(("http://", "https://")):
            for path in tuple(extra_paths or ()) + COMMON_SNAPSHOT_PATHS:
                urls.append(f"{base}{path}")
    auth = (dev.get("username", ""), dev.get("password", "")) if dev.get("username") else None
    tried: List[str] = []
    seen: set[str] = set()
    for url in urls:
        if url in seen:
            continue
        seen.add(url)
        tried.append(url)
        if _url_ok(url, auth):
            with _CONFIG_LOCK:
                cfg = _read_config()
                for item in cfg.get("devices", []):
                    if isinstance(item, dict) and item.get("id") == device_id:
                        item["snapshot_url"] = url
                        _write_config(cfg)
                        return {"device": public_device(item), "found": True, "snapshot_url": url, "tried": tried}
            break
    return {"device": public_device(dev), "found": False, "snapshot_url": "", "tried": tried}


def _panel_payload(dev: Dict[str, Any], manual: bool = False) -> Dict[str, Any]:
    pub = public_device(dev)
    payload = {
        "device_id": pub.get("id", ""),
        "name": pub.get("name") or "Timbre",
        "source": "generic",
        "manual": bool(manual),
        "capabilities": pub.get("capabilities", []),
        "snapshot_endpoint": pub.get("snapshot_endpoint", ""),
        "stream_endpoint": pub.get("stream_endpoint", "") if dev.get("stream_url") else "",
    }
    return payload


def notify_plugin_integration(event_name: str, payload: Dict[str, Any]) -> bool:
    """Envía un evento al proceso cerebro (FinaPluginIntegration, UDP 13333)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            msg = json.dumps({"type": "event", "name": event_name, "payload": payload})
            sock.sendto(msg.encode("utf-8"), (PLUGIN_EVENT_HOST, PLUGIN_EVENT_PORT))
        return True
    except Exception:
        return False


def trigger_ring(device_id: Optional[str] = None, manual: bool = False) -> Dict[str, Any]:
    """Dispara un timbre configurado (webhook local o botón de prueba)."""
    if device_id:
        dev = get_device(device_id, include_secret=True)
        if not dev:
            raise DoorbellError("Timbre no encontrado.")
        if not dev.get("enabled", True):
            raise DoorbellError("El timbre está deshabilitado.")
        payload = _panel_payload(dev, manual=manual)
    else:
        # Sin id: usar el primer timbre habilitado (para comandos de voz).
        with _CONFIG_LOCK:
            cfg = _read_config()
        enabled = [d for d in cfg.get("devices", []) if isinstance(d, dict) and d.get("enabled", True)]
        if not enabled:
            raise DoorbellError("No hay timbres configurados.")
        payload = _panel_payload(enabled[0], manual=manual)
    payload["ring_id"] = uuid.uuid4().hex[:10]
    notify_plugin_integration("doorbell-ring", payload)
    return payload


def show_panel_for_device(device_id: Optional[str] = None, manual: bool = True) -> Dict[str, Any]:
    """Payload para abrir el panel sin simular un toque (comando de voz)."""
    if device_id:
        dev = get_device(device_id, include_secret=True)
        if not dev:
            raise DoorbellError("Timbre no encontrado.")
        return _panel_payload(dev, manual=manual)
    with _CONFIG_LOCK:
        cfg = _read_config()
    enabled = [d for d in cfg.get("devices", []) if isinstance(d, dict) and d.get("enabled", True)]
    if not enabled:
        raise DoorbellError("No hay timbres configurados.")
    return _panel_payload(enabled[0], manual=manual)


def device_status(device_id: str) -> Dict[str, Any]:
    dev = get_device(device_id, include_secret=True)
    if not dev:
        raise DoorbellError("Timbre no encontrado.")
    ip = dev.get("ip") or ""
    online = False
    if ip:
        try:
            res = subprocess.run(["ping", "-c", "1", "-W", "1", ip], capture_output=True, timeout=2.5)
            online = res.returncode == 0
        except Exception:
            online = False
    return {"device": public_device(dev), "online": online}
