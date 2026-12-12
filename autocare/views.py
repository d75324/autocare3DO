from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, get_user_model
from django.views.generic import TemplateView, ListView, DetailView
from .models import Vehicle, Service
from django.views import View
from .forms import RegisterForm, ProfileForm, UserForm, VehicleForm, ServiceForm, AddMechanicForm
from .utils import (is_mechanic, get_group_names, can_add_vehicle, MAX_VEHICULOS_PARTICULAR,
                    get_user_garage_id, visible_vehicles, visible_services, with_visible_cost,
                    is_garage_manager)
from .models import Garage
from accounts.models import Profile
from django.db import transaction
from django.http import Http404
from django.contrib.auth.models import Group, User
from django.contrib import messages
from django.urls import reverse, reverse_lazy
from django.views.generic.edit import DeleteView, UpdateView
from django.contrib.auth.views import LoginView
from autocare.forms import LoginForm
import csv, logging
from django.http import HttpResponse, HttpResponseRedirect
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q

# importo estos recursos para crear una vista personalizada de restablecimiento de contraseña
#from django.contrib.auth.views import PasswordResetView
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.conf import settings


# Qué vehículos y servicios puede ver cada usuario se decide en utils.py
# (visible_vehicles / visible_services). Para cualquier otro vehículo las vistas
# devuelven 404 (no 403), así no se revela qué IDs existen.


def garage_vehicles(user):
    """Vehículos del taller del usuario que no son suyos (la lista "de tu taller")."""
    garage_id = get_user_garage_id(user)
    if not garage_id:
        return Vehicle.objects.none()
    return with_visible_cost(Vehicle.objects.filter(garage_id=garage_id).exclude(owner=user), user)


# pagina de antes de loguearse
class CeroView(TemplateView):
    template_name = 'cero.html'


# pagina de inicio, sin loguearse
class HomeView(TemplateView):
    template_name = 'home.html'
    logger = logging.getLogger(__name__)


    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Contar la cantidad de vehículos registrados
        context['total_vehicles'] = Vehicle.objects.count()

        # Contar la cantidad de servicios registrados
        context['total_services'] = Service.objects.count()

        # Contar la cantidad de mecánicos (usuarios en el grupo "Mecanicos")
        try:
            mecanicos_group = Group.objects.get(name='Mecanicos')
            context['total_mechanics'] = User.objects.filter(groups=mecanicos_group).count()
        except Group.DoesNotExist:
            context['total_mechanics'] = 0
        
        # Contar todos los usuarios registrados
        context['total_users'] = User.objects.count()

        # Contar usuarios en el grupo "Particulares"
        try:
            particulares_group = Group.objects.get(name='Particulares')
            context['total_particulares'] = User.objects.filter(groups=particulares_group).count()
        except Group.DoesNotExist:
            context['total_particulares'] = 0

        return context


# pagina de Features
class VersionesView(TemplateView):
    template_name = 'versiones.html'



class PricingView(TemplateView):
    template_name = 'pricing.html'


# registro de usuarios
class RegisterView(View):

    def get(self, request):
        data = {
            'form' : RegisterForm()
        }
        return render(request, 'registration/register.html', data)

    def post(self, request):
        user_creation_form = RegisterForm(data=request.POST)
        if user_creation_form.is_valid():
            user = user_creation_form.save()
            if user_creation_form.is_garage:
                messages.info(request, 'Tu taller quedó registrado y está pendiente de aprobación. '
                                       'Mientras tanto podés usar AutoCare y cargar tus vehículos. '
                                       'Cuando esté aprobado, tus clientes van a poder elegirlo.')
            user = authenticate(username=user.email, password=request.POST['password1'])
            if user is not None:
                login(request, user)
                return redirect('profile')
        else:
            data = {
                'form': user_creation_form
            }
            return render(request, 'registration/register.html', data)


