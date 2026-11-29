from ipaddress import ip_network
from django.core.exceptions import ImproperlyConfigured


def validate_allowed_hosts(debug, hosts):
    if not debug and (not hosts or '*' in hosts):
        raise ImproperlyConfigured('Production requires a nonempty DJANGO_ALLOWED_HOSTS allowlist without a wildcard.')


def parse_trusted_login_proxies(value):
    """Only explicit, narrow peer addresses/networks may assert a client IP."""
    networks = []
    for item in value.split(','):
        if not item.strip():
            continue
        try:
            network = ip_network(item.strip(), strict=True)
        except ValueError as exc:
            raise ImproperlyConfigured('Invalid TRUSTED_LOGIN_PROXY_CIDRS entry.') from exc
        if network.prefixlen == 0:
            raise ImproperlyConfigured('A catch-all trusted login proxy is prohibited.')
        networks.append(network)
    return tuple(networks)
