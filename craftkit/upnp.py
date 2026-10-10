"""UPnP: ask the home router to forward a port to this PC, without logging in to the router.

Pure Python: find the router with SSDP, then call its WANIPConnection service with SOAP.

Command line (from the CraftKit folder):
    python -m craftkit.upnp status            (read-only: finds the router and its public address)
    python -m craftkit.upnp open 25565
    python -m craftkit.upnp close 25565
"""
import argparse
import re
import socket
import urllib.request
from urllib.parse import urljoin
from xml.etree import ElementTree

SSDP = ("239.255.255.250", 1900)
SERVICES = ("urn:schemas-upnp-org:service:WANIPConnection:2", "urn:schemas-upnp-org:service:WANIPConnection:1",
            "urn:schemas-upnp-org:service:WANPPPConnection:1")
SEARCH = ("urn:schemas-upnp-org:device:InternetGatewayDevice:2", "urn:schemas-upnp-org:device:InternetGatewayDevice:1", *SERVICES)


class NoRouter(Exception):
    pass


def local_ip():
    """This PC's address on the home network."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))                   # no packet is sent; this only picks the outgoing interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def discover(timeout=2.5):
    """(control URL, service type) of the router's port-mapping service. Raises NoRouter when none answers."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        try:
            sock.bind((local_ip(), 0))
        except OSError:
            pass
        for st in SEARCH:
            msg = f'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 2\r\nST: {st}\r\n\r\n'
            sock.sendto(msg.encode(), SSDP)
        seen = []
        while True:
            try:
                data, _ = sock.recvfrom(4096)
            except (socket.timeout, OSError):
                break
            m = re.search(rb"(?im)^location:\s*(\S+)", data)
            if m and m.group(1).decode() not in seen:
                seen.append(m.group(1).decode())
    finally:
        sock.close()
    for location in seen:
        try:
            with urllib.request.urlopen(location, timeout=5) as r:
                xml = r.read()
            root = ElementTree.fromstring(xml)
        except Exception:
            continue
        for svc in root.iter("{urn:schemas-upnp-org:device-1-0}service"):
            kind = svc.findtext("{urn:schemas-upnp-org:device-1-0}serviceType") or ""
            control = svc.findtext("{urn:schemas-upnp-org:device-1-0}controlURL")
            if kind in SERVICES and control:
                return urljoin(location, control), kind
    raise NoRouter("No router answered. UPnP may be switched off in the router, or this network doesn't allow it.")


def _soap(control, service, action, args):
    body = "".join(f"<{k}>{v}</{k}>" for k, v in args.items())
    envelope = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
                f'<u:{action} xmlns:u="{service}">{body}</u:{action}></s:Body></s:Envelope>')
    req = urllib.request.Request(control, envelope.encode(), {"Content-Type": 'text/xml; charset="utf-8"',
                                                             "SOAPAction": f'"{service}#{action}"'})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        m = re.search(r"<errorDescription>([^<]*)</errorDescription>", text)
        code = re.search(r"<errorCode>(\d+)</errorCode>", text)
        raise OSError(f"The router refused ({m.group(1) if m else 'error'} {code.group(1) if code else e.code})")


def external_ip(router=None):
    control, service = router or discover()
    m = re.search(r"<NewExternalIPAddress>([^<]*)<", _soap(control, service, "GetExternalIPAddress", {}))
    return m.group(1) if m else ""


def open_port(port, description="CraftKit Minecraft server", router=None):
    """Forward the TCP port on the router to the same port on this PC. Returns the router's public address."""
    control, service = router or discover()
    _soap(control, service, "AddPortMapping", {
        "NewRemoteHost": "", "NewExternalPort": int(port), "NewProtocol": "TCP", "NewInternalPort": int(port),
        "NewInternalClient": local_ip(), "NewEnabled": 1, "NewPortMappingDescription": description, "NewLeaseDuration": 0})
    return external_ip((control, service))


def close_port(port, router=None):
    control, service = router or discover()
    _soap(control, service, "DeletePortMapping", {"NewRemoteHost": "", "NewExternalPort": int(port), "NewProtocol": "TCP"})


def mapping(port, router=None):
    """The LAN address the router forwards this TCP port to, or "" when it isn't forwarded."""
    control, service = router or discover()
    try:
        got = _soap(control, service, "GetSpecificPortMappingEntry", {"NewRemoteHost": "", "NewExternalPort": int(port), "NewProtocol": "TCP"})
    except OSError:
        return ""
    m = re.search(r"<NewInternalClient>([^<]*)<", got)
    return m.group(1) if m else ""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("status", "open", "close"))
    ap.add_argument("port", nargs="?", type=int, default=25565)
    a = ap.parse_args()
    try:
        router = discover()
    except NoRouter as e:
        print("this PC:", local_ip(), "|", e)
        return
    if a.cmd == "status":
        print("this PC:", local_ip(), "| router service:", router[1].rsplit(":", 2)[-2], "| public address:", external_ip(router),
              f"| port {a.port} goes to:", mapping(a.port, router) or "nowhere")
    elif a.cmd == "open":
        print("open; public address:", open_port(a.port, router=router))
    else:
        close_port(a.port, router)
        print("closed")


if __name__ == "__main__":
    main()
