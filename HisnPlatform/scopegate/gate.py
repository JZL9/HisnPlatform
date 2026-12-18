"""HISN scope gate: the only way out of the scan network.

ZAP sits on a Docker network with no route to the internet. Its one upstream proxy
is this gate, which lets a connection out only when, before any byte reaches the
target:

* a run's scope is open (the worker opens it with the pinned addresses, and closes
  it when the run ends; an open scope also expires on its own),
* the request is a CONNECT to a signed host on an allowed port (443),
* the host still resolves to an address pinned when the run started, and that
  address is public (no DNS rebinding, no private networks),
* the TLS ClientHello names the same host (SNI).

The gate connects to the pinned address itself. It sees TLS connection metadata,
so scopes with HTTP path exclusions are refused by the worker. Revocation and
expiry close existing tunnels as well as preventing new ones.

Standard library only. Run: GATE_KEY=... python gate.py
"""
import asyncio
import hmac
import ipaddress
import json
import logging
import math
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
        body = hello[5:]
        if len(body) != int.from_bytes(hello[3:5], "big") or len(body) < 4 or body[0] != 0x01:
            return ""
        if len(body) != 4 + int.from_bytes(body[1:4], "big"):
            return ""
        i = 4 + 2 + 32  # handshake header, client version, random
        i += 1 + body[i]  # session id
        i += 2 + int.from_bytes(body[i:i + 2], "big")  # cipher suites
        i += 1 + body[i]  # compression methods
        end = i + 2 + int.from_bytes(body[i:i + 2], "big")
        i += 2
        if end != len(body):
            return ""
        name = ""
        while i + 4 <= end:
            kind = int.from_bytes(body[i:i + 2], "big")
            size = int.from_bytes(body[i + 2:i + 4], "big")
            data = body[i + 4:i + 4 + size]
            if len(data) != size:
                return ""
            if kind == 0:  # Exactly one server_name extension containing one host_name.
                if name or len(data) < 5 or data[2] != 0 or int.from_bytes(data[:2], "big") != size - 2:
                    return ""
                length = int.from_bytes(data[3:5], "big")
                if not length or size != 5 + length:
                    return ""
                name = normalise(data[5:].decode("ascii"))
            i += 4 + size
        return name if i == end else ""
    except (IndexError, UnicodeDecodeError):
        return ""
    return ""


async def system_resolve(host, port):
    loop = asyncio.get_running_loop()
    answers = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return {answer[4][0] for answer in answers}


