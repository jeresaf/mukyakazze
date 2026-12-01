"""Stage and activate an approved HTTPS certificate generation."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from artifacts import require

HOST = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+\Z')


def openssl(*args):
    return subprocess.check_output(['openssl', *args], stderr=subprocess.DEVNULL)


def check_certificate(host, cert, key, ca, seconds):
    require(HOST.fullmatch(host) and len(host) <= 253 and 0 < seconds <= 31 * 24 * 3600,
            'Invalid HTTPS host or expiry policy')
    openssl('x509', '-in', cert, '-noout', '-checkend', str(seconds))
    openssl('verify', '-purpose', 'sslserver', '-verify_hostname', host, '-CAfile', ca, '-untrusted', cert, cert)
    cert_public = openssl('x509', '-in', cert, '-pubkey', '-noout')
    require(cert_public == openssl('pkey', '-in', key, '-passin', 'pass:', '-pubout'), 'Certificate and key differ')
    return sha256(openssl('x509', '-in', cert, '-outform', 'DER')).hexdigest()


def stage(root, host, cert, key, ca, seconds):
    generation = check_certificate(host, cert, key, ca, seconds)
    target = root / generation
    if target.exists():
        require(target.is_dir() and not target.is_symlink()
                and (target / 'fullchain.pem').read_bytes() == cert.read_bytes()
                and (target / 'privkey.pem').read_bytes() == key.read_bytes(), 'Certificate generation differs')
        return generation
    with TemporaryDirectory(prefix='.certificate-', dir=root) as temp:
        work = Path(temp) / 'data'
        work.mkdir(mode=0o755)
        for name, data, mode in (('fullchain.pem', cert, 0o644), ('privkey.pem', key, 0o600)):
            with os.fdopen(os.open(work / name, os.O_WRONLY | os.O_EXCL | os.O_CREAT, mode), 'wb') as stream:
                stream.write(data.read_bytes())
                stream.flush()
                os.fsync(stream.fileno())
        work.rename(target)
    return generation


def activate(root, generation):
    require(re.fullmatch('[a-f0-9]{64}', generation), 'Invalid certificate generation')
    target = root / generation
    require(target.is_dir() and not target.is_symlink(), 'Unknown certificate generation')
    with TemporaryDirectory(prefix='.activation-', dir=root) as temp:
        link = Path(temp) / 'link'
        link.symlink_to(generation)
        os.replace(link, root / 'current')
    fd = os.open(root, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    sub = parser.add_subparsers(dest='command', required=True)
    issue = sub.add_parser('stage')
    issue.add_argument('host')
    issue.add_argument('certificate', type=Path)
    issue.add_argument('key', type=Path)
    issue.add_argument('ca', type=Path)
    issue.add_argument('--minimum-seconds', type=int, default=7 * 24 * 3600)
    sub.add_parser('activate').add_argument('generation')
    args = parser.parse_args()
    try:
        root = args.root.resolve(strict=True)
        require(root == args.root and root.is_dir(), 'Expected a canonical private certificate directory')
        if args.command == 'stage':
            print(stage(root, args.host, args.certificate, args.key, args.ca, args.minimum_seconds))
        else:
            activate(root, args.generation)
    except (ValueError, OSError, subprocess.SubprocessError):
        parser.exit(1, 'Certificate operation failed.\n')


if __name__ == '__main__':
    main()
