from  django.urls import  path 
from  .views import * 

urlpatterns = [
    path("device-config/", DeviceRegistrationView.as_view(),name="device-config" ), 
    path("import-devices", DeviceCSVImportView.as_view(), name="device-import")
]