from django.contrib import admin
from django.urls import path, include
from dashboard import views as dashboard_views # Importamos las vistas del dashboard

urlpatterns = [
    path('admin/', admin.site.urls),
    # 1. Redirige la página principal (/) a /dashboard/
    path('', dashboard_views.home_redirect, name='home_redirect'),
    # 2. Agrupa todas las URLs de la aplicación dashboard bajo /dashboard/
    path('dashboard/', include('dashboard.urls')),
]
