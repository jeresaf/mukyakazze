"""Encrypt a retained development database dump without writing plaintext to disk."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('container')
    parser.add_argument('recipient')
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    if not re.fullmatch('[a-f0-9]{12,64}', args.container) or not re.fullmatch('age1[0-9a-z]{58}', args.recipient):
        parser.error('Expected one container ID and a public age X25519 recipient.')
    os.umask(0o077)
    destination = args.destination.absolute()
    if destination.exists() or not destination.parent.is_dir():
        parser.error('Expected a new output file in a private existing directory.')
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        encrypted = Path(folder) / 'backup.age'
        with subprocess.Popen(
            ['docker', 'exec', args.container, 'sh', '-ec',
             'export PGOPTIONS="-c default_transaction_read_only=on"; exec pg_dump -Fc --no-owner --no-acl -U "$POSTGRES_USER" "$POSTGRES_DB"'],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        ) as dump:
            try:
                result = subprocess.run(['age', '-r', args.recipient, '-o', str(encrypted)],
                                        stdin=dump.stdout, stderr=subprocess.DEVNULL)
            finally:
                dump.stdout.close()
            if dump.wait() or result.returncode or not encrypted.stat().st_size:
                raise RuntimeError('Database dump or encryption failed.')
        os.link(encrypted, destination)
    print('Encrypted database backup created.')


if __name__ == '__main__':
    main()
