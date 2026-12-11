from django.contrib import admin
from .models import Vehicle, Service, Garage
from .forms import VehicleForm

#voy a crear las clases para ver Vehicle y Service desde el admin

class VehicleBE(admin.ModelAdmin):
    form = VehicleForm
    list_display = (
        'created_at',
        'owner',
        'plate',
        'brand',
        'moddel',
        'year',
        'mileage',
        'color',
        'garage',
    )
    search_fields = (
		'created_at',
		'plate',
		'garage__name',
    )
    list_filter = ('garage',)

admin.site.register(Vehicle, VehicleBE)

class ServiceBE(admin.ModelAdmin):
	list_display = (
        'vehicle',
        'date',
        'kilometers',
        'service_type',
        'coments',
        'cost',
        'garage',
        'author',
    )
	search_fields = (
		'vehicle',
		'date',
		'service_type',
    )

admin.site.register(Service, ServiceBE)

# talleres: desde acá se crean y editan. Los mecánicos se suman a un taller desde su Perfil.
class GarageBE(admin.ModelAdmin):
    list_display = (
        'name',
        'city',
        'phone',
        'created_at',
        'member_count',
        'is_approved',
    )
    # la casilla "Aprobado" se puede tildar directamente desde la lista
    list_editable = ('is_approved',)
    list_filter = ('is_approved',)
    search_fields = (
        'name',
        'city',
    )

    def member_count(self, obj):
        return obj.members.count()
    member_count.short_description = 'Mecánicos'

admin.site.register(Garage, GarageBE)

# from django.contrib import admin

# admin site personalizado
admin.site.site_header = "AutoCare :: Panel de Control"
admin.site.site_title = "AutoCare"
admin.site.index_title = "Panel de Administración"
