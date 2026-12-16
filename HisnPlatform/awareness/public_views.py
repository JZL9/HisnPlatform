from base64 import b64decode

from django.contrib.auth.decorators import login_not_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone, translation
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from core.flags import flag_required

from .lesson import LESSONS
from .models import Target

PIXEL = b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")


def record(target, field):
    Target.objects.filter(pk=target.pk, **{f"{field}__isnull": True}).update(**{field: timezone.now()})


@login_not_required
@flag_required("awareness")
@require_safe
@never_cache
def landing(request, token):
    target = get_object_or_404(Target.objects.select_related("campaign"), token=token)
    if request.method == "GET":
        record(target, "clicked_at")
    language = target.campaign.language
    title, lesson_title, paragraphs, quiz_title, feedback_correct, feedback_incorrect, questions = LESSONS[language]
    selected = request.GET.get("a")
    quiz = []
    for question_number, (prompt, options, correct) in enumerate(questions):
        answers = []
        feedback = None
        for option_number, option in enumerate(options):
            value = str(question_number * 3 + option_number + 1)
            answers.append((value, option))
            if selected == value:
                feedback = feedback_correct if option_number == correct else feedback_incorrect
        quiz.append((prompt, answers, feedback))
    with translation.override(language):
        response = render(request, "awareness/landing.html", {
            "language": language, "rtl": language == "ar", "title": title, "lesson_title": lesson_title,
            "paragraphs": paragraphs, "quiz_title": quiz_title, "quiz": quiz,
        })
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@login_not_required
@flag_required("awareness")
@require_safe
@never_cache
def pixel(request, token):
    target = get_object_or_404(Target, token=token)
    if request.method == "GET":
        record(target, "opened_at")
    return HttpResponse(PIXEL, content_type="image/gif")
