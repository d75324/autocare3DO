# Arregla los grupos de usuarios (solo datos, no cambia tablas).
#
# 1. Asegura que existan los grupos Particulares y Mecanicos (antes los creaba una señal
#    al registrar el primer usuario; ahora los crea esta migración).
# 2. Saca del grupo Particulares a los mecánicos: por una señal vieja, todos los mecánicos
#    quedaban también en Particulares.
#
# Se puede revertir: vuelve a poner a los mecánicos en Particulares (como estaban antes).

from django.db import migrations


def fix_groups(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    User = apps.get_model('auth', 'User')

    particulares, _ = Group.objects.get_or_create(name='Particulares')
    mecanicos, _ = Group.objects.get_or_create(name='Mecanicos')

    for user in User.objects.filter(groups=mecanicos).filter(groups=particulares):
        user.groups.remove(particulares)


def restore_groups(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    User = apps.get_model('auth', 'User')

    particulares = Group.objects.filter(name='Particulares').first()
    mecanicos = Group.objects.filter(name='Mecanicos').first()
    if not (particulares and mecanicos):
        return
    for user in User.objects.filter(groups=mecanicos):
        user.groups.add(particulares)


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0005_remove_profile_garage_name'),
        ('auth', '0012_alter_user_first_name_max_length'),
    ]

    operations = [
        migrations.RunPython(fix_groups, restore_groups),
    ]