# pagina de perfil
class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = 'profile/profile.html'

    def get_context_data(self, user_form=None, profile_form=None, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        mechanic = is_mechanic(user)
        # se pasa explícitamente para que la página no dependa del context processor
        context['is_mechanic'] = mechanic

        owned_vehicles = with_visible_cost(Vehicle.objects.filter(owner=user), user)
        context['object_list'] = owned_vehicles
        context['cantidad_vehiculos'] = owned_vehicles.count()

        # vehículos asignados al taller: solo tienen sentido para mecánicos
        if mechanic:
            context['assigned_vehicles'] = garage_vehicles(user)
        else:
            context['assigned_vehicles'] = Vehicle.objects.none()

        # nombre del grupo (Mecanicos / Particulares) para mostrar en la card
        group_names = sorted(get_group_names(user))
        context['group_name'] = group_names[0] if group_names else ''

        # si vienen formularios con errores (desde post), se usan esos
        context['user_form'] = user_form or UserForm(instance=user)
        context['profile_form'] = profile_form or ProfileForm(instance=user.profile)
        return context

    def post(self, request, *args, **kwargs):
        user = request.user
        user_form = UserForm(request.POST, instance=user)
        profile_form = ProfileForm(request.POST, request.FILES, instance=user.profile)

        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            # si todo está ok, redirecciono a la página de perfil actualizada
            return redirect('profile')

        # si alguno de los datos no es válido, se vuelve a mostrar el perfil con los errores
        context = self.get_context_data(user_form=user_form, profile_form=profile_form)
        return self.render_to_response(context)


class VehicleListView(LoginRequiredMixin, ListView):
    model = Vehicle
    template_name = 'cars.html'
    context_object_name = 'vehicles'

    def get_queryset(self):
        return with_visible_cost(Vehicle.objects.filter(owner=self.request.user), self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        user_vehicles = self.object_list
        context.setdefault('form', VehicleForm(user=user))
        context['object_list'] = user_vehicles
        context['cantidad_vehiculos'] = user_vehicles.count()

        # vehículos asignados al taller del mecánico
        if is_mechanic(user):
            context['assigned_vehicles'] = garage_vehicles(user)
        else:
            context['assigned_vehicles'] = Vehicle.objects.none()
        return context

    def post(self, request, *args, **kwargs):
        # el límite de vehículos se valida también en el servidor (no solo ocultando el botón)
        cantidad = Vehicle.objects.filter(owner=request.user).count()
        if not can_add_vehicle(request.user, cantidad):
            messages.error(
                request,
                f'Alcanzaste el máximo de {MAX_VEHICULOS_PARTICULAR} vehículos para cuentas particulares.'
            )
            return redirect('profile')

        form = VehicleForm(request.POST, user=request.user)
        if form.is_valid():
            vehicle = form.save(commit=False)
            vehicle.owner = request.user
            # el auto que carga un mecánico queda en su taller
            if is_mechanic(request.user):
                vehicle.garage_id = get_user_garage_id(request.user)
            vehicle.save()
            return redirect('profile')

        self.object_list = self.get_queryset()
        context = self.get_context_data(form=form)
        return self.render_to_response(context)


# Aquí vamos a agregar un botón para descargar en CSV todos los servicios hechos al auto.
class VehicleDetailView(LoginRequiredMixin, DetailView):
    model = Vehicle
    template_name = 'vehicle_detail.html'

    def get_queryset(self):
        # dueño o mecánicos del taller asignado
        return visible_vehicles(self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # solo los servicios que este usuario puede ver (un taller no ve los de otro)
        services = (visible_services(self.request.user)
                    .filter(vehicle=self.object)
                    .select_related('author')
                    .order_by('-date', '-id'))
        context['services'] = services
        context['total_cost'] = sum(service.cost for service in services)
        return context



class AddServiceView(LoginRequiredMixin, TemplateView):
    #model = Service
    template_name = 'service.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form'] = ServiceForm(user=self.request.user)
        return context

    def get(self, request, pk, *args, **kwargs):
        context = self.get_context_data()
        vehicle = get_object_or_404(visible_vehicles(request.user), pk=pk)
        last_service = Service.objects.filter(vehicle=vehicle).order_by('-date').first() # ultimo kilometraje
        initial_kilometers = last_service.kilometers if last_service else vehicle.mileage

        context['form'] = ServiceForm(
            initial={'vehicle': vehicle, 'kilometers': initial_kilometers},
            user=request.user
        )
        return self.render_to_response(context)

    def post(self, request, pk, *args, **kwargs):
        vehicle = get_object_or_404(visible_vehicles(request.user), pk=pk)
        form = ServiceForm(request.POST, user=request.user)  # Paso el usuario al formulario
        if form.is_valid():
            service = form.save(commit=False)
            # quién lo cargó y qué taller lo hizo (vacío si lo carga un particular)
            service.author = request.user
            service.garage_id = get_user_garage_id(request.user) if is_mechanic(request.user) else None
            service.save()
            # actualizo el kilometraje del vehículo al que realmente se le cargó el servicio
            vehicle = service.vehicle
            vehicle.mileage = service.kilometers
            vehicle.save() # guardado!
            return redirect('profile')
        context = self.get_context_data()
        context['form'] = form
        return self.render_to_response(context)


# vista del histórico de servicios - nop!
class ServicesView(LoginRequiredMixin, ListView):
    model = Service
    template_name = 'servicelist.html'
    context_object_name = 'object_list'

    def get_queryset(self):
        if self.request.user.is_anonymous:
            return Service.objects.none()
        else:
            return visible_services(self.request.user).select_related('vehicle', 'author')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context['user_form'] = UserForm(instance=user)
        context['profile_form'] = ProfileForm(instance=user.profile)
        return context


class VehicleServiceListView(TemplateView):
    pass


class VehicleUpdateView(LoginRequiredMixin, UpdateView):
    """Editar los datos del auto y, si el dueño quiere, cambiarlo de taller.
    Solo el dueño puede editarlo; a cualquier otro usuario se le responde 404."""
    model = Vehicle
    form_class = VehicleForm
    template_name = 'vehicle_edit.html'

    def get_queryset(self):
        return Vehicle.objects.filter(owner=self.request.user)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user  # el mecánico no ve el campo taller
        return kwargs

    def form_valid(self, form):
        old_garage_id = Vehicle.objects.filter(pk=self.object.pk).values_list('garage_id', flat=True).first()
        response = super().form_valid(form)
        if self.object.garage_id != old_garage_id:
            if self.object.garage:
                messages.success(self.request, f'Listo: el vehículo {self.object.plate} ahora está asignado a {self.object.garage}.')
            else:
                messages.success(self.request, f'Listo: el vehículo {self.object.plate} ya no tiene taller asignado.')
        else:
            messages.success(self.request, f'Se guardaron los cambios del vehículo {self.object.plate}.')
        return response

    def get_success_url(self):
        return reverse('vehicle_detail', args=[self.object.pk])


class VehicleDeleteView(LoginRequiredMixin, DeleteView):
    model = Vehicle
    template_name = 'vehicle_confirm_delete.html'
    success_url = reverse_lazy('profile')

    def get_queryset(self):
        # solo el dueño puede borrar; el mecánico asignado no
        return Vehicle.objects.filter(owner=self.request.user)

    def delete(self, request, *args, **kwargs):
        self.object = self.get_object()
        self.object.service_set.all().delete()  # acá se borran también los servicios asociados
        return super().delete(request, *args, **kwargs)


class CustomLoginView(LoginView):
    form_class = LoginForm
    template_name = 'registration/login.html'


# vista para descargar el CSV con el listado de los servicios realizados a un vehículo.
class DownloadCSVView(LoginRequiredMixin, View):
    def get(self, request, *args, **kwargs):
        # obtenemos el ID del vehículo desde el argumento de la URL;
        # solo el dueño o los mecánicos del taller asignado pueden descargarlo
        vehicle_id = self.kwargs['vehicle_id']
        vehicle = get_object_or_404(visible_vehicles(request.user), id=vehicle_id)

        # creamos respuesta HTTP con el tipo de contenido CSV
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="Servicios_{vehicle.plate}.csv"'

        # creamos el CSV, definimos las cabeceras
        writer = csv.writer(response)
        writer.writerow(['Patente', 'Fecha Servicio', 'Kilometraje', 'Costo del Servicio', 'Tipo de Servicio', 'Comentarios'])

        # agregamos los datos de cada servicio
        # el dueño descarga todo el historial; el mecánico, solo lo que hizo su taller
        services = visible_services(request.user).filter(vehicle=vehicle).order_by('date', 'id')
        for service in services:
            writer.writerow([
                vehicle.plate,
                service.date.strftime('%Y-%m-%d'),
                service.kilometers,
                service.cost,
                service.service_type,
                service.coments
            ])

        return response


CustomUser = get_user_model()

class MechanicsView(TemplateView):
    template_name = 'mechanics.html'

    def get_context_data(self, **kwargs):
        # contexto inicial
        context = super().get_context_data(**kwargs)
        
        # obtener la lista de usuarios del grupo 'Mecánicos'
        mecanicos_list = CustomUser.objects.filter(groups__name='Mecanicos').order_by('username')
        
        # 3. Agregar los datos al contexto
        context['mecanicos_list'] = mecanicos_list
        context['total_mechanics'] = mecanicos_list.count()
        
        return context


# --- Mi taller (solo para el Responsable del taller) ------------------------------
class GarageManagerMixin(LoginRequiredMixin):
    """Solo el Responsable de un taller puede entrar. A cualquier otro usuario se le
    responde 404 (no se revela que la página existe)."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not is_garage_manager(request.user):
            raise Http404
        return super().dispatch(request, *args, **kwargs)

    def get_garage(self):
        return self.request.user.profile.garage


class MyGarageView(GarageManagerMixin, View):
    template_name = 'my_garage.html'

    def render_page(self, request, form):
        garage = self.get_garage()
        members = (User.objects.filter(profile__garage=garage)
                   .select_related('profile')
                   .order_by('profile__garage_role', 'first_name', 'last_name'))
        return render(request, self.template_name, {
            'garage': garage,
            'members': members,
            'form': form,
        })

    def get(self, request):
        return self.render_page(request, AddMechanicForm(garage=self.get_garage()))

    def post(self, request):
        form = AddMechanicForm(request.POST, garage=self.get_garage())
        if form.is_valid():
            mechanic = form.save()
            messages.success(request, f'Listo: {mechanic.get_full_name()} ya es parte de tu taller. '
                                      f'Pasale su email y la contraseña provisoria; '
                                      f'la primera vez que entre le vamos a pedir que la cambie.')
            return redirect('my_garage')
        return self.render_page(request, form)


class RemoveMechanicView(GarageManagerMixin, View):
    """Quita a un mecánico del taller: deja de ver los autos y servicios del taller.
    Los autos del taller que figuran a su nombre (los que cargó él) pasan al Responsable,
    para que no se lleve el acceso a esos clientes."""

    def post(self, request, user_id):
        garage = self.get_garage()
        # solo mecánicos de MI taller; el Responsable no se puede quitar a sí mismo
        profile = get_object_or_404(Profile, user_id=user_id, garage=garage, garage_role='mechanic')
        mechanic = profile.user
        with transaction.atomic():
            moved = Vehicle.objects.filter(owner=mechanic, garage=garage).update(owner=request.user)
            Profile.objects.filter(pk=profile.pk).update(garage=None, garage_role='')
        text = f'{mechanic.get_full_name() or mechanic.username} ya no forma parte de tu taller.'
        if moved:
            text += f' Los {moved} vehículo(s) del taller que había cargado quedaron a tu nombre.'
        messages.success(request, text)
        return redirect('my_garage')
