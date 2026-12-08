from publishing.magazine_transport import MAGAZINE

from .dispatch_public_events import Command as DispatchCommand


class Command(DispatchCommand):
    help = 'Dispatch the explicitly enabled disposable operational magazine stream.'
    profile = MAGAZINE
    key_variable = 'MUK_PUBLIC_MAGAZINE_KEY'
    label = 'Operational magazine'
