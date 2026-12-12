from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from accounts.models import Profile
from .models import Garage, Service, Vehicle


def make_mechanic(username, garage=None, role='manager'):
    """Crea un usuario del grupo Mecanicos y, si se indica, lo suma a un taller."""
    user = User.objects.create_user(username, email=username, password='pass12345',
                                     first_name='Mecánico', last_name=username.split('@')[0].title())
    user.groups.add(Group.objects.get_or_create(name='Mecanicos')[0])
    if garage:
        # se asigna sobre user.profile (y no con un update directo) porque la señal
        # save_user_profile vuelve a guardar ese mismo objeto cada vez que se guarda el usuario
        profile = user.profile
        profile.garage = garage
        profile.garage_role = role
        profile.save()
    return user


class VehicleAccessTests(TestCase):
    """Cada usuario solo accede a sus vehículos (y el mecánico, a los de su taller)."""

    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user('dueno@example.com', password='pass12345')
        cls.other = User.objects.create_user('otro@example.com', password='pass12345')
        cls.garage = Garage.objects.create(name='Taller Uno', city='Montevideo')
        cls.mechanic = make_mechanic('mecanico@example.com', cls.garage)

        cls.car = Vehicle.objects.create(
            owner=cls.owner, plate='abc123', brand='Fiat', moddel='Uno',
            color='Rojo', mileage=1000, garage=cls.garage,
        )
        Service.objects.create(vehicle=cls.car, kilometers=1500, garage=cls.garage,
                               service_type='Cambio aceite', cost=100)

    def urls(self):
        return {
            'detail': reverse('vehicle_detail', args=[self.car.pk]),
            'csv': reverse('download_csv', args=[self.car.pk]),
            'delete': reverse('vehicle_delete', args=[self.car.pk]),
            'add_service': reverse('add_service', args=[self.car.pk]),
        }

    # --- sin login ---------------------------------------------------------
    def test_anonymous_is_redirected_to_login(self):
        protected = list(self.urls().values()) + [
            reverse('vehicle_list'), reverse('profile'), reverse('servicelist'),
        ]
        for url in protected:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertTrue(response['Location'].startswith(reverse('login')), url)

    def test_anonymous_cannot_delete(self):
        self.client.post(self.urls()['delete'])
        self.assertTrue(Vehicle.objects.filter(pk=self.car.pk).exists())

    # --- otro usuario ------------------------------------------------------
    def test_other_user_gets_404_everywhere(self):
        self.client.force_login(self.other)
        for name, url in self.urls().items():
            self.assertEqual(self.client.get(url).status_code, 404, name)

    def test_other_user_cannot_delete(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self.urls()['delete']).status_code, 404)
        self.assertTrue(Vehicle.objects.filter(pk=self.car.pk).exists())
        self.assertEqual(Service.objects.filter(vehicle=self.car).count(), 1)

    # --- dueño -------------------------------------------------------------
    def test_owner_has_full_access(self):
        self.client.force_login(self.owner)
        urls = self.urls()
        self.assertEqual(self.client.get(urls['detail']).status_code, 200)
        csv_response = self.client.get(urls['csv'])
        self.assertEqual(csv_response.status_code, 200)
        self.assertIn(b'ABC123', csv_response.content)
        self.assertEqual(self.client.post(urls['delete']).status_code, 302)
        self.assertFalse(Vehicle.objects.filter(pk=self.car.pk).exists())
        self.assertFalse(Service.objects.exists())

    # --- mecánico del taller asignado ---------------------------------------
    def test_assigned_mechanic_can_view_and_download_but_not_delete(self):
        self.client.force_login(self.mechanic)
        urls = self.urls()
        self.assertEqual(self.client.get(urls['detail']).status_code, 200)
        self.assertEqual(self.client.get(urls['csv']).status_code, 200)
        self.assertEqual(self.client.get(urls['add_service']).status_code, 200)
        self.assertEqual(self.client.post(urls['delete']).status_code, 404)
        self.assertTrue(Vehicle.objects.filter(pk=self.car.pk).exists())

    def test_assigned_mechanic_can_add_service(self):
        self.client.force_login(self.mechanic)
        response = self.client.post(self.urls()['add_service'], {
            'vehicle': self.car.pk, 'date': '2026-10-25', 'kilometers': 2000,
            'service_type': 'Cambio aceite', 'coments': '', 'cost': 50,
        })
        self.assertEqual(response.status_code, 302)
        self.car.refresh_from_db()
        self.assertEqual(self.car.mileage, 2000)

    def test_cannot_add_service_to_foreign_vehicle_via_form(self):
        """Aunque la URL sea de un auto propio, el campo 'vehicle' no acepta autos ajenos."""
        own = Vehicle.objects.create(owner=self.other, plate='zzz999', brand='Fiat',
                                     moddel='Palio', color='Azul', mileage=10)
        self.client.force_login(self.other)
        self.client.post(reverse('add_service', args=[own.pk]), {
            'vehicle': self.car.pk, 'date': '2026-10-25', 'kilometers': 9999,
            'service_type': 'Cambio aceite', 'coments': '', 'cost': 1,
        })
        self.assertEqual(Service.objects.filter(vehicle=self.car).count(), 1)


