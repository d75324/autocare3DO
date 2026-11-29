"""Helpers de roles y reglas de negocio compartidos entre vistas y templates."""

# Límite de vehículos propios para usuarios Particulares.
# Los Mecánicos (talleres) no tienen límite.
MAX_VEHICULOS_PARTICULAR = 3

GRUPO_MECANICOS = 'Mecanicos'
GRUPO_PARTICULARES = 'Particulares'


def get_group_names(user):
    """Nombres de los grupos del usuario. Se cachean en el objeto para hacer
    una sola consulta por request, aunque se llame muchas veces."""
    if not user.is_authenticated:
        return set()
    if not hasattr(user, '_cached_group_names'):
        user._cached_group_names = set(user.groups.values_list('name', flat=True))
    return user._cached_group_names


def is_mechanic(user):
    return GRUPO_MECANICOS in get_group_names(user)


def is_particular(user):
    return GRUPO_PARTICULARES in get_group_names(user)


def can_add_vehicle(user, cantidad_vehiculos):
    """Los mecánicos no tienen límite; el resto, hasta MAX_VEHICULOS_PARTICULAR."""
    if is_mechanic(user):
        return True
    return cantidad_vehiculos < MAX_VEHICULOS_PARTICULAR
