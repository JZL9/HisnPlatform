from django.utils.translation import gettext_lazy as _

from staff.queues import QueueKind, register_kind

HELD = "moderation_held"
HIDDEN = "moderation_hidden"
REPORTED = "moderation_reported"
APPEAL = "moderation_appeal"

for code, label, sla in (
    (HELD, _("Content held for review"), 24),
    (HIDDEN, _("Content hidden by AI"), 12),
    (REPORTED, _("Reported content"), 24),
    (APPEAL, _("Moderation appeal"), 48),
):
    register_kind(QueueKind(code, "moderation", label, sla_hours=sla, feature_flag="moderation",
                            detail_template="moderation/queue_item.html"))
