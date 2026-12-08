from .magazine import lock_stream, reconcile
from .models import MagazineOutbox, MagazineStream, Stream
from .transport import Profile

from .wire import magazine_environment

def reconcile_magazine(stream):
    if stream.suspended:
        return
    reconcile(stream, Stream.objects.values_list('permission_epoch', flat=True).get(pk=1))


MAGAZINE = Profile('operational-magazine', 3195, '09C', magazine_environment, lock_stream,
                   reconcile_magazine, MagazineStream, MagazineOutbox)
