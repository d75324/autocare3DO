from django.shortcuts import render
from django.contrib.auth.views import PasswordResetView
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.conf import settings
from django.http import HttpResponseRedirect
import logging

#logger = logging.getLogger(__name__)
#logger.error(f" 🔥🔥🔥 EMAIL_BACKEND REAL = {settings.EMAIL_BACKEND}")

class CustomPasswordResetView(PasswordResetView):    
    template_name = 'registration/password_reset_form.html'
    email_template_name = 'registration/password_reset_email.txt'
    html_email_template_name = 'registration/password_reset_email.html'
    subject_template_name = 'registration/password_reset_subject.txt'





# --- Cambio de contraseña (desde la app) ---------------------------------------------
from django.contrib import messages
from django.contrib.auth.views import PasswordChangeView
from django.urls import reverse_lazy
from .models import Profile


class ChangePasswordView(PasswordChangeView):
    """Cambiar la contraseña conociendo la actual. Es también la pantalla a la que se
    envía a un mecánico en su primer acceso, cuando el Responsable le creó la cuenta con
    una contraseña provisoria (ver accounts/middleware.py)."""
    template_name = 'registration/change_password.html'
    success_url = reverse_lazy('profile')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        profile = Profile.objects.filter(user=self.request.user).first()
        context['must_change_password'] = bool(profile and profile.must_change_password)
        return context

    def form_valid(self, form):
        response = super().form_valid(form)  # guarda la clave y mantiene la sesión abierta
        Profile.objects.filter(user=self.request.user).update(must_change_password=False)
        messages.success(self.request, 'Tu contraseña se cambió correctamente.')
        return response
