"""Keep English words and record values readable inside Arabic sentences."""
import re

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

LATIN_RUN = re.compile(r"[A-Za-z0-9_@.:;=~/+\-<>()'\"]*[A-Za-z0-9_@~/<>]"
                       r"(?:[ ,;:]+[A-Za-z0-9_@.:;=~/+\-<>()'\"]*[A-Za-z0-9_@~/<>])*")
CODE_LIKE = re.compile(r"[=_@~:;<>]|^[a-z0-9-]+(\.[a-z]+)+$")


@register.filter
def isolate_ltr(text):
    """Wrap each run of Latin text in <bdi dir="ltr">, and record or header values in <code> too."""
    text = str(text)
    if not re.search(r"[؀-ۿ]", text):
        return escape(text)
    parts, last = [], 0
    for match in LATIN_RUN.finditer(text):
        parts.append(escape(text[last:match.start()]))
        run = escape(match.group())
        if CODE_LIKE.search(match.group()):
            run = f"<code class=\"text-body\">{run}</code>"
        parts.append(f'<bdi dir="ltr">{run}</bdi>')
        last = match.end()
    parts.append(escape(text[last:]))
    return mark_safe("".join(parts))
