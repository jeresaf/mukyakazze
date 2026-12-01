#!/usr/bin/env bash
set -euo pipefail
umask 077
commit=${1:?exact commit}
out=$(realpath "${2:?private output directory}")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$out"
python deploy/infrastructure/artifacts.py archive "$commit" "$work/source.tar"
mkdir "$work/source"
(umask 022; tar -xf "$work/source.tar" -C "$work/source")
builder_name="muk-phase07b-${GITHUB_RUN_ID:-$$}"
builder='moby/buildkit:buildx-stable-1@sha256:baf6138eb8c37644800c7c913fba051e840ebb9ba13eaf92d92ef9a1712d0b4c'
docker buildx create --name "$builder_name" --driver docker-container --driver-opt "image=$builder" >/dev/null
trap 'docker buildx rm "$builder_name" >/dev/null 2>&1 || true; rm -rf -- "$work"' EXIT
mkdir "$work/cache" "$work/layout"
scanner='aquasec/trivy:0.70.0@sha256:be1190afcb28352bfddc4ddeb71470835d16462af68d310f9f4bca710961a41e'
for role in backend admin dispatcher renderer prometheus alertmanager grafana; do
    case "$role" in
        backend) context="$work/source/backend"; recipe="$context/Dockerfile" ;;
        admin) context="$work/source/apps/admin-web"; recipe="$context/Dockerfile" ;;
        prometheus|alertmanager|grafana) context="$work/source/deploy/operations/images/$role"; recipe="$context/Dockerfile" ;;
        *) context="$work/source"; recipe="$context/deploy/$role/Dockerfile" ;;
    esac
    docker buildx build --builder "$builder_name" --platform linux/amd64 --provenance=false --sbom=false \
        --label "org.opencontainers.image.revision=$commit" --file "$recipe" \
        --output "type=oci,dest=$out/$role.oci.tar" --metadata-file "$out/$role.build.json" "$context"
    mkdir "$work/layout/$role"
    tar -xf "$out/$role.oci.tar" -C "$work/layout/$role"
    scan=(docker run --rm --user "$(id -u):$(id -g)" --env HOME=/cache
          --mount "type=bind,src=$work/layout/$role,dst=/image,readonly"
          --mount "type=bind,src=$work/cache,dst=/cache" "$scanner" --cache-dir /cache image --quiet --input /image)
    "${scan[@]}" --format cyclonedx --scanners vuln > "$out/$role.sbom.json"
    "${scan[@]}" --format json --scanners vuln > "$out/$role.scan.json"
done
hash=$(sha256sum "$work/source.tar")
python deploy/infrastructure/artifacts.py record "$commit" "$out" --archive-sha "sha256:${hash%% *}" --monitoring
