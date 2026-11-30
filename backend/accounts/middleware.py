from django.conf import settings
from django.contrib.auth import logout

from .strong_auth import privileged

class SessionVersionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            stale = request.session.get('account_version') != request.user.session_version
            weak = (settings.MFA_MODE == 'enforced' and request.session.get('security_level') != 'mfa'
                    and privileged(request.user))
            if stale or weak:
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
