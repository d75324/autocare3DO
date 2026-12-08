# Migración 1 de la separación por taller.
# El texto libre "garage" pasa a llamarse "garage_name" (no se pierde: se usa en la
# migración 2 para crear los talleres) y "garage" pasa a ser el vínculo con el taller.

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0003_profile_country'),
        ('autocare', '0008_garage'),
    ]

    operations = [
        migrations.RenameField(
            model_name='profile',
            old_name='garage',
            new_name='garage_name',
        ),
        migrations.AlterField(
            model_name='profile',
            name='garage_name',
            field=models.CharField(blank=True, max_length=255, null=True, verbose_name='Nombre del Taller (anterior)'),
        ),
        migrations.AddField(
            model_name='profile',
            name='garage',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='members', to='autocare.garage', verbose_name='Taller'),
        ),
        migrations.AddField(
            model_name='profile',
            name='garage_role',
            field=models.CharField(blank=True, choices=[('manager', 'Responsable'), ('mechanic', 'Mecánico')], default='', max_length=20, verbose_name='Rol en el Taller'),
        ),
    ]
