"""Variables disponibles en TODOS los templates (navbar, modal de perfil, etc.).

Registrar en settings.py -> TEMPLATES -> OPTIONS -> context_processors:
    'autocare.context_processors.user_navbar',
"""
from .models import Vehicle
from .utils import is_mechanic, is_particular, can_add_vehicle, is_garage_manager


def user_navbar(request):
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {}

    cantidad_vehiculos = Vehicle.objects.filter(owner=user).count()
    return {
        'is_mechanic': is_mechanic(user),
        'is_particular': is_particular(user),
        'is_garage_manager': is_garage_manager(user),
        'cantidad_vehiculos': cantidad_vehiculos,
        'puede_agregar_vehiculo': can_add_vehicle(user, cantidad_vehiculos),
    }