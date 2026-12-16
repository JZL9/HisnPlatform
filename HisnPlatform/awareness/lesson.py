"""Simulation content, written separately for each language (picked by the campaign language)."""
LESSONS = {
    "en": (
        "This was a HISN phishing test",
        "Two-minute lesson",
        (
            "Pause when a message asks you to act urgently, change a payment, or reset a password you did not request. A familiar display name does not verify the sender. Expand the From address and check the full domain for misspellings and unexpected subdomains.",
            "Preview a link by hovering over it or by using your phone's link preview. Read the destination domain before you open it. When a request involves your account or company money, open the service from a saved bookmark or reach the sender using a known number.",
            "Use your company's phishing-reporting channel to report a suspicious message. If you already opened a link or shared information, tell your security team what happened promptly so they can help.",
        ),
        "Check your understanding",
        "Correct.",
        "Try again. The lesson above can help.",
        (
            ("What should you check when a display name looks familiar?",
             ("The full sender address", "The sender's profile picture", "The message formatting"), 0),
            ("How should you check an unexpected password reset request?",
             ("Reply to the email", "Open the service from a saved bookmark", "Follow the email link"), 1),
            ("What should you do with a suspicious work message?",
             ("Forward it to everyone", "Wait for someone else to report it", "Report it through company policy"), 2),
        ),
    ),
    "ar": (
        "كانت هذه محاكاة تصيّد من حصن",
        "درس في دقيقتين",
        (
            "تمهّل عندما تطلب منك رسالة التصرف بسرعة أو تغيير دفعة مالية أو إعادة تعيين كلمة مرور لم تطلب تغييرها. اسم العرض المألوف لا يثبت هوية المرسل. اعرض عنوان المرسل كاملًا وتحقق من النطاق بحثًا عن أخطاء إملائية أو نطاقات فرعية غير متوقعة.",
            "عاين الرابط بتمرير المؤشر عليه أو باستخدام معاينة الروابط في هاتفك. اقرأ نطاق الوجهة قبل فتح الرابط. إذا تعلق الطلب بحسابك أو بأموال الشركة، افتح الخدمة من إشارة مرجعية محفوظة أو اتصل بالمرسل عبر رقم تعرفه.",
            "أبلغ عن الرسائل المشبوهة عبر القناة المعتمدة في شركتك. إذا فتحت رابطًا بالفعل أو شاركت معلومات، فأخبر فريق الأمن فورًا بما حدث ليتمكن من مساعدتك.",
        ),
        "اختبر فهمك",
        "إجابة صحيحة.",
        "حاول مرة أخرى. يمكنك الرجوع إلى الدرس أعلاه.",
        (
            ("ما الذي ينبغي التحقق منه عند رؤية اسم عرض مألوف؟",
             ("عنوان المرسل كاملًا", "صورة المرسل", "تنسيق الرسالة"), 0),
            ("كيف تتحقق من طلب غير متوقع لإعادة تعيين كلمة المرور؟",
             ("الرد على الرسالة", "فتح الخدمة من إشارة مرجعية محفوظة", "اتباع رابط الرسالة"), 1),
            ("ماذا تفعل عند استلام رسالة عمل مشبوهة؟",
             ("إعادة توجيهها إلى الجميع", "انتظار شخص آخر للإبلاغ عنها", "الإبلاغ عنها وفق سياسة الشركة"), 2),
        ),
    ),
}
