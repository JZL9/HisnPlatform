from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils import translation


def send_templated_email(to, template_base, context, language=None):
    context = {"site_url": settings.SITE_URL, **context}
    with translation.override(language or settings.LANGUAGE_CODE):
        subject = " ".join(render_to_string(f"emails/{template_base}_subject.txt", context).split())
        body = render_to_string(f"emails/{template_base}.txt", context)
    send_mail(subject, body, None, [to], fail_silently=False)
