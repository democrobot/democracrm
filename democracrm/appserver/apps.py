from django.contrib.admin.apps import AdminConfig as BaseAdminConfig


class AdminConfig(BaseAdminConfig):
    """django.contrib.admin, using the site class in appserver/admin_site.py."""

    default_site = 'appserver.admin_site.ProjectAdminSite'
