from django.contrib import admin
from django.urls import include, path

from . import tiles, views

urlpatterns = [
    path('', views.index),
    path('address-lookup', views.address_lookup),
    path('us/', views.us_index, name='us_index'),
    path('us/tiles/<int:congress>/<int:z>/<int:x>/<int:y>.mvt', tiles.congress_tile, name='congress_tile'),
    path('us/pa/', views.us_pa_index),
    path('us/pa.geojson', views.us_pa_geojson)
]
