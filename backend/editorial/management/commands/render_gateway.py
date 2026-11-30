import os
import subprocess
from time import sleep
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from django.db import DatabaseError, close_old_connections

from editorial.models import RenderJob
from editorial.render_worker import RUNNER, process_next, recover, worker_root


class Command(BaseCommand):
    help = 'Run or reconcile internal rendering jobs on the dedicated Linux dispatcher.'

    def add_arguments(self, parser):
        actions = parser.add_subparsers(dest='action', required=True)
        run = actions.add_parser('run')
        run.add_argument('--watch', action='store_true', help='Poll when the queue is empty.')
        run.add_argument('--image-id', required=True)
        actions.add_parser('recover').add_argument('job_id', type=UUID)

    def handle(self, *args, **options):
        if getattr(settings, 'MAGAZINE_COMPONENT', 'dispatcher') != 'dispatcher':
            raise CommandError('Rendering is restricted to the dispatcher component.')
        if os.name != 'posix' or os.getuid() == 0:
            raise CommandError('Use the dedicated nonroot Linux dispatcher.')
        os.umask(0o027)
        try:
            action = options['action']
            runner = os.getenv('MUK_RENDER_RUNNER', '')
            if not RUNNER.fullmatch(runner):
                raise CommandError('Set the dedicated dispatcher identity in MUK_RENDER_RUNNER.')
            root = worker_root(os.getenv('MUK_RENDER_SCRATCH', ''))
            if action == 'recover':
                if not recover(root, runner, options['job_id']):
                    raise CommandError('The attempt was already reconciled.')
                return
            while True:
                close_old_connections()
                job_id = process_next(root, runner, options['image_id'])
                if job_id:
                    state = RenderJob.objects.values_list('state', flat=True).get(pk=job_id)
                    self.stdout.write(f'{job_id} {state}')
                if not options['watch']:
                    return
                if not job_id:
                    sleep(3)
        except RenderJob.DoesNotExist:
            raise CommandError('Job is unavailable to this dispatcher.') from None
        except ValueError as exc:
            raise CommandError(str(exc)) from None
        except (OSError, subprocess.SubprocessError, DatabaseError):
            raise CommandError('Dispatcher operation failed. Inspect the durable job state before recovery.') from None
