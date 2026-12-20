"""Open an isolated Brave demo profile with the real local Site Guard extension.

Site Guard is preloaded but not switched on. On the workspace's Browser extension page, one click on
"Add to browser" links it to the demo workspace, which is the install moment for a presentation.
Each launch starts from a fresh profile so that moment happens every time; pass --keep-profile to reuse
the last one (and its sign-in).
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from dotenv import dotenv_values


ROOT = Path(__file__).resolve().parent.parent
LOCAL_SETTINGS = dotenv_values(ROOT / "HisnPlatform" / ".env")
ORIGIN = (os.environ.get("HISN_DEMO_ORIGIN") or LOCAL_SETTINGS.get("HISN_SITE_URL")
          or "http://127.0.0.1:8000").rstrip("/")
CLIENT = ROOT / "HisnPlatform" / "extension" / "client"
DEMO_DIR = ROOT / "dist" / "hisn-extension-demo"
EXTENSION_DIR = DEMO_DIR / "extension"
PROFILE_DIR = DEMO_DIR / "browser-profile"
TEXT_EXTENSIONS = {".js", ".json", ".html", ".css"}


def find_brave():
    for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        base = os.environ.get(variable)
        if base:
            browser = Path(base) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe"
            if browser.is_file():
                return browser
    raise RuntimeError("Brave was not found. Install Brave, then run this launcher again.")


def build_extension():
    if not (CLIENT / "manifest.json").is_file():
        raise RuntimeError("The Site Guard source folder could not be found.")
    for source in CLIENT.rglob("*"):
        if not source.is_file():
            continue
        target = EXTENSION_DIR / source.relative_to(CLIENT)
        target.parent.mkdir(parents=True, exist_ok=True)
        data = source.read_bytes()
        if source.suffix in TEXT_EXTENSIONS:
            data = data.decode("utf-8").replace("__HISN_ORIGIN__", ORIGIN).encode("utf-8")
        if not target.exists() or target.read_bytes() != data:
            target.write_bytes(data)


def fresh_profile():
    if PROFILE_DIR.exists():
        try:
            shutil.rmtree(PROFILE_DIR)
        except OSError as exc:
            raise RuntimeError("Close the HISN demo browser, then run this launcher again.") from exc
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--keep-profile", action="store_true",
                        help="Reuse the last demo profile instead of starting fresh.")
    args = parser.parse_args()
    if sys.platform != "win32":
        raise RuntimeError("This launcher is for Windows.")
    browser = find_brave()
    try:
        with urlopen(ORIGIN + "/demo/", timeout=3) as response:
            if response.status != 200:
                raise RuntimeError("The local HISN demo is not responding.")
    except (URLError, HTTPError, TimeoutError) as exc:
        raise RuntimeError(
            "Start the HISN server at " + ORIGIN + " first, then run this launcher again."
        ) from exc
    build_extension()
    if args.keep_profile:
        PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    else:
        fresh_profile()
    subprocess.Popen([
        str(browser),
        f"--user-data-dir={PROFILE_DIR}",
        f"--load-extension={EXTENSION_DIR}",
        "--no-first-run",
        "--no-default-browser-check",
        ORIGIN + "/demo/",
    ], cwd=str(ROOT))


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError) as error:
        print(f"Could not open the HISN demo: {error}", file=sys.stderr)
        sys.exit(1)
