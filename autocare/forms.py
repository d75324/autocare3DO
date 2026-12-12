from django.db.models import Q
from django import forms
from django.contrib.auth import password_validation
from django.db import transaction
from django.contrib.auth.models import User, Group
from .models import Vehicle, Service, Garage
from .utils import is_mechanic, visible_vehicles
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from accounts.models import Profile
from django.core.exceptions import ValidationError
from accounts.utils import validate_name_field, validate_email_username
from django_countries.fields import CountryField
from django_countries.widgets import CountrySelectWidget
import re

class LoginForm(AuthenticationForm):
    username = forms.EmailField(label='Correo Electrónico')
    
    def confirm_login_allowed(self, user):
        if not user.is_active:
            raise forms.ValidationError('Esta cuenta está inactiva.', code='inactive')

### --- FORMULARIO DE REGISTRO DE NUEVOS USUARIOS --- ###
ACCOUNT_TYPE_CHOICES = [
    ('particular', 'Soy particular'),
    ('garage', 'Tengo un taller'),
]

class RegisterForm(UserCreationForm):
    email = forms.EmailField(label='Correo Electrónico')
    first_name = forms.CharField(label='Nombre')
    last_name = forms.CharField(label='Apellido')
    # tipo de cuenta: particular (grupo Particulares) o taller (grupo Mecanicos + taller nuevo)
    account_type = forms.ChoiceField(choices=ACCOUNT_TYPE_CHOICES, initial='particular', label='Tipo de cuenta')
    # datos del taller: solo se piden si elige "Tengo un taller"
    garage_name = forms.CharField(max_length=100, required=False, label='Nombre del taller')
    garage_city = forms.CharField(max_length=100, required=False, label='Ciudad del taller')
    garage_phone = forms.CharField(max_length=20, required=False, label='Teléfono del taller')
    country = CountryField(
        blank_label="Seleccione un país",
    ).formfield(
        required=True,
        widget=CountrySelectWidget(attrs={
            'class': 'form-select',
        }),
        error_messages={
            'required': 'Por favor seleccione su país de residencia.'
        }
    )

    class Meta:
        model = User
        # fields = ['email', 'first_name', 'last_name'] ## ATENTO: UserCreationForm ya maneja internamente password1 y password2 ###
        # fields = ['email', 'first_name', 'last_name', 'password1', 'password2']
        fields = ['email', 'first_name', 'last_name', 'account_type', 'country']

    def clean(self):
        cleaned_data = super().clean()
        # si registra un taller, los datos del taller son obligatorios
        if cleaned_data.get('account_type') == 'garage':
            required = {
                'garage_name': 'Ingresá el nombre del taller.',
                'garage_city': 'Ingresá la ciudad del taller.',
                'garage_phone': 'Ingresá el teléfono del taller.',
            }
            for field, message in required.items():
                value = (cleaned_data.get(field) or '').strip()
                if not value:
                    self.add_error(field, message)
                else:
                    cleaned_data[field] = value
        return cleaned_data

    @property
    def is_garage(self):
        return self.cleaned_data.get('account_type') == 'garage'
    
    ## -- VALIDAR LOS CARACTERES QUE SE INGRESAN EN EL FORMULARIO DE REGISTRO -- ##

    def clean_email(self):
        """Valida el email del formulario usando la lógica de utils.py"""
        email = self.cleaned_data.get('email')
        return validate_email_username(email)
    
    def clean_first_name(self): # valido first_name
        """Valida el Nombre (first_name)"""
        first_name = self.cleaned_data.get('first_name') 
        return validate_name_field(first_name, "Nombre")  # ver accounts/utils.py
    
    def clean_last_name(self): # valido last_name
        """Valida el Apellido (last_name)"""
        last_name = self.cleaned_data.get('last_name') 
        return validate_name_field(last_name, "Apellido")

    ## -- FIN validación de caracteres en formulario de registro -- ##

