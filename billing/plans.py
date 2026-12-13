from dataclasses import dataclass
from decimal import Decimal

from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class Plan:
    code: str
    name: str
    amount_halalas: int
    max_domains: int
    max_members: int
    monthly_message_reviews: int
    benefits: tuple

    @property
    def monthly_price_sar(self):
        return Decimal(self.amount_halalas) / 100

    @property
    def is_paid(self):
        return self.amount_halalas > 0


PLANS = (
    Plan(
        code="free",
        name=_("Free"),
        amount_halalas=0,
        max_domains=1,
        max_members=1,
        monthly_message_reviews=3,
        benefits=(
            _("Manual domain review"),
            _("Plain-language guidance"),
            _("3 message reviews per month"),
            _("Sample integrations"),
        ),
    ),
    Plan(
        code="essential",
        name=_("Essential"),
        amount_halalas=4900,
        max_domains=3,
        max_members=3,
        monthly_message_reviews=30,
        benefits=(
            _("Daily checks"),
            _("30 message reviews per month"),
            _("Live Cloudflare connection"),
            _("Email alerts"),
            _("PDF reports"),
        ),
    ),
    Plan(
        code="business",
        name=_("Business"),
        amount_halalas=14900,
        max_domains=10,
        max_members=10,
        monthly_message_reviews=150,
        benefits=(
            _("Everything in Essential"),
            _("Microsoft 365 connection"),
            _("150 message reviews per month"),
            _("Telegram alerts"),
            _("Scheduled reports"),
        ),
    ),
)

PLANS_BY_CODE = {plan.code: plan for plan in PLANS}

DEFAULT_PLAN_CODE = "free"
