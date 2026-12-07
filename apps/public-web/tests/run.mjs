import { copyFile, mkdir, mkdtemp, rm, symlink } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawn } from 'node:child_process';

const app = process.cwd();
const directory = await mkdtemp(join(tmpdir(), 'mukyakazze-public-test-'));
const fixture = join(directory, 'fixtures/v1/public.json');
try {
  await mkdir(join(directory, 'fixtures/v1'), { recursive: true });
  await copyFile(join(app, 'fixtures/v1/public.json'), fixture);
  for (const entry of ['.next', 'node_modules', 'public', 'next.config.mjs', 'package.json'])
    await symlink(join(app, entry), join(directory, entry));
  const browser = spawn(process.execPath, [
    join(app, 'node_modules/@playwright/test/cli.js'), 'test', ...process.argv.slice(2),
  ], {
    stdio: 'inherit',
    env: { ...process.env, PUBLIC_WEB_TEST_DIR: directory },
  });
  const relay = signal => browser.kill(signal);
  process.on('SIGINT', relay);
  process.on('SIGTERM', relay);
  process.exitCode = await new Promise((resolve, reject) => {
    browser.once('error', reject);
    browser.once('exit', code => resolve(code ?? 1));
  });
} finally {
  await rm(directory, { recursive: true, force: true });
}