# START COMMENTED
    
    # def _validate_name_field(self, value, field_name): 
    #     """Método común para validar nombres y apellidos""" 
    #     if not value: 
    #         raise ValidationError(f'El {field_name} es obligatorio.')         
    #     # Eliminar espacios al inicio y final 
    #     value = value.strip() 
        
    #     # 1. Validar que solo contenga letras, espacios, ñ, tildes y guiones 
    #     # Permitir caracteres Unicode (para ñ, tildes, etc.) 
    #     if not re.match(r'^[A-Za-záéíóúÁÉÍÓÚñÑüÜ\s\-]+$', value): 
    #         raise ValidationError( 
    #             f'El {field_name} solo debe contener letras, espacios, ñ, tildes y guiones.' 
    #         ) 
        
    #     # 2. Validar que no contenga URLs o caracteres sospechosos 
    #     suspicious_patterns = [ 
    #         r'https?://',      # URLs 
    #         r'www\.',          # URLs sin http 
    #         r'\.com',          # Dominios 
    #         r'\.org',          # Dominios 
    #         r'<[^>]+>',        # Tags HTML 
    #         r'[{}()\[\]]',     # Corchetes y llaves 
    #         r'[#@$%^&*+=]',    # Caracteres especiales comunes en spam 
    #         r'código',         # Palabras clave sospechosas 
    #         r'codigo', 
    #         r'descuento', 
    #         r'promoción', 
    #         r'bugs', 
    #         r'seguridad', 
    #     ] 
        
    #     for pattern in suspicious_patterns: 
    #         if re.search(pattern, value, re.IGNORECASE): 
    #             raise ValidationError( 
    #                 f'El {field_name} contiene caracteres o palabras no permitidas.' 
    #             ) 
        
    #     # 3. Validar longitud mínima y máxima 
    #     if len(value) < 3: 
    #         raise ValidationError(f'El {field_name} debe tener al menos 3 caracteres.') 
    #     if len(value) > 30: 
    #         raise ValidationError(f'El {field_name} no puede exceder los 30 caracteres.') 
        
    #     # 4. Validar que no sea solo espacios 
    #     if value.isspace(): 
    #         raise ValidationError(f'El {field_name} no puede estar vacío.') 
        
    #     return value.title()  # Capitalizar el nombre

# END COMMENTED

    def clean_email(self):
        # traigo el email que escribió el usuario
        email_field = self.cleaned_data['email']
        
        # aplico utils.py (Limpia espacios, minúsculas y valida)
        email_field = validate_email_username(email_field)
        
        # si el morocho ya existe, avisa:
        if User.objects.filter(email=email_field).exists():
            raise forms.ValidationError('Este correo electrónico ya se encuentra registrado')
            
        return email_field
        
    # def clean_email(self): ## esto andaba pero no verificaba el email
    #     email_field = self.cleaned_data['email']
    #     if User.objects.filter(email=email_field).exists():
    #         raise forms.ValidationError('Este correo electrónico ya se encuentra registrado')
    #     return email_field

    def save(self, commit=True):
        """Guarda el email limpio en el campo username del usuario, le asigna su grupo y,
        si registra un taller, crea el taller (sin aprobar) y lo deja como Responsable."""
        user = super(RegisterForm, self).save(commit=False)
        user.username = self.cleaned_data['email']
        user.email = self.cleaned_data['email']
        if commit:
            with transaction.atomic():
                user.save()  # la señal crea el perfil
                profile_data = {'country': self.cleaned_data.get('country') or None}
                if self.is_garage:
                    user.groups.add(Group.objects.get_or_create(name='Mecanicos')[0])
                    garage = Garage.objects.create(
                        name=self.cleaned_data['garage_name'],
                        city=self.cleaned_data['garage_city'],
                        phone=self.cleaned_data['garage_phone'],
                        is_approved=False,
                    )
                    profile_data.update(garage=garage, garage_role='manager')
                else:
                    user.groups.add(Group.objects.get_or_create(name='Particulares')[0])
                Profile.objects.filter(user=user).update(**profile_data)
        return user


# Formulario para editar la información de los usuarios. Como estoy usando
# dos tablas, una parte va a impactar en User y otra parte en Profile
class UserForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name']


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ['image', 'address', 'location', 'city', 'telephone']


