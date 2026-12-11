# Agrega la casilla "Aprobado" a los talleres.
# Los talleres que ya existen quedan aprobados; los nuevos arrancan sin aprobar
# hasta que se los apruebe desde el admin.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('autocare', '0010_remove_vehicle_car_mechanic'),
    ]

    operations = [
        # 1. se agrega el campo con valor True: así quedan aprobados los talleres existentes
        migrations.AddField(
            model_name='garage',
            name='is_approved',
            field=models.BooleanField(default=True, verbose_name='Aprobado'),
        ),
        # 2. a partir de ahora, los talleres nuevos arrancan sin aprobar
        migrations.AlterField(
            model_name='garage',
            name='is_approved',
            field=models.BooleanField(default=False, verbose_name='Aprobado'),
        ),
    ]
