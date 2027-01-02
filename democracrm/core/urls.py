from django.urls import path
from django.views.generic import RedirectView

from . import tiles, views

urlpatterns = [
    path('', views.index, name='index'),
    path('address-lookup', views.address_lookup),
    path('people/<int:pk>/', views.person, name='person'),
    path('us/', RedirectView.as_view(pattern_name='index')),
    path('us/tiles/<slug:area>/<slug:districts>/<int:z>/<int:x>/<int:y>.mvt', tiles.district_tile),
    path('us/<slug:code>/', views.state, name='state'),
]
