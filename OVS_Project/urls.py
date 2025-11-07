"""OVS_Project URL Configuration The `urlpatterns` list routes URLs to views.
For more information please see:

    https://docs.djangoproject.com/en/4.2/topics/http/urls/
/api/ - Include URLs from the Devices app
/users/ - Include URLs from the users app
"""
from django.contrib import admin
from django.urls import path, include
from django.conf.urls.static import static
from OVS_Project import settings
from django.views.generic.base import RedirectView
from django.urls import reverse_lazy


urlpatterns = [
    path('admin/', admin.site.urls),
    path('', RedirectView.as_view(url=reverse_lazy('device-list')), name="index"),
    path('api/', include("Devices.urls")),
    path('users/', include("users.urls")),
]+ static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
