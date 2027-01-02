from django.contrib import admin

from .accounts import *
from .entities import *
from .identifiers import *
from .places import *


class MyAdminSite(admin.AdminSite):
    site_header = 'Monty Python administration'


admin_site = MyAdminSite(name='myadmin')
#admin_site.register(MyModel)