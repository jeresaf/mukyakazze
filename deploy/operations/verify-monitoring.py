"""Preflight the private stack against its signed release and reviewed scan."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'deploy/infrastructure'))
from artifacts import require, security_review, verify
from rollout import TRUST_ROOT, image_inspect, private, signed


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('commit')
    cli.add_argument('bundle', type=Path)
    cli.add_argument('security_review', type=Path)
    cli.add_argument('environment', type=Path)
    args = cli.parse_args()
    try:
        require(subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD']).decode().strip() == args.commit,
                'Use the reviewed commit')
        subprocess.run(['git','-C',str(ROOT),'diff','--quiet','HEAD','--'], check=True)
        key = private(TRUST_ROOT/'security.pem')
        require(key.stat().st_uid == private(TRUST_ROOT).stat().st_uid == 0, 'Use the provisioned security trust key')
        release = verify(private(args.bundle), args.commit)
        security_review(signed(args.security_review, key), release)
        config = json.loads(subprocess.check_output(['docker','compose','--env-file',str(private(args.environment)),
            '-f',str(ROOT/'deploy/operations/compose.yaml'),'config','--format','json'], stderr=subprocess.DEVNULL))
        expected = {**release['monitoring_images'], 'agent': release['images']['backend'], 'receiver': release['images']['backend']}
        services = config['services']
        require(config['networks']['metrics']['internal'] and set(services) == set(expected), 'Unexpected topology')
        require(config['networks']['dashboard']['driver_opts']['com.docker.network.bridge.enable_ip_masquerade'] == 'false',
                'Dashboard ingress must have masquerading disabled')
        for role, identity in expected.items():
            service = services[role]
            image = service['image']
            actual = image_inspect(image)
            require(image.endswith('@'+identity['manifest']) and actual['Id'] == identity['config']
                    and image in actual['RepoDigests'] and service['pull_policy'] == 'never' and service['read_only']
                    and not service.get('privileged') and not service.get('network_mode')
                    and not any('docker.sock' in str(row) for row in service.get('volumes', ())), 'Unsafe monitor image or runtime')
            ports = service.get('ports', [])
            require(set(service['networks']) == ({'metrics', 'dashboard'} if role == 'grafana' else {'metrics'}),
                    'Unexpected monitoring service network')
            require(not ports if role != 'grafana' else len(ports) == 1 and ports[0]['host_ip'] == '127.0.0.1'
                    and ports[0]['target'] == 3000, 'Only loopback Grafana ingress is allowed')
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
        cli.exit(1, 'Monitoring preflight refused.\n')
    print('Verified monitoring images and private runtime policy.')


if __name__ == '__main__':
    main()
