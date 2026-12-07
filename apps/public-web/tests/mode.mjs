import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { setTimeout as delay } from 'node:timers/promises';

const base = 'http://127.0.0.1:3080';
const env = { ...process.env, NEXT_TELEMETRY_DISABLED: '1' };
delete env.PUBLIC_WEB_MODE;
const child = spawn(process.execPath, ['node_modules/next/dist/bin/next', 'start', '-H', '127.0.0.1', '-p', '3080'], {
  env, stdio: 'inherit',
});
const exited = new Promise(resolve => child.once('exit', resolve));
try {
  let response;
  for (let attempt = 0; attempt < 60 && !response && child.exitCode === null; attempt += 1) {
    response = await fetch(base).catch(() => undefined);
    if (!response) await delay(250);
  }
  assert.equal(child.exitCode, null, 'The disabled-mode server must own the port');
  assert.equal(response?.status, 503);
  assert.match(await response.text(), /Event guide temporarily unavailable/);
  const json = await fetch(`${base}/api/public/v1/categories`);
  assert.equal(json.status, 503);
  assert.deepEqual(await json.json(), { version: 1, error: 'unavailable' });
  console.log('Disabled fixture mode returned generic 503 for HTML and JSON.');
} finally {
  child.kill('SIGTERM');
  await exited;
}
