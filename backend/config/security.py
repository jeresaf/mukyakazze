from django.core.exceptions import ImproperlyConfigured


def validate_allowed_hosts(debug, hosts):
    if not debug and (not hosts or '*' in hosts):
        raise ImproperlyConfigured('Production requires a nonempty DJANGO_ALLOWED_HOSTS allowlist without a wildcard.')
