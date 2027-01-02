"""Limit how often one visitor can use something expensive."""

from django.core.cache import cache

from appserver.client_ip import get_client_ip


def over_limit(request, name, limit, seconds):
    """Count this request, and say whether the visitor has passed the limit.

    Counts are kept per IP address in the cache, and start again `seconds`
    after the first request.
    """
    key = f'rate-limit:{name}:{get_client_ip(request)}'
    cache.add(key, 0, timeout=seconds)
    try:
        return cache.incr(key) > limit
    except ValueError:  # The count expired between the two calls.
        return False
