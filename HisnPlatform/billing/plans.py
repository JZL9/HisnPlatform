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
    best_for: str = ""
    highlights: tuple = ()
    is_featured: bool = False
    # Browsers that may run the HISN extension at once. 0 means the plan does not include it.
    extension_seats: int = 0
    # Yearly price, once decided (D10). While every plan has None, the switch stays hidden.
    yearly_amount_halalas: int | None = None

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
        best_for=_("Trying HISN on one domain"),
        highlights=(
            _("1 domain"),
            _("Website scan with a plain report"),
            _("Fix tracking and recheck"),
            _("Hire a verified expert"),
        ),
    ),
    Plan(
        code="essential",
        name=_("Essential"),
        amount_halalas=4900,
        max_domains=3,
        max_members=3,
        monthly_message_reviews=30,
        extension_seats=10,
        benefits=(
            _("Daily checks"),
            _("30 message reviews per month"),
            _("Live Cloudflare connection"),
            _("Email alerts"),
            _("PDF reports"),
            _("Report-phish button"),
        ),
        best_for=_("Small teams that want daily watch"),
        highlights=(
            _("3 domains, 3 members"),
            _("Daily checks and email alerts"),
            _("Email monitor and flag"),
            _("Lookalike domain watch"),
            _("Browser extension for 10 people"),
        ),
        is_featured=True,
    ),
    Plan(
        code="business",
        name=_("Business"),
        amount_halalas=14900,
        max_domains=10,
        max_members=10,
        monthly_message_reviews=150,
        extension_seats=50,
        benefits=(
            _("Everything in Essential"),
            _("Microsoft 365 connection"),
            _("150 message reviews per month"),
            _("Telegram alerts"),
            _("Scheduled reports"),
            _("Microsoft 365 and Telegram"),
        ),
        best_for=_("Companies that want full protection"),
        highlights=(
            _("10 domains, 10 members"),
            _("Quarantine and block phishing"),
            _("Phishing simulation and training"),
            _("Breach alerts"),
            _("Browser extension for 50 people"),
        ),
    ),
)

PLANS_BY_CODE = {plan.code: plan for plan in PLANS}


def yearly_prices_exist():
    return any(plan.yearly_amount_halalas for plan in PLANS)

DEFAULT_PLAN_CODE = "free"
