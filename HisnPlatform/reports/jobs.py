from core.jobs import handler
from notifications.services import notify
from organizations.models import Organization

from .models import Report
from .views import create_report


@handler("scheduled_report")
def scheduled_report(job):
    organization = Organization.objects.filter(pk=job.organization_id).first()
    if organization is None:
        return
    report = create_report(organization, kind=Report.Kind.SCHEDULED, language="ar")
    notify(organization, "report_ready", {}, f"/app/reports/{report.pk}/", f"report:{report.pk}", roles=("owner",))
