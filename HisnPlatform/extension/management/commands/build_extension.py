from pathlib import Path
from urllib.parse import urlsplit

from django.core.management.base import BaseCommand, CommandError

from extension.crx import load_signing_key, sign_archive
from extension.views import package


class Command(BaseCommand):
    help = "Build HISN Site Guard as a signed CRX or a ZIP for store submission."

    def add_arguments(self, parser):
        parser.add_argument("--origin", required=True, help="HISN address, such as https://app.hisn.sa or http://localhost:8000")
        parser.add_argument("--out", default="dist/hisn-site-guard.crx", help="Output path ending in .crx or .zip")
        parser.add_argument(
            "--key", type=Path,
            help="Existing RSA PEM signing key. CRX builds otherwise reuse or create a PEM beside the package.",
        )

    def handle(self, *args, origin, out, key, **options):
        parts = urlsplit(origin)
        local_http = parts.scheme == "http" and parts.hostname in {"localhost", "127.0.0.1", "::1"}
        if (
            (parts.scheme != "https" and not local_http)
            or not parts.hostname
            or parts.path not in ("", "/")
            or parts.username is not None
            or parts.query
            or parts.fragment
        ):
            raise CommandError("Use an HTTPS origin or a local HTTP origin, such as http://localhost:8000.")
        path = Path(out)
        suffix = path.suffix.lower()
        if suffix not in {".crx", ".zip"}:
            raise CommandError("The output path must end in .crx or .zip.")
        if key is not None and suffix == ".zip":
            raise CommandError("--key applies to CRX builds.")

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            archive = package(f"{parts.scheme}://{parts.netloc}")
            if suffix == ".crx":
                key_path = key if key is not None else path.with_suffix(".pem")
                if key_path.resolve() == path.resolve():
                    raise CommandError("Use separate paths for the signing key and CRX package.")
                archive = sign_archive(archive, load_signing_key(key_path, create=key is None))
            path.write_bytes(archive)
        except (OSError, TypeError, ValueError) as exc:
            raise CommandError(f"Could not build the extension: {exc}") from exc

        self.stdout.write(f"Built {path} for {parts.netloc}.")