class Gate:
    def __init__(self, key, *, ports=(443,), resolve=system_resolve, public_only=True, clock=time.monotonic,
                 wall_clock=time.time):
        if len(key) < 16:
            raise ValueError("GATE_KEY must be at least 16 characters")
        self.key = key.encode()
        self.ports = frozenset(ports)
        self.resolve = resolve
        self.public_only = public_only
        self.clock = clock
        self.wall_clock = wall_clock
        self.scopes = {}
        self.revocations = {}
        self.events = deque(maxlen=MAX_EVENTS)
        self.counter = 0
        self.slots = asyncio.Semaphore(MAX_CONNECTIONS)

    # ------------------------------------------------------------ scope
    def open_scope(self, run, hosts, deadline):
        ttl = float(deadline) - self.wall_clock()
        if not math.isfinite(ttl) or ttl <= 0:
            raise ValueError("scope needs a future deadline")
        run = str(run)
        if self.live_scopes() or run in self.revocations:
            return False
        if not isinstance(hosts, dict) or not hosts:
            raise ValueError("scope needs at least one host")
        clean = {}
        for host, addresses in hosts.items():
            pinned = frozenset(str(ipaddress.ip_address(value)) for value in addresses)
            if not pinned:
                raise ValueError("every host needs at least one pinned address")
            if self.public_only and not all(ipaddress.ip_address(a).is_global for a in pinned):
                raise ValueError("pinned addresses must be public")
            clean[normalise(host)] = pinned
        ttl = min(ttl, MAX_TTL)
        timer = asyncio.get_running_loop().call_later(ttl, self.close_scope, run)
        self.scopes[run] = {"hosts": clean, "expires": self.clock() + ttl, "timer": timer, "tunnels": {}}
        return True

    def close_scope(self, run):
        run = str(run)
        self.revocations[run] = self.clock() + MAX_TTL
        scope = self.scopes.pop(run, None)
        if scope is None:
            return False
        scope["timer"].cancel()
        for task, writers in scope["tunnels"].items():
            for writer in writers:
                writer.transport.abort()
            if task is not asyncio.current_task():
                task.cancel()
        return True

    def live_scopes(self):
        now = self.clock()
        for run in [run for run, until in self.revocations.items() if until <= now]:
            del self.revocations[run]
        for run in [run for run, scope in self.scopes.items() if scope["expires"] <= now]:
            self.close_scope(run)
        return self.scopes

    def current_scope(self):
        return next(iter(self.live_scopes().items()), (None, None))

    def note(self, run, host, port, decision, reason="", address=""):
        self.counter += 1
        self.events.append({"n": self.counter, "run": run or "", "host": host[:253], "port": port,
                            "address": address, "decision": decision, "reason": reason, "at": time.time()})
        log.info("%s %s:%s run=%s %s %s", decision, host, port, run or "-", reason, address)

    # ------------------------------------------------------------ decisions
    async def admit(self, run, scope, host, port):
        """Return the pinned public address for this scope, or raise Blocked."""
        if port not in self.ports:
            raise Blocked("port")
        if scope is None or host not in scope["hosts"]:
            raise Blocked("host")
        pinned = scope["hosts"][host]
        try:
            current = await asyncio.wait_for(self.resolve(host, port), CONNECT_TIMEOUT)
        except (OSError, asyncio.TimeoutError):
            raise Blocked("dns") from None
        if self.live_scopes().get(run) is not scope:
            raise Blocked("host")
        usable = sorted(set(current) & pinned)
        if not usable:
            changed = sorted(set(current) - pinned)
            raise Blocked("dns", changed[0] if changed else "")
        address = usable[0]
        if self.public_only and not ipaddress.ip_address(address).is_global:
            raise Blocked("private", address)
        return address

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
        run, scope = self.current_scope()
        if len(parts) != 3 or parts[0] != "CONNECT":
            try:
                target = urlsplit(parts[1]) if len(parts) > 1 else urlsplit("")
                host, port = normalise(target.hostname or ""), target.port
            except ValueError:
                return await self._refuse(writer, 400, "", 0, "target", run=run)
            if scope and host in scope["hosts"] and target.scheme == "http" and port in (None, 80):
                # A plain-HTTP link on a signed host. Nothing leaves, and it is not a scope breach: only HTTPS
                # is tested, so skip it without stopping the run.
                self.note(run, host, 80, "skipped", "http")
                writer.write(b"HTTP/1.1 403 HTTPS only\r\nContent-Length: 0\r\n\r\n")
                return await writer.drain()
            return await self._refuse(writer, 405, host, 0, "method", run=run)
        authority = parts[1]
        host, _, port_text = authority.rpartition(":")
        host = normalise(host.strip("[]"))
        if not host or not port_text.isascii() or not port_text.isdigit() or len(port_text) > 5:
            return await self._refuse(writer, 400, host, 0, "target", run=run)
        port = int(port_text)
        try:
            address = await self.admit(run, scope, host, port)
        except Blocked as blocked:
            return await self._refuse(writer, 403, host, port, blocked.reason, blocked.address, run)

        task = asyncio.current_task()
        writers = [writer]
        scope["tunnels"][task] = writers
        try:
            await self._tunnel(reader, writer, run, scope, host, port, address, writers)
        finally:
            del scope["tunnels"][task]

    async def _tunnel(self, reader, writer, run, scope, host, port, address, writers):
        writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        await writer.drain()
        hello = await asyncio.wait_for(self._client_hello(reader), IDLE_TIMEOUT)
        sni = server_name(hello)
        if sni != host:
            self.note(run, host, port, "blocked", "sni", sni[:253])
            return
        # The scope may have closed while we waited for the ClientHello.
        if self.live_scopes().get(run) is not scope:
            self.note(run, host, port, "blocked", "host")
            return
        try:
            up_reader, up_writer = await asyncio.wait_for(asyncio.open_connection(address, port), CONNECT_TIMEOUT)
        except (OSError, asyncio.TimeoutError):
            self.note(run, host, port, "failed", "connect", address)
            return
        writers.append(up_writer)
        if self.live_scopes().get(run) is not scope:
            up_writer.transport.abort()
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
        if not isinstance(body, dict):
            return 400, {"error": "bad request"}
        url = urlsplit(target)
        path = url.path.rstrip("/").split("/")[1:]
        if path == ["health"] and method == "GET":
            return 200, {"ok": True, "scopes": len(self.live_scopes())}
        if len(path) == 2 and path[0] == "scopes":
            if method == "PUT":
                if body.get("excluded_paths"):
                    return 400, {"error": "path exclusions cannot be enforced"}
                if not self.open_scope(path[1], body["hosts"], body["deadline"]):
                    return 409, {"error": "scope already open or revoked"}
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
