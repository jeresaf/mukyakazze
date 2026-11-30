"""Fail closed on an incomplete or invalid authentication key configuration."""
import re

from django.core.exceptions import ImproperlyConfigured
from cryptography.fernet import Fernet


def mfa_settings(env):
    mode = env.get('MUK_MFA_MODE', 'off')
    raw = env.get('MUK_MFA_KEYS', '')
    keys = tuple(raw.split(',')) if raw else ()
    if mode not in ('off', 'enroll', 'enforced') or (mode != 'off' and not keys):
        raise ImproperlyConfigured('Configure a supported MFA mode and dedicated encryption keys')
    if len(keys) > 4 or len(set(keys)) != len(keys):
        raise ImproperlyConfigured('Invalid MFA encryption key inventory')
    try:
        for key in keys:
            if not re.fullmatch(r'[A-Za-z0-9_\-]{43}=', key):
                raise ValueError
            Fernet(key)
    except (ValueError, TypeError):
        raise ImproperlyConfigured('Invalid MFA encryption key') from None
    return mode, keys
