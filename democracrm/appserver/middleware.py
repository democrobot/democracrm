"""Project-wide middleware."""

# Browser features no page needs, so an injected script can't use them either.
PERMISSIONS_POLICY = ', '.join(
    f'{feature}=()'
    for feature in ('camera', 'display-capture', 'geolocation', 'microphone', 'payment', 'usb')
)


def permissions_policy(get_response):
    def middleware(request):
        response = get_response(request)
        response.headers.setdefault('Permissions-Policy', PERMISSIONS_POLICY)
        return response

    return middleware