class GarageSeparationTests(TestCase):
    """Separación por taller: los mecánicos de un taller comparten sus autos y servicios,
    y no ven lo que hizo otro taller (aunque sea sobre el mismo auto)."""

    @classmethod
    def setUpTestData(cls):
        cls.garage = Garage.objects.create(name='Taller Uno', city='Montevideo', is_approved=True)
        cls.other_garage = Garage.objects.create(name='Taller Dos', city='Salto', is_approved=True)

        cls.owner = User.objects.create_user('dueno@example.com', password='pass12345')
        cls.mechanic = make_mechanic('mecanico@example.com', cls.garage)
        cls.colleague = make_mechanic('companero@example.com', cls.garage, role='mechanic')
        cls.rival = make_mechanic('rival@example.com', cls.other_garage)
        cls.no_garage = make_mechanic('suelto@example.com')

        cls.car = Vehicle.objects.create(
            owner=cls.owner, plate='abc123', brand='Fiat', moddel='Uno',
            color='Rojo', mileage=1000, garage=cls.garage,
        )
        # el mismo auto tiene trabajos de los dos talleres y uno cargado por el dueño
        Service.objects.create(vehicle=cls.car, kilometers=1500, garage=cls.garage, author=cls.mechanic,
                               service_type='Cambio aceite', cost=100, coments='trabajo-taller-uno')
        Service.objects.create(vehicle=cls.car, kilometers=1200, garage=cls.other_garage, author=cls.rival,
                               service_type='Tren delantero', cost=70, coments='trabajo-taller-dos')
        Service.objects.create(vehicle=cls.car, kilometers=1300, garage=None, author=cls.owner,
                               service_type='Carga Combustible', cost=5, coments='carga-del-dueno')

    def urls(self):
        return {
            'detail': reverse('vehicle_detail', args=[self.car.pk]),
            'csv': reverse('download_csv', args=[self.car.pk]),
            'add_service': reverse('add_service', args=[self.car.pk]),
        }

    # --- acceso a los autos -----------------------------------------------------
    def test_colleague_of_same_garage_can_access_car(self):
        self.client.force_login(self.colleague)
        for name, url in self.urls().items():
            self.assertEqual(self.client.get(url).status_code, 200, name)

    def test_mechanic_of_other_garage_gets_404(self):
        self.client.force_login(self.rival)
        for name, url in self.urls().items():
            self.assertEqual(self.client.get(url).status_code, 404, name)

    def test_mechanic_without_garage_gets_404(self):
        self.client.force_login(self.no_garage)
        for name, url in self.urls().items():
            self.assertEqual(self.client.get(url).status_code, 404, name)

    def test_colleagues_see_the_same_garage_vehicles(self):
        for user in (self.mechanic, self.colleague):
            self.client.force_login(user)
            response = self.client.get(reverse('profile'))
            self.assertEqual(list(response.context['assigned_vehicles']), [self.car], user.username)

    # --- servicios: cada taller ve solo los suyos -------------------------------
    def test_owner_sees_all_services_of_his_car(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.urls()['detail'])
        self.assertEqual(len(response.context['services']), 3)
        self.assertEqual(response.context['total_cost'], 175)
        csv_content = self.client.get(self.urls()['csv']).content.decode()
        for text in ('trabajo-taller-uno', 'trabajo-taller-dos', 'carga-del-dueno'):
            self.assertIn(text, csv_content)

    def test_mechanic_sees_only_his_garage_services(self):
        self.client.force_login(self.colleague)
        response = self.client.get(self.urls()['detail'])
        self.assertEqual([s.coments for s in response.context['services']], ['trabajo-taller-uno'])
        self.assertEqual(response.context['total_cost'], 100)
        self.assertContains(response, 'trabajo-taller-uno')
        self.assertNotContains(response, 'trabajo-taller-dos')
        self.assertNotContains(response, 'carga-del-dueno')

    def test_csv_only_has_own_garage_services(self):
        self.client.force_login(self.mechanic)
        csv_content = self.client.get(self.urls()['csv']).content.decode()
        self.assertIn('trabajo-taller-uno', csv_content)
        self.assertNotIn('trabajo-taller-dos', csv_content)
        self.assertNotIn('carga-del-dueno', csv_content)

    def test_service_list_only_has_own_garage_services(self):
        self.client.force_login(self.mechanic)
        response = self.client.get(reverse('servicelist'))
        self.assertEqual([s.coments for s in response.context['object_list']], ['trabajo-taller-uno'])

    def test_vehicle_cost_only_counts_visible_services(self):
        self.client.force_login(self.mechanic)
        response = self.client.get(reverse('profile'))
        self.assertEqual(response.context['assigned_vehicles'][0].visible_cost, 100)
        self.client.force_login(self.owner)
        response = self.client.get(reverse('profile'))
        self.assertEqual(response.context['object_list'][0].visible_cost, 175)

    # --- alta de servicios --------------------------------------------------------
    def service_data(self, **extra):
        data = {'vehicle': self.car.pk, 'date': '2026-12-01', 'kilometers': 2000,
                'service_type': 'Cambio aceite', 'coments': 'nuevo', 'cost': 50}
        data.update(extra)
        return data

    def test_service_by_mechanic_saves_author_and_garage(self):
        self.client.force_login(self.colleague)
        self.client.post(self.urls()['add_service'], self.service_data())
        service = Service.objects.get(coments='nuevo')
        self.assertEqual(service.author, self.colleague)
        self.assertEqual(service.garage, self.garage)

    def test_service_by_owner_has_no_garage(self):
        self.client.force_login(self.owner)
        self.client.post(self.urls()['add_service'], self.service_data())
        service = Service.objects.get(coments='nuevo')
        self.assertEqual(service.author, self.owner)
        self.assertIsNone(service.garage)

    def test_rival_cannot_add_service_via_own_car_url(self):
        own_car = Vehicle.objects.create(owner=self.rival, plate='zzz999', brand='Fiat',
                                         moddel='Palio', color='Azul', mileage=10, garage=self.other_garage)
        self.client.force_login(self.rival)
        self.client.post(reverse('add_service', args=[own_car.pk]), self.service_data())
        self.assertFalse(Service.objects.filter(coments='nuevo').exists())

    # --- alta de vehículos --------------------------------------------------------
    def vehicle_data(self, **extra):
        data = {'plate': 'new001', 'brand': 'Fiat', 'moddel': 'Uno', 'year': 2015,
                'color': 'Gris', 'mileage': 500}
        data.update(extra)
        return data

    def test_vehicle_added_by_mechanic_goes_to_his_garage(self):
        self.client.force_login(self.colleague)
        response = self.client.get(reverse('vehicle_list'))
        self.assertNotIn('garage', response.context['form'].fields)
        # aunque intente mandar otro taller, queda en el suyo
        self.client.post(reverse('vehicle_list'), self.vehicle_data(garage=self.other_garage.pk))
        self.assertEqual(Vehicle.objects.get(plate='NEW001').garage, self.garage)

    def test_owner_chooses_garage_from_list(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse('vehicle_list'))
        self.assertContains(response, 'Taller Dos – Salto')
        self.client.post(reverse('vehicle_list'), self.vehicle_data(garage=self.other_garage.pk))
        self.assertEqual(Vehicle.objects.get(plate='NEW001').garage, self.other_garage)

    def test_unapproved_garage_is_not_offered(self):
        pending = Garage.objects.create(name='Taller Nuevo', city='Rivera')
        self.client.force_login(self.owner)
        self.assertNotContains(self.client.get(reverse('vehicle_list')), 'Taller Nuevo')
        response = self.client.post(reverse('vehicle_list'), self.vehicle_data(garage=pending.pk))
        self.assertFalse(Vehicle.objects.filter(plate='NEW001').exists())

    def test_owner_can_add_vehicle_without_garage(self):
        self.client.force_login(self.owner)
        self.client.post(reverse('vehicle_list'), self.vehicle_data())
        self.assertIsNone(Vehicle.objects.get(plate='NEW001').garage)

    # --- borrar un taller o un mecánico no borra autos ni servicios ---------------
    def test_deleting_mechanic_keeps_vehicles_and_services(self):
        self.mechanic.delete()
        self.assertTrue(Vehicle.objects.filter(pk=self.car.pk).exists())
        self.assertEqual(Service.objects.filter(vehicle=self.car).count(), 3)

    def test_deleting_garage_keeps_vehicles_and_services(self):
        self.garage.delete()
        self.car.refresh_from_db()
        self.assertIsNone(self.car.garage)
        self.assertEqual(Service.objects.filter(vehicle=self.car).count(), 3)


