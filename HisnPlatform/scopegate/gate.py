"""HISN scope gate: the only way out of the scan network.

ZAP sits on a Docker network with no route to the internet. Its one upstream proxy
is this gate, which lets a connection out only when, before any byte reaches the
target:

* a run's scope is open (the worker opens it with the pinned addresses, and closes
  it when the run ends; an open scope also expires on its own),
* the request is a CONNECT to a signed host on an allowed port (443),
* the host still resolves to an address pinned when the run started, and that
  address is public (no DNS rebinding, no private networks),
* the TLS ClientHello names the same host (SNI), so a tunnel opened for one host
  cannot be reused for another.

The gate then connects to the pinned address itself; it never re-resolves on
ZAP's behalf. Everything else is refused and logged, and the worker reads the log.

Standard library only. Run: GATE_KEY=... python gate.py
"""
import asyncio
import hmac
import ipaddress
import json
import logging
import os
import socket
import time
from collections import deque
from urllib.parse import parse_qs, urlsplit

log = logging.getLogger("scopegate")

MAX_HEADER = 8192
MAX_CONNECTIONS = 32
CONNECT_TIMEOUT = 10
IDLE_TIMEOUT = 60
MAX_TTL = 6 * 3600
MAX_EVENTS = 5000


class Blocked(Exception):
    def __init__(self, reason, address=""):
        super().__init__(reason)
        self.reason = reason
        self.address = address


def normalise(host):
    return host.strip().rstrip(".").lower()


def server_name(hello):
    """The SNI host name in a TLS ClientHello record, or "" if there is none or the record is malformed."""
    try:
        if len(hello) < 5 or hello[0] != 0x16:
            return ""
        body = hello[5:5 + int.from_bytes(hello[3:5], "big")]
        if not body or body[0] != 0x01:
            return ""
        i = 4 + 2 + 32  # handshake header, client version, random
        i += 1 + body[i]  # session id
        i += 2 + int.from_bytes(body[i:i + 2], "big")  # cipher suites
        i += 1 + body[i]  # compression methods
        end = i + 2 + int.from_bytes(body[i:i + 2], "big")
        i += 2
        while i + 4 <= end:
            kind = int.from_bytes(body[i:i + 2], "big")
            size = int.from_bytes(body[i + 2:i + 4], "big")
            data = body[i + 4:i + 4 + size]
            if kind == 0 and len(data) >= 5 and data[2] == 0:  # server_name, host_name entry
                length = int.from_bytes(data[3:5], "big")
                return normalise(data[5:5 + length].decode("ascii"))
            i += 4 + size
    except (IndexError, UnicodeDecodeError):
        return ""
    return ""


async def system_resolve(host, port):
    loop = asyncio.get_running_loop()
    answers = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return {answer[4][0] for answer in answers}


