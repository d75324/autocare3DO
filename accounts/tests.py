from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from autocare.models import Garage
from .models import Profile


class ProfileSignalTests(TestCase):
    """El perfil se crea solo y no se vuelve a guardar cada vez que se guarda el usuario."""

    def test_new_user_gets_a_profile(self):
        user = User.objects.create_user('nuevo@example.com', password='pass12345')
        self.assertTrue(Profile.objects.filter(user=user).exists())

    def test_login_does_not_change_profile_garage(self):
        garage = Garage.objects.create(name='Taller Uno')
        user = User.objects.create_user('mecanico@example.com', password='pass12345')
        # el usuario en memoria tiene un perfil "viejo", sin taller...
        stale_profile = user.profile
        # ...y mientras tanto alguien (por ejemplo el admin) le asigna el taller
        Profile.objects.filter(user=user).update(garage=garage, garage_role='manager')
        self.assertIsNone(stale_profile.garage_id)

        # iniciar sesión guarda el usuario (last_login): no debe pisar el taller
        self.assertTrue(self.client.login(username='mecanico@example.com', password='pass12345'))
        user.save()
        profile = Profile.objects.get(user=user)
        self.assertEqual(profile.garage, garage)
        self.assertEqual(profile.garage_role, 'manager')

    def test_user_without_profile_can_log_in(self):
        user = User.objects.create_user('viejo@example.com', password='pass12345')
        Profile.objects.filter(user=user).delete()
        response = self.client.post(reverse('login'), {'username': 'viejo@example.com', 'password': 'pass12345'})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Profile.objects.filter(user=user).exists())
        self.assertEqual(self.client.get(reverse('profile')).status_code, 200)

    def test_profile_save_keeps_name_capitalization(self):
        user = User.objects.create_user('ana@example.com', password='pass12345')
        profile = user.profile
        profile.user.first_name = 'ana maría'
        profile.save()
        self.assertEqual(User.objects.get(pk=user.pk).first_name, 'Ana María')


class RegisterGroupTests(TestCase):
    """Al registrarse, el usuario queda solo en el grupo que eligió."""

    def register(self, group_name):
        group = Group.objects.get(name=group_name)
        return self.client.post(reverse('register'), {
            'email': 'nuevo@example.com', 'first_name': 'Ana', 'last_name': 'Gómez',
            'group': group.pk, 'country': 'UY',
            'password1': 'Clave-segura-123', 'password2': 'Clave-segura-123',
        })

    def groups_of_new_user(self):
        return set(User.objects.get(username='nuevo@example.com').groups.values_list('name', flat=True))

    def test_groups_exist(self):
        # los crea la migración 0006_fix_user_groups
        self.assertTrue(Group.objects.filter(name='Particulares').exists())
        self.assertTrue(Group.objects.filter(name='Mecanicos').exists())

    def test_register_as_particular(self):
        response = self.register('Particulares')
        self.assertRedirects(response, reverse('profile'))
        self.assertEqual(self.groups_of_new_user(), {'Particulares'})
