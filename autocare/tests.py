from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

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
        cls.garage = Garage.objects.create(name='Taller Uno', city='Montevideo')
        cls.other_garage = Garage.objects.create(name='Taller Dos', city='Salto')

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
