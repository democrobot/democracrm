from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.utils.translation import gettext_lazy as _

from ..models import OrganizationAccount, UserAccount


class UserAccountCreationForm(AdminUserCreationForm):
    class Meta:
        model = UserAccount
        fields = ('email',)


class UserAccountChangeForm(UserChangeForm):
    class Meta:
        model = UserAccount
        fields = '__all__'


@admin.register(UserAccount)
class UserAccountAdmin(UserAdmin):
    """Django's user admin, adapted for logging in by email."""

    form = UserAccountChangeForm
    add_form = UserAccountCreationForm
    list_display = ['email', 'first_name', 'last_name', 'is_active', 'is_staff', 'is_superuser']
    list_filter = ['is_active', 'is_staff', 'is_superuser', 'groups']
    search_fields = ['email', 'first_name', 'last_name']
    ordering = ['email']
    readonly_fields = ['last_login', 'date_joined']
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        (_('Personal info'), {'fields': ('first_name', 'last_name')}),
        (_('Permissions'), {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        (_('Important dates'), {'fields': ('last_login', 'date_joined')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'usable_password', 'password1', 'password2'),
        }),
    )


@admin.register(OrganizationAccount)
class OrganizationAccountAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'territory']
    prepopulated_fields = {'slug': ['name']}
    search_fields = ['name']
