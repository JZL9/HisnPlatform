"""Docker HEALTHCHECK: call /healthz/ inside the container with a Host header Django accepts.

The request goes to 127.0.0.1, but production only allows its own domain names, so the Host header
is the first entry of DJANGO_ALLOWED_HOSTS (a leading-dot wildcard is turned into a name).
Standard library only, no Django import: it runs every 30 seconds.
"""

import os
import sys
import urllib.error
import urllib.request


def host_header():
    first = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost").split(",")[0].strip()
    if not first or first == "*":
        return "localhost"
    return "health" + first if first.startswith(".") else first


def main():
    request = urllib.request.Request("http://127.0.0.1:8000/healthz/", headers={"Host": host_header()})
    try:
        with urllib.request.urlopen(request, timeout=4) as response:
            return 0 if response.status == 200 else 1
    except (urllib.error.URLError, OSError):
        return 1


if __name__ == "__main__":
    sys.exit(main())
