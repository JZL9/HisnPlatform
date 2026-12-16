from django.utils.translation import gettext as _

from domains.controls import control_for


def render_message(kind, params):
    params = dict(params or {})
    if "control" in params:
        params["title"] = str(control_for(params["control"]).title)
    params.setdefault("title", "")
    params.setdefault("asset", "")
    templates = {
        "finding_new": _("New issue on %(asset)s: %(title)s"),
        "downtime": _("%(asset)s is not answering over HTTPS"),
        "recovered": _("%(asset)s is answering over HTTPS again"),
        "finding_reopened": _("An issue came back on %(asset)s: %(title)s"),
        "finding_resolved": _("Verified fixed on %(asset)s: %(title)s"),
        "assigned": _("You were assigned: %(title)s on %(asset)s"),
        "expiry": _("%(title)s on %(asset)s: %(days_left)s days left"),
        "review_assigned": _("A message review was assigned to you: %(reference)s"),
        "review_escalated": _("A message review was escalated: %(reference)s"),
        "provider_attention": _("The %(asset)s connection needs attention"),
        "domain_lapsed": _("Ownership of %(asset)s could not be confirmed. Checks are paused."),
        "report_ready": _("A scheduled report is ready"),
        "billing": _("Billing update for your workspace"),
        "test": _("This is a test alert from HISN"),
        "lookalike": _("A domain imitating yours was registered: %(asset)s"),
        "lookalike_mx": _("A domain imitating yours can now send email: %(asset)s"),
        "breach": _("Company email addresses appeared in a data breach: %(reference)s"),
        "phish_reported": _("A reported email was confirmed as phishing: %(reference)s"),
        "simulation_done": _("Your phishing test finished: %(reference)s"),
        "simulation_click": _("Someone fell for the phishing test: %(reference)s"),
    }
    template = templates.get(kind, _("You have a new alert"))
    try:
        return template % params
    except (KeyError, TypeError, ValueError):
        return _("You have a new alert")
