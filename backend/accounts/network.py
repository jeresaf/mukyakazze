"""Resolve a rate-limit identity without trusting arbitrary forwarding headers."""
from ipaddress import ip_address

from django.conf import settings


def canonical_ip(value):
    if not isinstance(value, str) or '%' in value:
        return None
    try:
        address = ip_address(value.strip())
    except ValueError:
        return None
    return getattr(address, 'ipv4_mapped', None) or address


def login_client_address(meta):
    peer = canonical_ip(meta.get('REMOTE_ADDR'))
    if peer is None:
        return 'unknown'
    if any(peer.version == network.version and peer in network
           for network in settings.TRUSTED_LOGIN_PROXY_NETWORKS):
        # Nginx overwrites X-Real-IP. Never consume arbitrary X-Forwarded-For chains.
        forwarded = canonical_ip(meta.get('HTTP_X_REAL_IP'))
        if forwarded is not None:
            return str(forwarded)
    return str(peer)
