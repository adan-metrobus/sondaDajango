from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard_view, name='dashboard'),
    # Apuntar a la nueva vista de descarga de Excel
    path('download-excel/', views.download_excel, name='download_excel'),
]
