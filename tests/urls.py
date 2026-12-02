from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("flipbooks/", include("pdf_flipbook.urls")),
]
