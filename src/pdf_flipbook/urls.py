from django.urls import path

from . import views

app_name = "pdf_flipbook"

urlpatterns = [
    path("", views.flipbook_list, name="list"),
    path("<int:pk>/", views.flipbook_detail, name="detail"),
    path("<int:pk>/status/", views.flipbook_status, name="status"),
    path("<int:pk>/reconvert/", views.flipbook_reconvert, name="reconvert"),
    path("<int:pk>/delete/", views.flipbook_delete, name="delete"),
    path("<int:pk>/download/", views.flipbook_download, name="download"),
]
