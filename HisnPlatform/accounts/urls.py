from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import two_factor_views, views
from .forms import HisnPasswordChangeForm, HisnPasswordResetForm, HisnSetPasswordForm

app_name = "accounts"

urlpatterns = [
    path("signup/", views.signup, name="signup"),
    path("signup/company/", views.signup_company, name="signup_company"),
    path("signup/consultant/", views.signup_consultant, name="signup_consultant"),
    path("login/", views.SignInView.as_view(), name="login"),
    path("login/verify/", two_factor_views.verify, name="login_verify"),
    path("two-step/setup/", two_factor_views.setup, name="two_factor_setup"),
    path("two-step/off/", two_factor_views.turn_off, name="two_factor_off"),
    path("two-step/recovery-codes/", two_factor_views.recovery_codes, name="two_factor_recovery_codes"),
    path("after-login/", views.after_login, name="after_login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("profile/", views.profile, name="profile"),
    path("verify/<str:token>/", views.verify_email, name="verify_email"),
    path("verify-resend/", views.resend_verification, name="resend_verification"),
    path(
        "password/change/",
        auth_views.PasswordChangeView.as_view(
            form_class=HisnPasswordChangeForm,
            success_url=reverse_lazy("accounts:password_change_done"),
        ),
        name="password_change",
    ),
    path(
        "password/change/done/",
        auth_views.PasswordChangeDoneView.as_view(),
        name="password_change_done",
    ),
    path(
        "password/reset/",
        auth_views.PasswordResetView.as_view(
            form_class=HisnPasswordResetForm,
            email_template_name="registration/password_reset_email.txt",
            success_url=reverse_lazy("accounts:password_reset_done"),
        ),
        name="password_reset",
    ),
    path(
        "password/reset/sent/",
        auth_views.PasswordResetDoneView.as_view(),
        name="password_reset_done",
    ),
    path(
        "password/reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            form_class=HisnSetPasswordForm,
            success_url=reverse_lazy("accounts:password_reset_complete"),
        ),
        name="password_reset_confirm",
    ),
    path(
        "password/reset/complete/",
        auth_views.PasswordResetCompleteView.as_view(),
        name="password_reset_complete",
    ),
]
