"""Create the paid HISN plans in Moyasar (test or live, by the secret key) and print their IDs.

Plans are created through the API (POST /v1/plans); amount and interval cannot change afterwards,
so a new price means a new plan. The command reuses active monthly SAR plans with matching
amounts and metadata.hisn_plan tags.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from billing import moyasar
from billing.plans import PLANS


class Command(BaseCommand):
    help = "Create the paid plans in Moyasar and print the MOYASAR_PLAN_*_ID lines for .env."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Show what would be created; call nothing.")

    def handle(self, *args, **options):
        key = settings.MOYASAR_SECRET_KEY
        if not key.startswith(("sk_test_", "sk_live_")):
            raise CommandError("Set MOYASAR_SECRET_KEY (sk_test_... for the sandbox) in .env first.")
        mode = "test" if key.startswith("sk_test_") else "LIVE"
        if mode.lower() != settings.MOYASAR_ENVIRONMENT:
            raise CommandError("The secret key and MOYASAR_ENVIRONMENT must use the same mode.")
        paid = [plan for plan in PLANS if plan.code in moyasar.PLAN_SETTINGS and plan.amount_halalas > 0]
        self.stdout.write(f"Moyasar {mode} mode, {len(paid)} paid plans.")
        if options["dry_run"]:
            for plan in paid:
                self.stdout.write(f"would create {plan.code}: {plan.amount_halalas} halalas SAR / month")
            return
        existing = self._existing()
        lines = []
        for plan in paid:
            found = existing.get((plan.code, plan.amount_halalas))
            if found:
                plan_id = found
                self.stdout.write(f"{plan.code}: reusing {plan_id}")
            else:
                try:
                    data = moyasar._request("POST", "/plans", json={
                        "name": f"HISN {plan.code.title()}",
                        "amount": plan.amount_halalas,
                        "currency": "SAR",
                        "interval": "month",
                        "interval_count": 1,
                        "metadata": {"hisn_plan": plan.code},
                    })
                except moyasar.MoyasarError as error:
                    raise CommandError(f"Moyasar refused creating {plan.code}: {error.code}") from None
                plan_id = data["id"]
                self.stdout.write(f"{plan.code}: created {plan_id}")
            lines.append(f"{moyasar.PLAN_SETTINGS[plan.code]}={plan_id}")
        self.stdout.write("\nAdd these lines to .env, then restart the server:")
        for line in lines:
            self.stdout.write(line)

    def _existing(self):
        found = {}
        page = 1
        while page is not None:
            try:
                data = moyasar._request("GET", f"/plans?status=active&interval=month&page={page}")
            except moyasar.MoyasarError as error:
                raise CommandError(f"Could not list existing Moyasar plans: {error.code}") from None
            for item in data["plans"]:
                code = (item.get("metadata") or {}).get("hisn_plan")
                if code and item["currency"] == "SAR" and item["interval_count"] == 1 and item["trial_days"] == 0:
                    found.setdefault((code, item["amount"]), item["id"])
            page = data.get("meta", {}).get("next_page")
        return found