# formulario para carga de vehiculos
class VehicleForm(forms.ModelForm):
    class Meta:
        model = Vehicle
        fields = ['plate', 'brand', 'moddel', 'year', 'color', 'mileage', 'garage']

    def __init__(self, *args, **kwargs):
        # user: quien carga el auto (en el admin no se pasa y se ven todos los talleres)
        user = kwargs.pop('user', None)
        super(VehicleForm, self).__init__(*args, **kwargs)
        if user is not None and is_mechanic(user):
            # el auto que carga un mecánico queda en su propio taller (lo asigna la vista)
            del self.fields['garage']
        else:
            # el particular elige un taller de la lista ("Taller Pérez – Montevideo").
            # Con user (pantalla de alta) solo se ofrecen talleres aprobados; en el admin, todos.
            garages = Garage.objects.all()
            if user is not None:
                approved = Q(is_approved=True)
                # al editar, el taller que ya tiene el auto sigue en la lista aunque no esté aprobado
                if self.instance.pk and self.instance.garage_id:
                    approved |= Q(pk=self.instance.garage_id)
                garages = garages.filter(approved)
            self.fields['garage'].queryset = garages
            self.fields['garage'].label = 'Taller'
            self.fields['garage'].empty_label = 'Sin taller asignado'


# formulario para agregar vehiculos. Aca necesito que por default la placa sea la del vehiculo en el cual doy click...
class ServiceForm(forms.ModelForm):
    class Meta:
        model = Service
        fields = ['vehicle', 'date', 'kilometers', 'service_type', 'coments', 'cost']

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super(ServiceForm, self).__init__(*args, **kwargs)
        if user:
            # vehículos propios y los asignados a su taller
            self.fields['vehicle'].queryset = visible_vehicles(user)
            # (quién carga el servicio se guarda en Service.author y se ve como "Cargado por")
        else:
            self.fields['vehicle'].queryset = Vehicle.objects.none()
        self.fields['vehicle'].required = True
        self.fields['vehicle'].empty_label = None


# --- Mi taller: el Responsable agrega un mecánico ----------------------------------
class AddMechanicForm(forms.Form):
    """El Responsable crea la cuenta del mecánico con una contraseña provisoria.
    En su primer acceso, al mecánico se le pide que la cambie."""
    first_name = forms.CharField(max_length=30, label='Nombre')
    last_name = forms.CharField(max_length=30, label='Apellido')
    email = forms.EmailField(label='Correo electrónico (lo usa para ingresar)')
    password1 = forms.CharField(label='Contraseña provisoria', strip=False,
                                widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))
    password2 = forms.CharField(label='Repetir contraseña', strip=False,
                                widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))

    def __init__(self, *args, garage=None, **kwargs):
        self.garage = garage
        super().__init__(*args, **kwargs)

    def clean_first_name(self):
        return validate_name_field(self.cleaned_data.get('first_name'), "Nombre")

    def clean_last_name(self):
        return validate_name_field(self.cleaned_data.get('last_name'), "Apellido")

    def clean_email(self):
        email = validate_email_username(self.cleaned_data.get('email'))
        if User.objects.filter(Q(username__iexact=email) | Q(email__iexact=email)).exists():
            raise forms.ValidationError(
                'Ese email ya tiene una cuenta en AutoCare. Escribinos y lo sumamos a tu taller.'
            )
        return email

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')
        if password1 and password2 and password1 != password2:
            self.add_error('password2', 'Las contraseñas no coinciden.')
        elif password1:
            # mismas reglas de contraseña que en el registro
            user = User(username=cleaned_data.get('email') or '',
                        first_name=cleaned_data.get('first_name') or '',
                        last_name=cleaned_data.get('last_name') or '')
            try:
                password_validation.validate_password(password1, user)
            except ValidationError as error:
                self.add_error('password1', error)
        return cleaned_data

    def save(self):
        data = self.cleaned_data
        with transaction.atomic():
            user = User.objects.create_user(
                username=data['email'], email=data['email'], password=data['password1'],
                first_name=data['first_name'], last_name=data['last_name'],
            )  # la señal crea el perfil
            user.groups.add(Group.objects.get_or_create(name='Mecanicos')[0])
            Profile.objects.filter(user=user).update(
                garage=self.garage, garage_role='mechanic', must_change_password=True,
            )
        return user
