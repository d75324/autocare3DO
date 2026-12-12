from django.urls import path
from .views import HomeView, PricingView, RegisterView, VersionesView, CeroView, ProfileView, VehicleListView, AddServiceView, ServicesView, VehicleServiceListView, VehicleDetailView, VehicleDeleteView, DownloadCSVView, MechanicsView, MyGarageView, RemoveMechanicView, VehicleUpdateView
from autocare.views import CustomLoginView
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('', HomeView.as_view(), name='home'),
    path('pricing/', PricingView.as_view(), name='pricing'),
    path('vehicles/', VehicleListView.as_view(), name='vehicle_list'),
    path('vehicles/<int:pk>/', VehicleDetailView.as_view(), name='vehicle_detail'),
    path('vehicles/<int:pk>/crear-servicio', AddServiceView.as_view(), name='add_service'),
    path('register/', RegisterView.as_view(), name='register'), # url de registro de nuevo usuario
    path('versiones/', VersionesView.as_view(), name='versiones'),
    path('profile/', ProfileView.as_view(), name='profile'),
    path('servicelist/', ServicesView.as_view(), name='servicelist'),
    path('vehicles/<int:pk>/editar/', VehicleUpdateView.as_view(), name='vehicle_edit'),
    path('vehicles/<int:pk>/delete/', VehicleDeleteView.as_view(), name='vehicle_delete'),
    path('login/', CustomLoginView.as_view(), name='login'),
    path('services/download/<int:vehicle_id>/', DownloadCSVView.as_view(), name='download_csv'),
    path('mechanics/', MechanicsView.as_view(), name='mechanics'),
    path('mi-taller/', MyGarageView.as_view(), name='my_garage'),
    path('mi-taller/quitar/<int:user_id>/', RemoveMechanicView.as_view(), name='remove_mechanic'),

]
