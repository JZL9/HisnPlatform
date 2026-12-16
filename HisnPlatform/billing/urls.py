from django.urls import path

from . import views

app_name = "billing"

urlpatterns = [
    path("", views.index, name="index"),
    path("checkout/<str:plan_code>/", views.checkout, name="checkout"),
    path("return/", views.checkout_return, name="return"),
    path("refresh/", views.refresh, name="refresh"),
    path("cancel/", views.cancel, name="cancel"),
    path("change/", views.change_plan, name="change_plan"),
    path("simulate/", views.simulate, name="simulate"),
    path("webhook/moyasar/", views.webhook, name="webhook"),
]
