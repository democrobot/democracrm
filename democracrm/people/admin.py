from django.contrib import admin

from .models import Contact, ContactRole, ContactGroup, InterpersonalTie


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ['full_name']


@admin.register(ContactRole)
class ContactRoleAdmin(admin.ModelAdmin):
    list_display = ['name']


@admin.register(ContactGroup)
class ContactGroupAdmin(admin.ModelAdmin):
    list_display = ['name']

@admin.register(InterpersonalTie)
class InterpersonalTieAdmin(admin.ModelAdmin):
    list_display = ['person1', 'tie_strength', 'tie_affinity', 'person2']
