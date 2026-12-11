# Agrega la marca "Debe cambiar la contraseña" al perfil (para mecánicos creados por el Responsable).

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0006_fix_user_groups'),
    ]

    operations = [
        migrations.AddField(
            model_name='profile',
            name='must_change_password',
            field=models.BooleanField(default=False, verbose_name='Debe cambiar la contraseña'),
        ),
    ]
