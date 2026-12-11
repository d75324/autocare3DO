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


# --- Separación por taller ----------------------------------------------------
# Reglas de acceso en un solo lugar: TODAS las vistas, formularios y exportaciones
# tienen que pasar por estas funciones para decidir qué puede ver cada usuario.

def get_user_garage_id(user):
    """Id del taller del usuario, o None (particulares, o mecánicos aún sin taller)."""
    if not user.is_authenticated:
        return None
    profile = getattr(user, 'profile', None)
    return profile.garage_id if profile else None


def is_garage_manager(user):
    """True si el usuario es el Responsable de un taller (puede ver "Mi taller")."""
    if not user.is_authenticated:
        return False
    profile = getattr(user, 'profile', None)
    return bool(profile and profile.garage_id and profile.garage_role == 'manager')


def visible_vehicles(user):
    """Vehículos que el usuario puede ver: los propios y los asignados a su taller."""
    from django.db.models import Q
    from .models import Vehicle

    if not user.is_authenticated:
        return Vehicle.objects.none()
    garage_id = get_user_garage_id(user)
    condition = Q(owner=user)
    if garage_id:
        condition |= Q(garage_id=garage_id)
    return Vehicle.objects.filter(condition)


def visible_services_q(user, prefix=''):
    """Condición de servicios visibles. El dueño ve todos los servicios de sus autos;
    el mecánico, solo los que hizo su taller. `prefix` permite usarla desde Vehicle
    (prefix='service__')."""
    from django.db.models import Q

    owner_field = 'owner' if prefix else 'vehicle__owner'
    condition = Q(**{owner_field: user})
    garage_id = get_user_garage_id(user)
    if garage_id:
        condition |= Q(**{f'{prefix}garage_id': garage_id})
    return condition


def visible_services(user):
    """Servicios que el usuario puede ver (ver visible_services_q)."""
    from .models import Service

    if not user.is_authenticated:
        return Service.objects.none()
    return Service.objects.filter(visible_services_q(user))


def with_visible_cost(vehicles, user):
    """Agrega a cada vehículo `visible_cost`: la suma de los servicios que el usuario
    puede ver. Así un taller no ve lo que gastó el cliente en otro taller."""
    from django.db.models import Sum

    return vehicles.annotate(
        visible_cost=Sum('service__cost', filter=visible_services_q(user, prefix='service__'), default=0)
    )
