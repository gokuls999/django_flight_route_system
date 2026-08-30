from django.urls import path
from .views import analysis, dashboard

urlpatterns = [path("", dashboard, name="dashboard"), path("analysis/", analysis, name="analysis")]

