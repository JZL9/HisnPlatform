"""Moderation for marketplace content (TK3, F4b).

Ratings and replies stay pending until moderation publishes them. Ticket
messages are private and only reach moderation when a participant reports one.
"""
from django.utils.translation import gettext_lazy as _

from moderation import adapters

from .models import Rating, RatingReply, TicketMessage

REMOVED = "—"

VISIBILITY = {
    "public": Rating.Visibility.PUBLIC,
    "pending": Rating.Visibility.PENDING,
    "hidden": Rating.Visibility.HIDDEN,
    "deleted": Rating.Visibility.HIDDEN,
}


def _apply(field):
    def apply(obj, state):
        obj.visibility = VISIBILITY[state]
        fields = ["visibility"]
        if state == "deleted":
            setattr(obj, field, REMOVED)
            fields.append(field)
        obj.save(update_fields=fields)
    return apply


def _participant(message, user):
    ticket = message.ticket
    if getattr(ticket.consultant, "user_id", None) == user.pk:
        return True
    return ticket.organization.memberships.filter(user=user).exists()


def _delete_message(message, state):
    if state == "deleted":
        message.body = REMOVED
        message.save(update_fields=["body"])


adapters.register(Rating, adapters.Adapter(
    kind="rating", label=_("Rating"), text=lambda r: r.comment, author=lambda r: r.author,
    apply=_apply("comment"),
))
adapters.register(RatingReply, adapters.Adapter(
    kind="rating_reply", label=_("Consultant reply"), text=lambda r: r.body,
    author=lambda r: r.rating.ticket.consultant.user, apply=_apply("body"),
))
adapters.register(TicketMessage, adapters.Adapter(
    kind="ticket_message", label=_("Ticket message"), text=lambda m: m.body, author=lambda m: m.author,
    apply=_delete_message, can_report=_participant,
))


def submit_for_moderation(obj):
    """Pre-screen a new rating or reply. It stays pending unless moderation publishes it."""
    from moderation import services

    return services.submit(obj)
