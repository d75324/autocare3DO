from django.urls import path
from .views import CustomPasswordResetView, ChangePasswordView
from django.contrib.auth import views as auth_views

urlpatterns = [
    path(
        'cambiar-clave/',
        ChangePasswordView.as_view(),
        name='change_password'
    ),
    path(
        'password_reset/',
        CustomPasswordResetView.as_view(),
        name='password_reset'
    ),
    path(
        'password_reset/done/',
        auth_views.PasswordResetDoneView.as_view(),
        name='password_reset_done'
    ),
    path(
        'reset/<uidb64>/<token>/',
        auth_views.PasswordResetConfirmView.as_view(),
        name='password_reset_confirm'
    ),
    path(
        'reset/done/',
        auth_views.PasswordResetCompleteView.as_view(),
        name='password_reset_complete'
    ),
]

