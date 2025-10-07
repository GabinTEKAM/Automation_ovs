from django.contrib import admin
from .models import Apparato, VLAN, Interfacce, Configfile, Isolation_History

# Register your models here.

class Isolation_HistoryInline(admin.TabularInline):
    model = Isolation_History
    extra = 0
    readonly_fields = ['isolation_date', 'reinitialization_date']
    fields = ['isolation_date', 'reinitialization_date', 'notes']

@admin.register(Isolation_History)
class Isolation_HistoryAdmin(admin.ModelAdmin):
    list_display = ['interface', 'isolation_date', 'reinitialization_date', 'is_active']
    list_filter = ['isolation_date', 'reinitialization_date', 'interface__device']
    search_fields = ['interface__interface_name', 'interface__device__device_name', 'notes']
    readonly_fields = ['is_active']
    
    def is_active(self, obj):
        return obj.is_active
    is_active.boolean = True
    is_active.short_description = 'Currently Isolated'

@admin.register(Interfacce)
class InterfacceAdmin(admin.ModelAdmin):
    list_display = ['interface_name', 'device', 'vlan', 'mode', 'is_isolated', 'isolation_count']
    list_filter = ['is_isolated', 'mode', 'device']
    search_fields = ['interface_name', 'device__device_name']
    inlines = [Isolation_HistoryInline]
    
    def isolation_count(self, obj):
        return obj.isolation_count
    isolation_count.short_description = 'Isolation Events'

@admin.register(Apparato)
class ApparatoAdmin(admin.ModelAdmin):
    list_display = ['device_name', 'ip_address', 'device_type', 'protocol', 'device_layer']
    list_filter = ['device_type', 'protocol', 'device_layer']
    search_fields = ['device_name', 'ip_address']

@admin.register(VLAN)
class VLANAdmin(admin.ModelAdmin):
    list_display = ['vlan_number', 'vlan_description', 'device']
    list_filter = ['device']
    search_fields = ['vlan_description', 'device__device_name']

@admin.register(Configfile)
class ConfigfileAdmin(admin.ModelAdmin):
    list_display = ['conf_file', 'device']
    list_filter = ['device']
