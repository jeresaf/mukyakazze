from django.contrib.auth import logout

class SessionVersionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and request.session.get('account_version') != request.user.session_version:
            logout(request)
        return self.get_response(request)


class AdminNoStoreMiddleware:
    """Do not allow private admin responses to be stored in HTTP caches."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path_info.startswith(('/api/v1/admin/', '/api/v1/magazine-receipts/')):
            # Preserve the existing stricter media response contract.
            if response.get('Cache-Control') != 'private, no-store':
                response['Cache-Control'] = 'no-store'
        return response
