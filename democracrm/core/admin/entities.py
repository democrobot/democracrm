from django.contrib import admin

from ..models import (Person, Organization, Contact, ContactGroup, ContactRole, InterpersonalTie)

# class MyAdminSite(admin.AdminSite):
#     site_header = 'Monty Python administration'
#
#
# admin_site = MyAdminSite(name='myadmin')
# #admin_site.register(MyModel)


# @admin.register(Comment)
# class CommentAdmin(admin.ModelAdmin):
#     list_display = ['text', 'created_on', 'updated_on']
#
#
# @admin.register(SocialMediaAccount)
# class SocialMediaAccountAdmin(admin.ModelAdmin):
#     list_display = ['handle', 'platform', 'url']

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