class MyGarageTests(TestCase):
    """Pantalla "Mi taller": solo el Responsable; agrega mecánicos con contraseña provisoria
    y los quita del taller."""

    @classmethod
    def setUpTestData(cls):
        cls.garage = Garage.objects.create(name='Taller Uno', city='Montevideo', is_approved=True)
        cls.other_garage = Garage.objects.create(name='Taller Dos', city='Salto', is_approved=True)
        cls.manager = make_mechanic('responsable@example.com', cls.garage, role='manager')
        cls.mechanic = make_mechanic('mecanico@example.com', cls.garage, role='mechanic')
        cls.other_manager = make_mechanic('otro@example.com', cls.other_garage, role='manager')
        cls.other_mechanic = make_mechanic('otromec@example.com', cls.other_garage, role='mechanic')
        cls.particular = User.objects.create_user('dueno@example.com', password='pass12345')

    def new_mechanic_data(self, **extra):
        data = {'first_name': 'Juan', 'last_name': 'Pérez', 'email': 'juan@example.com',
                'password1': 'Provisoria-123', 'password2': 'Provisoria-123'}
        data.update(extra)
        return data

    # --- quién puede entrar ---------------------------------------------------------
    def test_only_manager_can_open_my_garage(self):
        self.client.force_login(self.manager)
        response = self.client.get(reverse('my_garage'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Mecánico Mecanico')  # lista los mecánicos del taller
        self.assertNotContains(response, 'otromec@example.com')  # no los de otro taller
        for user in (self.mechanic, self.particular):
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse('my_garage')).status_code, 404, user.username)

    def test_anonymous_is_sent_to_login(self):
        response = self.client.get(reverse('my_garage'))
        self.assertTrue(response['Location'].startswith(reverse('login')))

    def test_navbar_shows_my_garage_only_to_manager(self):
        url = reverse('my_garage')
        self.client.force_login(self.manager)
        self.assertContains(self.client.get(reverse('profile')), url)
        self.client.force_login(self.mechanic)
        self.assertNotContains(self.client.get(reverse('profile')), url)

    # --- agregar mecánico -----------------------------------------------------------
    def test_manager_adds_mechanic_with_temporary_password(self):
        self.client.force_login(self.manager)
        response = self.client.post(reverse('my_garage'), self.new_mechanic_data())
        self.assertRedirects(response, reverse('my_garage'))
        new = User.objects.get(username='juan@example.com')
        self.assertEqual(set(new.groups.values_list('name', flat=True)), {'Mecanicos'})
        self.assertEqual(new.profile.garage, self.garage)
        self.assertEqual(new.profile.garage_role, 'mechanic')
        self.assertTrue(new.profile.must_change_password)
        # el nuevo mecánico entra con la provisoria y se le pide cambiarla
        self.client.logout()
        self.assertTrue(self.client.login(username='juan@example.com', password='Provisoria-123'))
        self.assertRedirects(self.client.get(reverse('profile')), reverse('change_password'),
                             fetch_redirect_response=False)

    def test_existing_email_is_rejected(self):
        self.client.force_login(self.manager)
        response = self.client.post(reverse('my_garage'), self.new_mechanic_data(email='dueno@example.com'))
        self.assertContains(response, 'Ese email ya tiene una cuenta')
        self.particular.profile.refresh_from_db()
        self.assertIsNone(self.particular.profile.garage)

    def test_passwords_must_match_and_be_valid(self):
        self.client.force_login(self.manager)
        response = self.client.post(reverse('my_garage'), self.new_mechanic_data(password2='otra-cosa-789'))
        self.assertContains(response, 'Las contraseñas no coinciden.')
        response = self.client.post(reverse('my_garage'), self.new_mechanic_data(password1='123', password2='123'))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='juan@example.com').exists())

    # --- quitar del taller ----------------------------------------------------------
    def test_manager_removes_mechanic(self):
        client_car = Vehicle.objects.create(owner=self.mechanic, plate='cli001', brand='Fiat', moddel='Uno',
                                            color='Rojo', mileage=10, garage=self.garage)
        own_car = Vehicle.objects.create(owner=self.mechanic, plate='pro001', brand='Fiat', moddel='Uno',
                                         color='Azul', mileage=10)
        self.client.force_login(self.manager)
        response = self.client.post(reverse('remove_mechanic', args=[self.mechanic.pk]))
        self.assertRedirects(response, reverse('my_garage'))

        profile = Profile.objects.get(user=self.mechanic)
        self.assertIsNone(profile.garage)
        self.assertEqual(profile.garage_role, '')
        # el auto del taller que había cargado pasa al Responsable; su auto personal sigue siendo suyo
        client_car.refresh_from_db()
        own_car.refresh_from_db()
        self.assertEqual(client_car.owner, self.manager)
        self.assertEqual(own_car.owner, self.mechanic)
        # y ya no puede ver el auto del taller
        self.client.force_login(self.mechanic)
        self.assertEqual(self.client.get(reverse('vehicle_detail', args=[client_car.pk])).status_code, 404)

    def test_cannot_remove_mechanic_of_other_garage_or_manager(self):
        self.client.force_login(self.manager)
        for user in (self.other_mechanic, self.manager, self.other_manager):
            response = self.client.post(reverse('remove_mechanic', args=[user.pk]))
            self.assertEqual(response.status_code, 404, user.username)
        self.assertEqual(Profile.objects.get(user=self.other_mechanic).garage, self.other_garage)

    def test_mechanic_cannot_remove_anyone(self):
        self.client.force_login(self.mechanic)
        self.assertEqual(self.client.post(reverse('remove_mechanic', args=[self.mechanic.pk])).status_code, 404)

    def test_remove_requires_post(self):
        self.client.force_login(self.manager)
        response = self.client.get(reverse('remove_mechanic', args=[self.mechanic.pk]))
        self.assertEqual(response.status_code, 405)
        self.assertEqual(Profile.objects.get(user=self.mechanic).garage, self.garage)


