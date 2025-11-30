from django.urls import path
from . import views
urlpatterns=[
    path('', views.home, name='home'),
    path('route/',views.get_route,name='get_route')
]