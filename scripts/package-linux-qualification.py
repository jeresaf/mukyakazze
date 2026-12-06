"""Export an exact-commit, self-contained Phase 07E-R3 Git qualification package."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile


SCRIPT_DIR = Path(__file__).resolve().parent
PROVISIONING = 'docs/PHASE_07E_R3_UBUNTU_PROVISIONING.md'


def git(*args, root):
    return subprocess.check_output(['git', *args], cwd=root, timeout=120)


def package(root, commit, output, baseline):
    root, output = root.resolve(), output.resolve()
    if not re.fullmatch('[a-f0-9]{40}', commit) or git('rev-parse', 'HEAD', root=root).decode().strip() != commit:
        raise ValueError('Supply the exact candidate commit at HEAD')
    if root == output or root in output.parents:
        raise ValueError('Place the package outside the source repository')
    if output.exists():
        raise ValueError('Package destination already exists')
    git('merge-base', '--is-ancestor', baseline, commit, root=root)
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.muk-r3-package-', dir=output.parent) as temp:
        staging = Path(temp) / 'package'
        staging.mkdir(mode=0o700)
        bundle = staging / 'source.bundle'
        git('bundle', 'create', str(bundle), 'HEAD', root=root)
        head = git('bundle', 'list-heads', str(bundle), root=root).decode().splitlines()
        if head != [f'{commit} HEAD']:
            raise RuntimeError('Packaged source reference differs from the candidate')
        (staging / 'PROVISIONING.md').write_bytes(git('show', f'{commit}:{PROVISIONING}', root=root))
        (staging / 'package.json').write_text(json.dumps({
            'schema': 1,
            'source_commit': commit,
            'baseline_commit': baseline,
            'source_tree': git('rev-parse', f'{commit}^{{tree}}', root=root).decode().strip(),
            'provenance': 'committed-source-only',
        }, indent=2) + '\n', encoding='utf-8')
        lines = []
        for file in sorted(staging.iterdir()):
            with file.open('rb') as stream:
                lines.append(f'{hashlib.file_digest(stream, "sha256").hexdigest()}  {file.name}\n')
        (staging / 'SHA256SUMS').write_text(''.join(lines), encoding='utf-8')
        staging.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = Path(git('rev-parse', '--show-toplevel', root=Path.cwd()).decode().strip())
    baseline = runpy.run_path(str(SCRIPT_DIR / 'linux-performance-evidence.py'))['BASELINE']
    try:
        package(root, args.commit, args.output, baseline)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f'Package creation stopped: {exc}\n')
    print(args.output.resolve())


if __name__ == '__main__':
    main()
