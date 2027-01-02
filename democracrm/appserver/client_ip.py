"""Work out a visitor's IP address, which login lockouts depend on."""

from ipaddress import ip_address

from django.conf import settings


def get_client_ip(request):
    """Return the address of whoever connected to our outermost proxy.

    Each proxy adds the address it was called from to the end of
    X-Forwarded-For. Anything before the entries our own proxies added came
    from the visitor and could be made up, so it is ignored.
    """
    count = settings.TRUSTED_PROXY_COUNT
    if count > 0:
        entries = request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')
        if len(entries) >= count:
            try:
                return str(ip_address(entries[-count].strip()))
            except ValueError:
                pass
    return request.META.get('REMOTE_ADDR')
