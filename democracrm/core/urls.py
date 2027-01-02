from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path
from django.views.generic import RedirectView

from . import tiles, views

urlpatterns = [
    path('', views.index, name='index'),
    path('address-lookup', views.address_lookup),
    path('account/user/log-in/', LoginView.as_view(template_name='core/login.html', redirect_authenticated_user=True), name='login'),
    path('account/user/log-out/', LogoutView.as_view(), name='logout'),
    path('bills/', views.bills, name='bills'),
    path('bills/<int:congress>/<slug:code>/<int:number>/', views.bill, name='bill'),
    path('people/<int:pk>/', views.person, name='person'),
    path('us/', RedirectView.as_view(pattern_name='index')),
    path('us/tiles/<slug:area>/<slug:districts>/<int:z>/<int:x>/<int:y>.mvt', tiles.district_tile),
    path('us/<slug:code>/', views.state, name='state'),
]