class VehicleEditTests(TestCase):
    """Editar vehículo: solo el dueño; el particular puede cambiar el auto de taller."""

    @classmethod
    def setUpTestData(cls):
        cls.garage = Garage.objects.create(name='Taller Uno', city='Montevideo', is_approved=True)
        cls.other_garage = Garage.objects.create(name='Taller Dos', city='Salto', is_approved=True)
        cls.pending_garage = Garage.objects.create(name='Taller Nuevo', city='Rivera')
        cls.owner = User.objects.create_user('dueno@example.com', password='pass12345')
        cls.stranger = User.objects.create_user('otro@example.com', password='pass12345')
        cls.mechanic = make_mechanic('mecanico@example.com', cls.garage)
        cls.new_mechanic = make_mechanic('nuevo@example.com', cls.other_garage)
        cls.car = Vehicle.objects.create(owner=cls.owner, plate='ABC123', brand='Fiat', moddel='Uno',
                                         year=2010, color='Rojo', mileage=1000, garage=cls.garage)
        Service.objects.create(vehicle=cls.car, kilometers=900, garage=cls.garage, author=cls.mechanic,
                               service_type='Cambio aceite', cost=100, coments='trabajo-taller-uno')

    def url(self, car=None):
        return reverse('vehicle_edit', args=[(car or self.car).pk])

    def data(self, **extra):
        data = {'plate': 'ABC123', 'brand': 'Fiat', 'moddel': 'Uno', 'year': 2010,
                'color': 'Rojo', 'mileage': 1000, 'garage': self.garage.pk}
        data.update(extra)
        return data

    def test_only_owner_can_edit(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.url()).status_code, 200)
        # ni otro usuario ni el mecánico del taller pueden editar el auto del cliente
        for user in (self.stranger, self.mechanic):
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.url()).status_code, 404, user.username)
            self.assertEqual(self.client.post(self.url(), self.data(color='Verde')).status_code, 404)
        self.car.refresh_from_db()
        self.assertEqual(self.car.color, 'Rojo')

    def test_anonymous_is_sent_to_login(self):
        response = self.client.get(self.url())
        self.assertTrue(response['Location'].startswith(reverse('login')))

    def test_owner_edits_vehicle_data(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.url(), self.data(color='Verde', mileage=1500))
        self.assertRedirects(response, reverse('vehicle_detail', args=[self.car.pk]), fetch_redirect_response=False)
        self.car.refresh_from_db()
        self.assertEqual((self.car.color, self.car.mileage, self.car.garage), ('Verde', 1500, self.garage))

    def test_owner_changes_garage(self):
        self.client.force_login(self.owner)
        self.client.post(self.url(), self.data(garage=self.other_garage.pk))
        self.car.refresh_from_db()
        self.assertEqual(self.car.garage, self.other_garage)
        # el aviso confirma el taller nuevo
        self.assertContains(self.client.get(reverse('vehicle_detail', args=[self.car.pk])), 'Taller Dos – Salto')
        # el taller anterior ya no ve el auto; el nuevo sí, pero sin los servicios del anterior
        self.client.force_login(self.mechanic)
        self.assertEqual(self.client.get(reverse('vehicle_detail', args=[self.car.pk])).status_code, 404)
        self.client.force_login(self.new_mechanic)
        response = self.client.get(reverse('vehicle_detail', args=[self.car.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'trabajo-taller-uno')
        # el dueño sigue viendo todo el historial
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse('vehicle_detail', args=[self.car.pk])), 'trabajo-taller-uno')

    def test_owner_removes_garage(self):
        self.client.force_login(self.owner)
        self.client.post(self.url(), self.data(garage=''))
        self.car.refresh_from_db()
        self.assertIsNone(self.car.garage)

    def test_unapproved_garage_cannot_be_chosen(self):
        self.client.force_login(self.owner)
        self.assertNotContains(self.client.get(self.url()), 'Taller Nuevo')
        response = self.client.post(self.url(), self.data(garage=self.pending_garage.pk))
        self.assertEqual(response.status_code, 200)  # vuelve a mostrar el formulario con el error
        self.car.refresh_from_db()
        self.assertEqual(self.car.garage, self.garage)

    def test_current_unapproved_garage_is_kept_when_editing_other_data(self):
        # si el auto ya está en un taller sin aprobar (por ejemplo, asignado desde el admin),
        # el dueño puede editar otros datos sin perderlo
        Vehicle.objects.filter(pk=self.car.pk).update(garage=self.pending_garage)
        self.client.force_login(self.owner)
        self.client.post(self.url(), self.data(garage=self.pending_garage.pk, color='Azul'))
        self.car.refresh_from_db()
        self.assertEqual((self.car.color, self.car.garage), ('Azul', self.pending_garage))

    def test_mechanic_edits_own_car_without_garage_field(self):
        own = Vehicle.objects.create(owner=self.mechanic, plate='TAL001', brand='Ford', moddel='Ka',
                                     year=2015, color='Gris', mileage=10, garage=self.garage)
        self.client.force_login(self.mechanic)
        response = self.client.get(self.url(own))
        self.assertNotIn('garage', response.context['form'].fields)
        # aunque mande otro taller, el auto sigue en el suyo
        self.client.post(self.url(own), self.data(plate='TAL001', garage=self.other_garage.pk, color='Negro'))
        own.refresh_from_db()
        self.assertEqual((own.color, own.garage), ('Negro', self.garage))

    def test_edit_buttons_only_for_owner(self):
        edit_url = self.url()
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse('vehicle_detail', args=[self.car.pk])), edit_url)
        self.assertContains(self.client.get(reverse('profile')), edit_url)
        self.client.force_login(self.mechanic)
        self.assertNotContains(self.client.get(reverse('vehicle_detail', args=[self.car.pk])), edit_url)
