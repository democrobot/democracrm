from django.contrib import admin

from ..models import ExternalIdentifier


@admin.register(ExternalIdentifier)
class ExternalIdentifierAdmin(admin.ModelAdmin):
    list_display = ['scheme', 'value', 'content_type', 'content_object']
    list_filter = ['scheme', 'content_type']
    search_fields = ['value']
