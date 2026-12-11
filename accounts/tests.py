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


class RegisterTests(TestCase):
    """Registro: "Soy particular" o "Tengo un taller". Cada usuario queda solo en su grupo."""

    def register(self, account_type, **extra):
        data = {
            'email': 'nuevo@example.com', 'first_name': 'Ana', 'last_name': 'Gómez',
            'account_type': account_type, 'country': 'UY',
            'password1': 'Clave-segura-123', 'password2': 'Clave-segura-123',
        }
        data.update(extra)
        return self.client.post(reverse('register'), data)

    def new_user(self):
        return User.objects.get(username='nuevo@example.com')

    def groups_of(self, user):
        return set(user.groups.values_list('name', flat=True))

    def test_groups_exist(self):
        # los crea la migración 0006_fix_user_groups
        self.assertTrue(Group.objects.filter(name='Particulares').exists())
        self.assertTrue(Group.objects.filter(name='Mecanicos').exists())

    def test_register_as_particular(self):
        response = self.register('particular')
        self.assertRedirects(response, reverse('profile'))
        user = self.new_user()
        self.assertEqual(self.groups_of(user), {'Particulares'})
        self.assertIsNone(user.profile.garage)
        self.assertEqual(user.profile.country.code, 'UY')
        self.assertFalse(Garage.objects.exists())

    def test_register_garage_creates_unapproved_garage_and_manager(self):
        response = self.register('garage', garage_name='Taller Pérez', garage_city='Montevideo',
                                 garage_phone='099123456')
        self.assertRedirects(response, reverse('profile'), fetch_redirect_response=False)
        user = self.new_user()
        self.assertEqual(self.groups_of(user), {'Mecanicos'})
        garage = Garage.objects.get()
        self.assertEqual((garage.name, garage.city, garage.phone), ('Taller Pérez', 'Montevideo', '099123456'))
        self.assertFalse(garage.is_approved)
        self.assertEqual(user.profile.garage, garage)
        self.assertEqual(user.profile.garage_role, 'manager')
        # el aviso de "pendiente de aprobación" se muestra en la página siguiente
        self.assertContains(self.client.get(reverse('profile')), 'pendiente de aprobación')

    def test_register_garage_requires_garage_data(self):
        response = self.register('garage', garage_name='', garage_city='', garage_phone='')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Ingresá el nombre del taller.')
        self.assertFalse(User.objects.filter(username='nuevo@example.com').exists())
        self.assertFalse(Garage.objects.exists())

    def test_register_with_existing_email_fails(self):
        User.objects.create_user('nuevo@example.com', email='nuevo@example.com', password='pass12345')
        response = self.register('particular')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.filter(username='nuevo@example.com').count(), 1)


class ForcePasswordChangeTests(TestCase):
    """Un usuario con contraseña provisoria tiene que cambiarla antes de usar la app."""

    def setUp(self):
        self.user = User.objects.create_user('mecanico@example.com', password='Provisoria-123')
        Profile.objects.filter(user=self.user).update(must_change_password=True)
        self.client.login(username='mecanico@example.com', password='Provisoria-123')

    def test_redirects_to_change_password(self):
        for name in ('profile', 'vehicle_list', 'servicelist'):
            self.assertRedirects(self.client.get(reverse(name)), reverse('change_password'),
                                 fetch_redirect_response=False, msg_prefix=name)
        response = self.client.get(reverse('change_password'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'contraseña provisoria')

    def test_can_log_out(self):
        response = self.client.post(reverse('logout'))
        self.assertNotEqual(response.get('Location'), reverse('change_password'))

    def test_after_changing_password_can_use_the_app(self):
        response = self.client.post(reverse('change_password'), {
            'old_password': 'Provisoria-123',
            'new_password1': 'Nueva-clave-456', 'new_password2': 'Nueva-clave-456',
        })
        self.assertRedirects(response, reverse('profile'))
        self.assertFalse(Profile.objects.get(user=self.user).must_change_password)
        self.assertEqual(self.client.get(reverse('profile')).status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Nueva-clave-456'))

    def test_wrong_temporary_password_does_not_change_anything(self):
        self.client.post(reverse('change_password'), {
            'old_password': 'otra', 'new_password1': 'Nueva-clave-456', 'new_password2': 'Nueva-clave-456',
        })
        self.assertTrue(Profile.objects.get(user=self.user).must_change_password)

    def test_users_without_flag_are_not_redirected(self):
        other = User.objects.create_user('normal@example.com', password='pass12345')
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse('profile')).status_code, 200)
