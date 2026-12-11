from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse

from .models import Profile


class ForcePasswordChangeMiddleware:
    """Si el usuario tiene que cambiar su contraseña (cuenta creada por el Responsable de
    un taller con una contraseña provisoria), lo lleva a la pantalla de cambio de
    contraseña y no lo deja usar el resto de la app hasta que la cambie.

    Se registra en settings.py -> MIDDLEWARE, después de AuthenticationMiddleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated and self._must_change(user):
            allowed = (
                reverse('change_password'),
                reverse('logout'),
                settings.STATIC_URL,
                settings.MEDIA_URL,
            )
            if not request.path.startswith(allowed):
                return redirect('change_password')
        return self.get_response(request)

    @staticmethod
    def _must_change(user):
        profile = Profile.objects.filter(user=user).only('must_change_password').first()
        return bool(profile and profile.must_change_password)
