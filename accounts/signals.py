# El grupo del usuario (Particulares o Mecanicos) se asigna en el registro, según lo que
# elige la persona (ver RegisterForm en autocare/forms.py).
#
# Antes, una señal acá agregaba SIEMPRE el grupo Particulares al crear el perfil, así que
# los mecánicos quedaban en los dos grupos. Se eliminó; los grupos los crea la migración
# accounts 0006_fix_user_groups.
