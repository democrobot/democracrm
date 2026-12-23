"""
The project's admin site.

When ADMIN_REQUIRE_2FA is on, it is django-otp's OTPAdminSite: the login
form asks for a one-time code, and only staff who have verified a
two-factor device get in.
"""

from django.conf import settings
from django.contrib import admin
from django_otp.admin import OTPAdminSite

_Base = OTPAdminSite if settings.ADMIN_REQUIRE_2FA else admin.AdminSite


class ProjectAdminSite(_Base):
    def __init__(self, name='admin'):
        super().__init__(name)
