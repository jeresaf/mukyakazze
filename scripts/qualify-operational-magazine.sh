#!/usr/bin/env bash
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && $(id -u) != 0 ]]
[[ "$POSTGRES_DB:$POSTGRES_USER:$POSTGRES_HOST:$POSTGRES_PORT" == phase09c_ci:phase09c_ci:127.0.0.1:5547 ]]
[[ "$1" == "${RUNNER_TEMP:?}/muk-06g" && "$MUK_RENDER_ARTIFACT_ROOT" == "$1/custody" ]]
root="$1/operational"
umask 077
mkdir "$root"
mkdir "$root"/{event-projection,event-anchor,event-images,magazine-projection,magazine-anchor,magazine-derivatives}
export MUK_PHASE09E_PRIOR_SHA=f1cf6644931350f59cd779f92bb487b47419b061
export MUK_PHASE09E_PRIOR_ROOT="$root/prior"
mkdir "$MUK_PHASE09E_PRIOR_ROOT"
git archive "$MUK_PHASE09E_PRIOR_SHA" backend | tar -x -C "$MUK_PHASE09E_PRIOR_ROOT"
head -c 32 /dev/urandom > "$root/event-key"
head -c 32 /dev/urandom > "$root/magazine-key"
export MUK_EVENT_PUBLICATION=1 MUK_PUBLIC_MAGAZINE=1 MUK_PUBLIC_MAGAZINE_PDF=1
export MUK_EVENT_PUBLICATION_ENV=phase09b-09c-hosted MUK_PUBLIC_MAGAZINE_ENV=phase09c-hosted
export MUK_EVENT_PUBLICATION_KEY="$root/event-key" MUK_PUBLIC_MAGAZINE_KEY="$root/magazine-key"
export MUK_EVENT_PUBLICATION_IMAGES="$root/event-images" MUK_PUBLIC_MAGAZINE_DERIVATIVES="$root/magazine-derivatives"
export PUBLIC_WEB_OPER_ENV="$MUK_EVENT_PUBLICATION_ENV" PUBLIC_WEB_OPER_MAGAZINE_ENV="$MUK_PUBLIC_MAGAZINE_ENV"
export PUBLIC_WEB_OPER_KEY="$MUK_EVENT_PUBLICATION_KEY" PUBLIC_WEB_OPER_MAGAZINE_KEY="$MUK_PUBLIC_MAGAZINE_KEY"
export PUBLIC_WEB_OPER_PROJECTION="$root/event-projection/events.sqlite" PUBLIC_WEB_OPER_ANCHOR="$root/event-anchor/trust.sqlite"
export PUBLIC_WEB_OPER_MAGAZINE_PROJECTION="$root/magazine-projection/editions.sqlite"
export PUBLIC_WEB_OPER_MAGAZINE_ANCHOR="$root/magazine-anchor/trust.sqlite"
export PUBLIC_WEB_OPER_IMAGES="$MUK_EVENT_PUBLICATION_IMAGES" PUBLIC_WEB_OPER_MAGAZINE_DERIVATIVES="$MUK_PUBLIC_MAGAZINE_DERIVATIVES"

# Rehearse the additive expansion over the schema and records used by the
# prior-image Phase 06 browser. The web container never receives either flag.
python backend/manage.py migrate publishing 0002 --noinput
python backend/manage.py migrate --noinput
python backend/manage.py makemigrations --check --dry-run
# Exercise concurrent authorization writes on a separate pytest database.
(cd backend && python -m pytest -q tests/publication_permission_fences.py)
MUK_EVENT_PUBLICATION=0 MUK_PUBLIC_MAGAZINE=0 python backend/manage.py check
curl --fail --silent --max-time 3 http://127.0.0.1:8080/health/ready/ >/dev/null

(
    cd apps/public-web
    exec env -i PATH="$PATH" HOME="$HOME" NEXT_TELEMETRY_DISABLED=1 PUBLIC_WEB_MODE=operational-projection \
        PUBLIC_WEB_OPER_ENV="$PUBLIC_WEB_OPER_ENV" PUBLIC_WEB_OPER_PROJECTION="$PUBLIC_WEB_OPER_PROJECTION" \
        PUBLIC_WEB_OPER_ANCHOR="$PUBLIC_WEB_OPER_ANCHOR" PUBLIC_WEB_OPER_IMAGES="$PUBLIC_WEB_OPER_IMAGES" \
        PUBLIC_WEB_OPER_MAGAZINE_PDF=1 PUBLIC_WEB_OPER_MAGAZINE_ENV="$PUBLIC_WEB_OPER_MAGAZINE_ENV" \
        PUBLIC_WEB_OPER_MAGAZINE_PROJECTION="$PUBLIC_WEB_OPER_MAGAZINE_PROJECTION" \
        PUBLIC_WEB_OPER_MAGAZINE_ANCHOR="$PUBLIC_WEB_OPER_MAGAZINE_ANCHOR" \
        PUBLIC_WEB_OPER_MAGAZINE_DERIVATIVES="$PUBLIC_WEB_OPER_MAGAZINE_DERIVATIVES" \
        node node_modules/next/dist/bin/next start --hostname 127.0.0.1 --port 3191
) > "$root/next.log" 2>&1 &
next_pid=$!
python backend/manage.py runserver 127.0.0.1:3192 --noreload > "$root/admin-api.log" 2>&1 &
api_pid=$!
(
    cd apps/admin-web
    exec env -i PATH="$PATH" HOME="$HOME" node --input-type=module -e '
        import {createServer} from "vite";
        await (await createServer({server:{host:"127.0.0.1",port:3194,strictPort:true,
            proxy:{"/api":{target:"http://127.0.0.1:3192",changeOrigin:false}}}})).listen();
    '
) > "$root/admin-ui.log" 2>&1 &
admin_pid=$!
cleanup() {
    if [[ $? != 0 ]]; then tail -n 35 "$root/next.log"; fi
    kill "$next_pid" "$api_pid" "$admin_pid" 2>/dev/null || true
    wait "$next_pid" "$api_pid" "$admin_pid" 2>/dev/null || true
}
trap cleanup EXIT
for endpoint in 3191/about 3192/health/live/ 3194/; do
    for attempt in {1..20}; do
        if curl --fail --silent --max-time 2 "http://127.0.0.1:$endpoint" >/dev/null; then break; fi
        sleep 1
    done
    curl --fail --silent --max-time 2 "http://127.0.0.1:$endpoint" >/dev/null
done
python -u backend/manage.py shell -c 'from publishing.magazine_qualification import run; run()'
