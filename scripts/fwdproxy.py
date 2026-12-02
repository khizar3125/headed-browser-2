#!/usr/bin/env python3
"""Local CONNECT forwarder (LOCAL TEST ONLY — recreated Fix 20).

Listens on 127.0.0.1:8888. Chrome rejects auth-bearing proxy URLs, so
this forwards Chrome's CONNECT requests to the VM egress proxy, adding
Proxy-Authorization from the credentials in the env proxy URL
(https_proxy / HTTPS_PROXY). Credentials come from the environment
only and are NEVER logged. Stdlib only.

Start: setsid nohup python3 /tmp/fwdproxy.py >/tmp/fwdproxy.log 2>&1 < /dev/null &
"""
import base64
import os
import socket
import threading
import urllib.parse

LISTEN = ("127.0.0.1", 8888)


def upstream():
    url = (os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
           or os.environ.get("http_proxy") or os.environ.get("HTTP_PROXY")
           or "")
    p = urllib.parse.urlparse(url)
    auth = None
    if p.username:
        raw = (f"{urllib.parse.unquote(p.username)}:"
               f"{urllib.parse.unquote(p.password or '')}")
        auth = "Basic " + base64.b64encode(raw.encode()).decode()
    return (p.hostname, p.port or 8080), auth


def _pump(src, dst):
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass
    finally:
        try:
            dst.shutdown(socket.SHUT_WR)
        except OSError:
            pass


def relay(a, b):
    t1 = threading.Thread(target=_pump, args=(a, b), daemon=True)
    t2 = threading.Thread(target=_pump, args=(b, a), daemon=True)
    t1.start()
    t2.start()
    t1.join()
    t2.join()


def handle(client):
    up = None
    try:
        req = b""
        while b"\r\n\r\n" not in req:
            chunk = client.recv(65536)
            if not chunk:
                return
            req += chunk
        head, _, _ = req.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        method, target, _ver = lines[0].split(" ", 2)
        (host, port), auth = upstream()
        up = socket.create_connection((host, port), timeout=30)
        if method.upper() == "CONNECT":
            out = f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n"
            if auth:
                out += f"Proxy-Authorization: {auth}\r\n"
            out += "Proxy-Connection: keep-alive\r\n\r\n"
            up.sendall(out.encode("latin-1"))
            resp = b""
            while b"\r\n\r\n" not in resp:
                chunk = up.recv(65536)
                if not chunk:
                    return
                resp += chunk
            idx = resp.index(b"\r\n\r\n")
            status = resp.split(b"\r\n", 1)[0]
            if b"200" not in status:
                client.sendall(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
                return
            client.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            rest = resp[idx + 4:]
            if rest:
                client.sendall(rest)
            relay(client, up)
        else:
            # Plain HTTP absolute-form request: forward headers + auth.
            out = lines[0] + "\r\n"
            for ln in lines[1:]:
                if ln.lower().startswith("proxy-authorization:"):
                    continue
                out += ln + "\r\n"
            if auth:
                out += f"Proxy-Authorization: {auth}\r\n"
            out += "\r\n"
            up.sendall(out.encode("latin-1"))
            relay(client, up)
    except Exception:
        pass
    finally:
        try:
            client.close()
        except OSError:
            pass
        if up is not None:
            try:
                up.close()
            except OSError:
                pass


def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(LISTEN)
    srv.listen(50)
    print(f"[fwdproxy] listening on {LISTEN[0]}:{LISTEN[1]}", flush=True)
    while True:
        client, _ = srv.accept()
        threading.Thread(target=handle, args=(client,), daemon=True).start()


if __name__ == "__main__":
    main()
