# Migración 2 de la separación por taller (solo datos, no cambia tablas).
#
# 1. Crea un taller por cada mecánico (usuario del grupo Mecanicos o asignado a algún auto).
#    Nombre: el texto que tenía en "Nombre del Taller" (garage_name) o, si está vacío,
#    "Taller de <Nombre Apellido>". Teléfono, dirección y ciudad se copian del perfil.
#    El mecánico queda como Responsable de su taller.
# 2. Cada auto con mecánico asignado pasa al taller de ese mecánico. Los autos cuyo dueño
#    es un mecánico (y no tienen otro asignado) pasan al taller del dueño.
# 3. Cada servicio toma el taller que quedó asignado a su auto.
#
# No borra nada: car_mechanic y garage_name siguen ahí hasta la migración 3.
# Se puede revertir: al deshacerla se vacían los campos nuevos y se borran los talleres.

from django.db import migrations
from django.db.models import Q


def _garage_name_for(user, profile):
    name = (profile.garage_name or '').strip() if profile else ''
    if not name:
        full_name = f"{user.first_name} {user.last_name}".strip()
        name = f"Taller de {full_name}" if full_name else f"Taller de {user.username}"
    return name[:100]


def create_garages(apps, schema_editor):
    User = apps.get_model('auth', 'User')
    Profile = apps.get_model('accounts', 'Profile')
    Garage = apps.get_model('autocare', 'Garage')
    Vehicle = apps.get_model('autocare', 'Vehicle')
    Service = apps.get_model('autocare', 'Service')

    # mecánicos: los del grupo y cualquiera que figure como mecánico asignado de un auto
    mechanics = User.objects.filter(
        Q(groups__name='Mecanicos') | Q(assigned_mechanic__isnull=False)
    ).distinct()

    garage_by_user = {}
    for user in mechanics:
        profile = Profile.objects.filter(user=user).first()
        if profile and profile.garage_id:
            # ya tiene taller (por ejemplo, si se corre de nuevo): se respeta
            garage_by_user[user.pk] = profile.garage_id
            continue

        garage = Garage.objects.create(
            name=_garage_name_for(user, profile),
            phone=((profile.telephone or '') if profile else '')[:20],
            address=(profile.address or '') if profile else '',
            city=((profile.city or '') if profile else '')[:100],
        )
        garage_by_user[user.pk] = garage.pk

        if profile:
            profile.garage_id = garage.pk
            profile.garage_role = 'manager'
            profile.save(update_fields=['garage', 'garage_role'])

    # autos: primero el mecánico asignado; si no hay, el dueño cuando es mecánico
    for vehicle in Vehicle.objects.filter(garage__isnull=True):
        garage_id = garage_by_user.get(vehicle.car_mechanic_id) or garage_by_user.get(vehicle.owner_id)
        if garage_id:
            vehicle.garage_id = garage_id
            vehicle.save(update_fields=['garage'])

    # servicios: el taller actual de su auto
    for service in Service.objects.filter(garage__isnull=True).select_related('vehicle'):
        if service.vehicle.garage_id:
            service.garage_id = service.vehicle.garage_id
            service.save(update_fields=['garage'])


def remove_garages(apps, schema_editor):
    Profile = apps.get_model('accounts', 'Profile')
    Garage = apps.get_model('autocare', 'Garage')
    Vehicle = apps.get_model('autocare', 'Vehicle')
    Service = apps.get_model('autocare', 'Service')

    Service.objects.update(garage=None)
    Vehicle.objects.update(garage=None)
    Profile.objects.update(garage=None, garage_role='')
    Garage.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ('autocare', '0008_garage'),
        ('accounts', '0004_profile_garage'),
    ]

    operations = [
        migrations.RunPython(create_garages, remove_garages),
    ]
