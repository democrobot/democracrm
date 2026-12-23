from django.conf import settings


def public_keys(request):
    """Browser-side API keys that templates need. These are public by
    nature (the browser sends them), so restrict each one to the site's
    domains in the provider's dashboard."""
    return {
        'MAPTILER_API_KEY': settings.MAPTILER_API_KEY,
        'POSTHOG_API_KEY': settings.POSTHOG_API_KEY,
        'POSTHOG_HOST': settings.POSTHOG_HOST,
    }
