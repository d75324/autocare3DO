from django.db import models
from django.utils import timezone
from django.contrib import admin
from django.contrib.auth.models import User
import datetime

# tipos de usuarios que se pueden registrar
USER_TYPE_CHOICES = [

	('Standard', 'Standard'),
    ('Pro', 'Pro'),

]

# Todas las marcas de autos disponibles. 
BRAND_CHOICES = [
        ('Audi', 'Audi'),
        ('BMW', 'BMW'),
        ('BYD', 'BYD'),
        ('Changan', 'Changan'),
        ('Chery', 'Chery'),
        ('Chevrolet', 'Chevrolet'),
        ('Citroen', 'Citroen'),
        ('DFSK', 'DFSK'),
        ('Dodge', 'Dodge'),
        ('Faw', 'Faw'),
        ('Fiat', 'Fiat'),
        ('Ford', 'Ford'),
        ('Geely', 'Geely'),        
        ('Haima', 'Haima'),
        ('Haval', 'Haval'),
        ('Honda', 'Honda'),
        ('Hyundai', 'Hyundai'),
        ('Jeep', 'Jeep'),
        ('Jetour', 'Jetour'),
        ('JMC', 'JMC'),
        ('Kia', 'Kia'),
        ('Land Rover', 'Land Rover'),
        ('Mazda', 'Mazda'),
        ('Mercedes Benz', 'Mercedes Benz'),
        ('Mitsubishi', 'Mitsubishi'),
        ('Nissan', 'Nissan'),
        ('Peugeot', 'Peugeot'),
        ('Renault', 'Renault'),
        ('Seat', 'Seat'),
        ('Subaru', 'Subaru'),
        ('Toyota', 'Toyota'),
        ('Volvo', 'Volvo'),
        ('VW', 'VW'),
        ('Zuzuki', 'Zuzuki'),
]

# todos los servicios que se le pueden hacer a un auto
SERVICE_TYPE_CHOICES = [

('Filtro de aire', 'Filtro de aire'),
('Filtro de aceite', 'Filtro de aceite'),
('Cambio aceite', 'Cambio aceite'),
('Cambio pastillas de freno', 'Cambio pastillas de freno'),
('Filtro de combustible', 'Filtro de combustible'),
('Cambio de lubricación de transmisión', 'Cambio de lubricación de transmisión'),
('Cambio Correa de Distribución ', 'Cambio Correa de Distribución'),
('Cambio de amortiguadores', 'Cambio de amortiguadores'),
('Cambio de cubiertas', 'Cambio de cubiertas'),
('Cambio de batería', 'Cambio de batería'),
('Carga Combustible', 'Carga Combustible'),
('Chapista', 'Chapista'),
('Tren delantero', 'Tren delantero'),
('Electricidad', 'Electricidad'),
('Pinchadura', 'Pinchadura'),
('No Listado', 'No Listado'),

]

# Taller mecánico. Los mecánicos de un mismo taller comparten sus vehículos y servicios.
class Garage(models.Model):
    name = models.CharField(max_length=100, verbose_name='Nombre del Taller')
    phone = models.CharField(max_length=20, blank=True, verbose_name='Teléfono')
    address = models.CharField(max_length=255, blank=True, verbose_name='Dirección')
    city = models.CharField(max_length=100, blank=True, verbose_name='Ciudad')
    created_at = models.DateField(auto_now_add=True, verbose_name='Fecha de Alta')
    # un taller nuevo no aparece en la lista que ven los particulares hasta que se aprueba
    # desde el admin (evita que alguien se haga pasar por otro taller)
    is_approved = models.BooleanField(default=False, verbose_name='Aprobado')

    class Meta:
        verbose_name = 'Taller'
        verbose_name_plural = 'Talleres'
        ordering = ['name']

    def __str__(self):
        # se muestra así en las listas: "Taller Pérez – Montevideo"
        if self.city:
            return f"{self.name} – {self.city}"
        return self.name


class Vehicle(models.Model):

    def current_year():
        return datetime.date.today().year
    
    owner = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='Titular', related_name='vehicle_owner')
    plate = models.CharField(max_length=10, verbose_name='Patente')
    brand = models.CharField(max_length=50, choices=BRAND_CHOICES, verbose_name='Marca')
    moddel = models.CharField(max_length=50, verbose_name='Modelo')
    year = models.IntegerField(default=current_year, verbose_name='Año')
    color = models.CharField(max_length=50, verbose_name='Color')
    mileage = models.IntegerField(verbose_name='Kilometraje')
    # taller asignado: lo ven todos los mecánicos de ese taller
    garage = models.ForeignKey(Garage, on_delete=models.SET_NULL, blank=True, null=True, verbose_name='Taller Asignado', related_name='vehicles')
    created_at = models.DateField(auto_now_add=True, verbose_name='Fecha Creación')
    
    def __str__(self):
        return self.plate
    
    def save(self, *args, **kwargs):
        self.plate = self.plate.upper()
        super().save(*args, **kwargs)

    def total_service_cost(self):
        from django.db.models import Sum
        return self.service_set.aggregate(total_cost=Sum('cost'))['total_cost'] or 0

# listamos los servicios que puede recibir el vehiculo
class Service(models.Model):
    
    def current_year():
        return datetime.date.today().year
    
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, verbose_name='Patente')
    date = models.DateField(default=timezone.now, verbose_name='Fecha Servicio')
    kilometers = models.IntegerField(default=0, verbose_name='Kilometraje')
    service_type = models.CharField(max_length=500, choices=SERVICE_TYPE_CHOICES, verbose_name='Tipo de Servicio')
    coments = models.TextField(verbose_name='Comentarios', blank=True)
    #coments = models.TextField(verbose_name='Comentarios', blank=True, help_text="Indique cualquier cosa que desee comentar")
    cost = models.IntegerField(verbose_name='Costo del Servicio')
    # taller que hizo el trabajo (vacío = lo cargó el dueño del auto)
    garage = models.ForeignKey(Garage, on_delete=models.SET_NULL, blank=True, null=True, verbose_name='Taller', related_name='services')
    # usuario que cargó el servicio
    author = models.ForeignKey(User, on_delete=models.SET_NULL, blank=True, null=True, verbose_name='Cargado por', related_name='authored_services')
    created_at = models.DateField(auto_now_add=True, verbose_name='Fecha Servicio')

    def __str__(self):
        return self.service_type
    
    def total_service_cost(self):
        return self.service_set.aggregate(total_cost=models.Sum('cost'))['total_cost'] or 0
