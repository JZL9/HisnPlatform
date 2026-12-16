"""Simulation content, written separately for each language (picked by the campaign language)."""
from .models import Campaign


CATALOG = {
    Campaign.Template.INVOICE: {
        "en": ("Invoice ready for review", "The latest invoice is available for review.", "Review invoice"),
        "ar": ("فاتورة جاهزة للمراجعة", "أحدث فاتورة متاحة للمراجعة.", "مراجعة الفاتورة"),
    },
    Campaign.Template.PASSWORD_RESET: {
        "en": ("Password reset request", "A password reset request is pending for your work account.", "Review request"),
        "ar": ("طلب إعادة تعيين كلمة المرور", "هناك طلب معلق لإعادة تعيين كلمة مرور حساب العمل.", "مراجعة الطلب"),
    },
    Campaign.Template.PARCEL: {
        "en": ("Parcel delivery update", "There is a delivery update for a parcel addressed to your office.", "View delivery update"),
        "ar": ("تحديث توصيل طرد", "هناك تحديث لتوصيل طرد موجه إلى مكتبك.", "عرض تحديث التوصيل"),
    },
    Campaign.Template.CEO_REQUEST: {
        "en": ("Executive office request", "The executive office has shared a request for your review.", "View request"),
        "ar": ("طلب من الإدارة التنفيذية", "شاركت الإدارة التنفيذية طلبًا لمراجعته.", "عرض الطلب"),
    },
}

DIFFICULTY_COPY = {
    Campaign.Difficulty.EASY: {
        "en": ("URGENT: %(subject)s", "Review this immediately."),
        "ar": ("عاجل: %(subject)s", "يرجى المراجعة فورًا."),
    },
    Campaign.Difficulty.MEDIUM: {
        "en": ("Reminder: %(subject)s", "Please review this today."),
        "ar": ("تذكير: %(subject)s", "يرجى المراجعة اليوم."),
    },
    Campaign.Difficulty.HARD: {
        "en": ("%(subject)s", "Details are available below for your records."),
        "ar": ("%(subject)s", "التفاصيل متاحة أدناه للرجوع إليها."),
    },
}
