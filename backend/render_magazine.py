"""Render a downloaded internal bundle to a standalone offline HTML preview."""
import argparse
from pathlib import Path
from hashlib import sha256
from editorial.layout import read_bundle, render_html
from editorial.snapshot_contract import SnapshotConflict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--bundle-sha256', required=True)
    args = parser.parse_args()
    try:
        with args.bundle.open('rb') as stream:
            compiled, assets = read_bundle(stream, args.bundle_sha256)
        result = render_html(compiled, assets)
        # Never overwrite an existing artifact, and use private file permissions.
        import os
        fd = os.open(args.output, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd,'wb') as stream:
                stream.write(result)
        except BaseException:
            args.output.unlink()
            raise
        print('Internal HTML SHA-256: '+sha256(result).hexdigest())
    except (OSError, SnapshotConflict) as exc:
        parser.exit(1, 'Internal layout failed: '+type(exc).__name__+'\n')


if __name__ == '__main__':
    main()
