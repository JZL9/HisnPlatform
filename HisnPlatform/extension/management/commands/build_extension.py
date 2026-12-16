from pathlib import Path
from urllib.parse import urlsplit

from django.core.management.base import BaseCommand, CommandError

from extension.views import package


class Command(BaseCommand):
    help = "Build the HISN Site Guard package to upload to the Chrome Web Store and Edge Add-ons."

    def add_arguments(self, parser):
        parser.add_argument("--origin", required=True, help="Public HISN address, for example https://app.hisn.sa")
        parser.add_argument("--out", default="dist/hisn-site-guard.zip")

    def handle(self, *args, origin, out, **options):
        parts = urlsplit(origin)
        if parts.scheme != "https" or not parts.hostname or parts.path not in ("", "/"):
            raise CommandError("Use the public https address only, like https://app.hisn.sa")
        path = Path(out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(package(f"https://{parts.netloc}"))
        self.stdout.write(f"Built {path} for {parts.netloc}. Upload it to the Chrome Web Store and Edge Add-ons.")
