from django.contrib import admin

from ..models import (Person, Organization, Contact, ContactGroup, ContactRole, InterpersonalTie)


# @admin.register(Comment)
# class CommentAdmin(admin.ModelAdmin):
#     list_display = ['text', 'created_on', 'updated_on']
#
#
# @admin.register(SocialMediaAccount)
# class SocialMediaAccountAdmin(admin.ModelAdmin):
#     list_display = ['handle', 'platform', 'url']

@admin.register(Person)
class PersonAdmin(admin.ModelAdmin):
    list_display = ['id', 'first_name', 'last_name', 'sex', 'birth_date', 'political_party', 'ocd_person_id']
    ordering = ['last_name', 'first_name', 'birth_date']

@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ['person', 'work_email', 'work_phone', 'personal_email', 'personal_phone']


@admin.register(ContactRole)
class ContactRoleAdmin(admin.ModelAdmin):
    list_display = ['name']


@admin.register(ContactGroup)
class ContactGroupAdmin(admin.ModelAdmin):
    list_display = ['name']

@admin.register(InterpersonalTie)
class InterpersonalTieAdmin(admin.ModelAdmin):
    list_display = ['person1', 'tie_strength', 'tie_affinity', 'person2']
