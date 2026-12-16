from django.urls import path

from . import views

app_name = "moderation"

urlpatterns = [
    path("mine/", views.my_cases, name="mine"),
    path("appeal/<int:pk>/", views.appeal, name="appeal"),
    path("report/<str:label>/<str:object_id>/", views.report, name="report"),
    path("review/<int:pk>/", views.review, name="review"),
]