class Gate:
    def __init__(self, key, *, ports=(443,), resolve=system_resolve, public_only=True, clock=time.monotonic):
        if len(key) < 16:
            raise ValueError("GATE_KEY must be at least 16 characters")
        self.key = key.encode()
        self.ports = frozenset(ports)
        self.resolve = resolve
        self.public_only = public_only
        self.clock = clock
        self.scopes = {}  # run id -> {"hosts": {host: frozenset(addresses)}, "expires": t}
        self.events = deque(maxlen=MAX_EVENTS)
        self.counter = 0
        self.slots = asyncio.Semaphore(MAX_CONNECTIONS)

    # ------------------------------------------------------------ scope
    def open_scope(self, run, hosts, ttl):
        clean = {}
        for host, addresses in hosts.items():
            pinned = frozenset(str(ipaddress.ip_address(value)) for value in addresses)
            if not pinned:
                raise ValueError("every host needs at least one pinned address")
            if self.public_only and not all(ipaddress.ip_address(a).is_global for a in pinned):
                raise ValueError("pinned addresses must be public")
            clean[normalise(host)] = pinned
        self.scopes[str(run)] = {"hosts": clean, "expires": self.clock() + max(1, min(int(ttl), MAX_TTL))}

    def close_scope(self, run):
        return self.scopes.pop(str(run), None) is not None

    def live_scopes(self):
        now = self.clock()
        for run in [run for run, scope in self.scopes.items() if scope["expires"] <= now]:
            del self.scopes[run]
        return self.scopes

    def find(self, host):
        for run, scope in self.live_scopes().items():
            if host in scope["hosts"]:
                return run, scope["hosts"][host]
        return None, None

    def note(self, run, host, port, decision, reason="", address=""):
        self.counter += 1
        self.events.append({"n": self.counter, "run": run or "", "host": host[:253], "port": port,
                            "address": address, "decision": decision, "reason": reason, "at": time.time()})
        log.info("%s %s:%s run=%s %s %s", decision, host, port, run or "-", reason, address)

    # ------------------------------------------------------------ decisions
    async def admit(self, host, port):
        """Return (run, address) for a CONNECT that may go out, or raise Blocked."""
        if port not in self.ports:
            raise Blocked("port")
        run, pinned = self.find(host)
        if run is None:
            raise Blocked("host")
        try:
            current = await asyncio.wait_for(self.resolve(host, port), CONNECT_TIMEOUT)
        except (OSError, asyncio.TimeoutError):
            raise Blocked("dns") from None
        usable = sorted(set(current) & pinned)
        if not usable:
            changed = sorted(set(current) - pinned)
            raise Blocked("dns", changed[0] if changed else "")
        address = usable[0]
        if self.public_only and not ipaddress.ip_address(address).is_global:
            raise Blocked("private", address)
        return run, address

    # ------------------------------------------------------------ proxy
    async def handle_proxy(self, reader, writer):
        async with self.slots:
            try:
                await self._proxy(reader, writer)
            except (ConnectionError, asyncio.IncompleteReadError, asyncio.TimeoutError, asyncio.LimitOverrunError):
                pass
            finally:
                writer.close()

    async def _proxy(self, reader, writer):
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), IDLE_TIMEOUT)
        if len(head) > MAX_HEADER:
            return await self._refuse(writer, 431, "", 0, "header")
        line = head.split(b"\r\n", 1)[0].decode("latin-1")
        parts = line.split(" ")
        if len(parts) != 3 or parts[0] != "CONNECT":
            target = urlsplit(parts[1]) if len(parts) > 1 else None
            host = normalise((target.hostname or "") if target else "")
            run, _ = self.find(host)
            if run is not None and target.scheme == "http" and target.port in (None, 80):
                # A plain-HTTP link on a signed host. Nothing leaves, and it is not a scope breach: only HTTPS
                # is tested, so skip it without stopping the run.
                self.note(run, host, 80, "skipped", "http")
                writer.write(b"HTTP/1.1 403 HTTPS only\r\nContent-Length: 0\r\n\r\n")
                return await writer.drain()
            return await self._refuse(writer, 405, host, 0, "method", run=run)
        authority = parts[1]
        host, _, port_text = authority.rpartition(":")
        host = normalise(host.strip("[]"))
        if not host or not port_text.isdigit():
            return await self._refuse(writer, 400, host, 0, "target")
        port = int(port_text)
        try:
            run, address = await self.admit(host, port)
        except Blocked as blocked:
            run, _ = self.find(host)
            return await self._refuse(writer, 403, host, port, blocked.reason, blocked.address, run)

        writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        await writer.drain()
        hello = await asyncio.wait_for(self._client_hello(reader), IDLE_TIMEOUT)
        sni = server_name(hello)
        if sni != host:
            self.note(run, host, port, "blocked", "sni", sni[:253])
            return
        # The scope may have closed while we waited for the ClientHello.
        if self.find(host)[0] is None:
            self.note(run, host, port, "blocked", "host")
            return
        try:
            up_reader, up_writer = await asyncio.wait_for(asyncio.open_connection(address, port), CONNECT_TIMEOUT)
        except (OSError, asyncio.TimeoutError):
            self.note(run, host, port, "failed", "connect", address)
            return
        self.note(run, host, port, "allowed", "", address)
        up_writer.write(hello)
        await asyncio.gather(self._pipe(reader, up_writer), self._pipe(up_reader, writer))

    @staticmethod
    async def _client_hello(reader):
        """The whole first TLS record, however many TCP segments it arrives in."""
        header = await reader.readexactly(5)
        size = int.from_bytes(header[3:5], "big")
        if header[0] != 0x16 or size > 16384:
            return header
        return header + await reader.readexactly(size)

    async def _pipe(self, source, sink):
        try:
            while True:
                data = await asyncio.wait_for(source.read(65536), IDLE_TIMEOUT)
                if not data:
                    break
                sink.write(data)
                await sink.drain()
        except (ConnectionError, asyncio.TimeoutError):
            pass
        finally:
            sink.close()

    async def _refuse(self, writer, status, host, port, reason, address="", run=None):
        self.note(run, host or "invalid", port, "blocked", reason, address)
        writer.write(f"HTTP/1.1 {status} Refused by HISN scope gate\r\nContent-Length: 0\r\n\r\n".encode())
        await writer.drain()

    # ------------------------------------------------------------ control API (worker only)
    async def handle_control(self, reader, writer):
        try:
            status, body = await self._control(reader)
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            status, body = 400, {"error": "bad request"}
        except (ConnectionError, asyncio.IncompleteReadError, asyncio.TimeoutError, asyncio.LimitOverrunError):
            writer.close()
            return
        data = json.dumps(body).encode()
        writer.write(f"HTTP/1.1 {status} OK\r\nContent-Type: application/json\r\nContent-Length: {len(data)}\r\n"
                     f"Connection: close\r\n\r\n".encode() + data)
        try:
            await writer.drain()
        finally:
            writer.close()

    async def _control(self, reader):
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)
        lines = head.decode("latin-1").split("\r\n")
        method, target, _ = lines[0].split(" ")
        headers = {}
        for line in lines[1:]:
            name, _, value = line.partition(":")
            headers[name.strip().lower()] = value.strip()
        given = headers.get("authorization", "").removeprefix("Bearer ").encode()
        if not hmac.compare_digest(given, self.key):
            return 401, {"error": "unauthorized"}
        length = int(headers.get("content-length") or 0)
        if length > 65536:
            raise ValueError("body too large")
        body = json.loads(await reader.readexactly(length)) if length else {}
        url = urlsplit(target)
        path = url.path.rstrip("/").split("/")[1:]
        if path == ["health"] and method == "GET":
            return 200, {"ok": True, "scopes": len(self.live_scopes())}
        if len(path) == 2 and path[0] == "scopes":
            if method == "PUT":
                self.open_scope(path[1], body["hosts"], body["ttl"])
                return 200, {"ok": True}
            if method == "DELETE":
                return 200, {"ok": True, "closed": self.close_scope(path[1])}
        if path == ["events"] and method == "GET":
            query = parse_qs(url.query)
            run = query.get("run", [""])[0]
            after = int(query.get("after", ["0"])[0])
            return 200, {"events": [e for e in self.events if e["n"] > after and (not run or e["run"] == run)]}
        return 404, {"error": "not found"}


async def serve(gate, proxy_port, control_port, host="0.0.0.0"):
    proxy = await asyncio.start_server(gate.handle_proxy, host, proxy_port, limit=MAX_HEADER * 2)
    control = await asyncio.start_server(gate.handle_control, host, control_port, limit=MAX_HEADER * 2)
    return proxy, control


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    gate = Gate(os.environ["GATE_KEY"], ports=[int(p) for p in os.getenv("GATE_PORTS", "443").split(",")])
    proxy, control = await serve(gate, int(os.getenv("GATE_PROXY_PORT", "3128")),
                                 int(os.getenv("GATE_CONTROL_PORT", "8081")))
    log.info("scope gate ready: proxy :%s, control :%s, deny by default",
             proxy.sockets[0].getsockname()[1], control.sockets[0].getsockname()[1])
    async with proxy, control:
        await asyncio.gather(proxy.serve_forever(), control.serve_forever())


if __name__ == "__main__":
    asyncio.run(main())
