"""Platform settings a Platform Admin can change. Defaults live here (D4, D6)."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.utils.translation import gettext_lazy as _


class InvalidSetting(ValueError):
    pass


@dataclass(frozen=True)
class SettingSpec:
    key: str
    label: str
    default: object
    kind: type
    minimum: object
    maximum: object

    def parse(self, raw):
        try:
            value = Decimal(str(raw)) if self.kind is Decimal else int(str(raw).strip())
        except (InvalidOperation, ValueError, TypeError):
            raise InvalidSetting(self.key) from None
        if self.kind is Decimal and not value.is_finite():
            raise InvalidSetting(self.key)
        if value < self.minimum or (self.maximum is not None and value > self.maximum):
            raise InvalidSetting(self.key)
        return value

    def to_json(self, value):
        return str(value) if self.kind is Decimal else value

    def from_json(self, value):
        return Decimal(value) if self.kind is Decimal else int(value)


SPECS = {
    spec.key: spec for spec in (
        SettingSpec("commission_percent", _("Platform commission (%)"), Decimal("20"), Decimal, Decimal("0"),
                    Decimal("50")),
        SettingSpec("refund_admin_threshold_sar", _("Refunds above this need a Platform Admin (SAR)"), 1000, int, 0,
                    None),
        SettingSpec("stuck_consultant_reply_hours", _("Consultant reply deadline after payment (hours)"), 48, int,
                    1, 24 * 30),
        SettingSpec("stuck_company_confirm_days", _("Company confirmation deadline after resolved (days)"), 7, int,
                    1, 90),
    )
}


def get_setting(key):
    from .models import PlatformSetting

    spec = SPECS[key]
    row = PlatformSetting.objects.filter(key=key).first()
    return spec.from_json(row.value) if row else spec.default
