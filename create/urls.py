from django.urls import path
from . import views

urlpatterns = [
    path('api/generate-medical-history-pdf/', views.generate_medical_history_pdf, name='generate_medical_history_pdf'),
]