from  django.urls import  path

from  .views import * 

urlpatterns = [
    path("device-config/", DeviceRegistrationView.as_view(),name="device-config" ), 
    path("import-devices", DeviceCSVImportView.as_view(), name="device-import"), 
    path("device-list/", DeviceListView.as_view(), name="device-list"),
    path("device-update/<int:pk>/", DeviceUpdateView.as_view(), name="device-update"),
    path("<int:pk>/device-delete/", DeviceDeleteView.as_view(), name="device-delete"),
    path("device-status/<int:device_id>", DeviceStatusBatchView.as_view(), name="device-status"),
    path("device-status/", DeviceStatusBatchView.as_view(), name="device-status"),
    path("device-inventory/", DeviceListInventoryView.as_view(), name="device-inventory"),
    path('create-vlan/<int:device_id>/', VlanCreateView.as_view(), name='create-vlan'),
    # Case where no device is selected yet
    path('create-vlan/', VlanCreateView.as_view(), name='create-vlan'),
    path("vlan-list/", VlanListView.as_view(), name="vlan-list"),
    path("vlan-update/<int:pk>", VlanUpdateView.as_view(), name="vlan-update"),
    path("vlan-delete/<int:pk>", VLANDeleteView.as_view(), name="vlan-delete"),
    path("interface-manager/<int:device_id>", InterfaceManagerView.as_view(), name="interface-manager"),
    path("interface-manager/", InterfaceManagerView.as_view(), name="interface-manager"),
    path("device-config-api/", DeviceConfigAPI.as_view(), name="device-config-api"),
    path('csv-import/', InterfaceCSVImportView.as_view(), name='csv-import-api'),
    path('interface-isolated/', InterfaceIsolatedView.as_view(), name='interface-isolated'),
    path('isolation-history/', IsolationHistoryView.as_view(), name='isolation-history'),
    path('interface-isolation/', interface_isolation, name='interface-isolation'), 
    path('interface-discovery/', InterfaceDiscoveryView.as_view(), name='interface-discovery'),
    path('DeviceConfigDisplayView/', DeviceConfigDisplay.as_view(), name='device-config-display'),
    path("device-config-cli/", DeviceConfigCli.as_view(), name="device-config-cli"),
    path("configfile-upload/<int:device_id>/", ConfigFileUploadView.as_view(), name="configfile-upload"),
    path("configfile-upload/", ConfigFileUploadView.as_view(), name="configfile-upload"),
    ]