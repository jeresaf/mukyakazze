#!/usr/bin/env bash
set -euo pipefail
image=${1:?expected a local image digest}
[[ $image =~ ^sha256:[0-9a-f]{64}$ ]]
name="muk-sandbox-probe-${GITHUB_RUN_ID:-$$}-${GITHUB_RUN_ATTEMPT:-1}"
[[ -z $(docker ps -a --filter "name=^/${name}$" --format '{{.ID}}') ]]
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
status=0
timeout 45s docker run --rm --name "$name" --pull never --network none --read-only \
  --cap-drop ALL --security-opt no-new-privileges:true --init --cpus 2 --memory 2g \
  --memory-swap 2g --pids-limit 256 --shm-size 256m --tmpfs /tmp:rw,nosuid,nodev,size=768m \
  --entrypoint node "$image" --input-type=module -e '
import { chromium } from "/app/apps/admin-web/node_modules/playwright/index.mjs";
let browser;
try {
  browser = await chromium.launch({ chromiumSandbox: true, timeout: 20000 });
} catch (error) {
  if (!/no usable sandbox|failed to move to new namespace|operation not permitted|sandbox_host_linux/i.test(String(error))) throw error;
  process.exit(42);
}
try {
  const page = await browser.newPage();
  await page.setContent("<p>synthetic sandbox probe</p>");
  if (await page.locator("p").textContent() !== "synthetic sandbox probe") process.exitCode = 1;
} finally {
  await browser.close();
}
' || status=$?
case "$status" in
  0) echo 'Chromium user-namespace sandbox passed under the existing container limits.' ;;
  42) echo 'Chromium user-namespace sandbox is unavailable under this host policy.' ;;
  *) exit "$status" ;;
esac
