import http.client
import ipaddress
import socket
import ssl
import warnings

import dns.exception
import dns.resolver

CONNECT_TIMEOUT = 6
MAX_HEADER_BYTES = 32 * 1024
ALLOWED_PORTS = {80, 443}
USER_AGENT = "HISN-ConfigCheck/1.0 (+read-only configuration check)"

BLOCKED_NETWORKS = [
    ipaddress.ip_network(net)
    for net in (
        "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
        "172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24", "192.168.0.0/16",
        "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4", "240.0.0.0/4",
        "::/128", "::1/128", "::ffff:0:0/96", "64:ff9b::/96", "100::/64", "2001:db8::/32",
        "fc00::/7", "fe80::/10", "ff00::/8",
    )
]


class UnsafeTarget(Exception):
    pass


class TargetUnavailable(Exception):
    pass


def is_public_address(value):
    address = ipaddress.ip_address(value)
    if address.version == 6 and address.ipv4_mapped:
        address = address.ipv4_mapped
    if not address.is_global:
        return False
    return not any(address in network for network in BLOCKED_NETWORKS if network.version == address.version)


def resolve_public_addresses(hostname):
    addresses = []
    resolver = dns.resolver.Resolver()
    resolver.lifetime = 5
    for record_type in ("A", "AAAA"):
        try:
            answers = resolver.resolve(hostname, record_type)
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            continue
        except (dns.resolver.NoNameservers, dns.exception.Timeout) as error:
            raise TargetUnavailable("dns") from error
        addresses.extend(answer.to_text() for answer in answers)
    if not addresses:
        raise TargetUnavailable("no_address")
    unsafe = [address for address in addresses if not is_public_address(address)]
    if unsafe:
        raise UnsafeTarget("non_public_address")
    return addresses


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, hostname, address, port):
        super().__init__(hostname, port=port, timeout=CONNECT_TIMEOUT)
        self._address = address

    def connect(self):
        self.sock = socket.create_connection((self._address, self.port), self.timeout)
        _verify_peer(self.sock, self._address)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, hostname, address, port, context):
        super().__init__(hostname, port=port, timeout=CONNECT_TIMEOUT, context=context)
        self._address = address

    def connect(self):
        raw = socket.create_connection((self._address, self.port), self.timeout)
        _verify_peer(raw, self._address)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


def _verify_peer(sock, expected):
    peer = sock.getpeername()[0]
    if not is_public_address(peer) or ipaddress.ip_address(peer) != ipaddress.ip_address(expected):
        sock.close()
        raise UnsafeTarget("peer_changed")


MAX_BODY_BYTES = 256 * 1024


def fetch_root(hostname, scheme):
    return fetch(hostname, scheme, "/")


def fetch(hostname, scheme, path="/", max_body=0, addresses=None):
    """GET one path on a verified host, pinned to its public addresses.

    Never follows redirects. Reads at most ``max_body`` bytes of the body.
    """
    if not path.startswith("/") or "\r" in path or "\n" in path or " " in path:
        raise UnsafeTarget("path")
    port = 443 if scheme == "https" else 80
    if port not in ALLOWED_PORTS:
        raise UnsafeTarget("port")
    addresses = addresses or resolve_public_addresses(hostname)
    last_error = None
    for address in addresses[:2]:
        if scheme == "https":
            context = ssl.create_default_context()
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            connection = _PinnedHTTPSConnection(hostname, address, port, context)
        else:
            connection = _PinnedHTTPConnection(hostname, address, port)
        try:
            connection.request("GET", path, headers={
                "Host": hostname,
                "User-Agent": USER_AGENT,
                "Accept": "text/html,text/plain;q=0.9,*/*;q=0.1",
                "Accept-Encoding": "identity",
                "Connection": "close",
            })
            # Read the certificate now: http.client drops the socket once a
            # "Connection: close" response starts.
            certificate = None
            tls_version = None
            if scheme == "https" and connection.sock is not None:
                certificate = connection.sock.getpeercert()
                tls_version = connection.sock.version()
            response = connection.getresponse()
            headers = {}
            cookies = []
            size = 0
            for key, value in response.getheaders():
                size += len(key) + len(value)
                if size > MAX_HEADER_BYTES:
                    break
                lower = key.lower()
                if lower == "set-cookie" and len(cookies) < 20:
                    cookies.append(value[:500])
                headers[lower] = value[:500]
            body = b""
            if max_body:
                body = response.read(min(max_body, MAX_BODY_BYTES))
            return {
                "status": response.status,
                "headers": headers,
                "cookies": cookies,
                "body": body,
                "certificate": certificate,
                "tls_version": tls_version,
                "address": address,
            }
        except ssl.SSLCertVerificationError:
            raise
        except UnsafeTarget:
            raise
        except (OSError, http.client.HTTPException) as error:
            last_error = error
        finally:
            connection.close()
    raise TargetUnavailable("connect") from last_error


LEGACY_TLS = (("TLSv1", "TLSv1"), ("TLSv1_1", "TLSv1.1"))


def legacy_tls_accepted(hostname, addresses=None):
    """Return the legacy TLS versions (1.0, 1.1) the server completes a handshake with.

    Returns ``None`` when this machine's TLS library cannot offer those versions,
    so the result is unknown rather than a false pass.
    """
    addresses = addresses or resolve_public_addresses(hostname)
    accepted = []
    tested = False
    for attribute, label in LEGACY_TLS:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            version = getattr(ssl.TLSVersion, attribute)
        try:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            context.set_ciphers("DEFAULT:@SECLEVEL=0")
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                context.minimum_version = version
                context.maximum_version = version
        except (ValueError, ssl.SSLError):
            continue
        raw = None
        try:
            raw = socket.create_connection((addresses[0], 443), CONNECT_TIMEOUT)
            _verify_peer(raw, addresses[0])
            with context.wrap_socket(raw, server_hostname=hostname) as wrapped:
                tested = True
                if wrapped.version() == label:
                    accepted.append(label)
        except ssl.SSLError as error:
            # Raised before anything is sent when this machine cannot offer the version.
            if "NO_PROTOCOLS_AVAILABLE" not in str(error).upper():
                tested = True
        except OSError:
            tested = True
        finally:
            if raw is not None:
                raw.close()
    return accepted if tested else None
