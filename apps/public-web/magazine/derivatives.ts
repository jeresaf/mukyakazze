import { createHash } from 'node:crypto';
import { constants, closeSync, fstatSync, openSync, readSync, realpathSync } from 'node:fs';
import { isAbsolute, join } from 'node:path';
import { assetKey, coverLimit, pdfLimit, type Derivative, type EditionDetail } from './contract.ts';

export const sha256 = (bytes: Uint8Array) => createHash('sha256').update(bytes).digest('hex');

export function verifiedBytes(root: string, edition: EditionDetail, asset: Derivative) {
  const key = assetKey(edition, asset);
  if (!isAbsolute(root) || realpathSync(root) !== root || !/^[0-9a-f-]{110}$/.test(key)) {
    throw new Error('Derivative unavailable');
  }
  const maximum = asset.type === 'application/pdf' ? pdfLimit : coverLimit;
  if (asset.bytes < 1 || asset.bytes > maximum) throw new Error('Derivative unavailable');
  const fd = openSync(join(root, key), constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
  try {
    const stat = fstatSync(fd);
    if (!stat.isFile() || stat.size !== asset.bytes) throw new Error('Derivative unavailable');
    const data = new Uint8Array(asset.bytes);
    for (let offset = 0; offset < data.length;) {
      const count = readSync(fd, data, offset, Math.min(65536, data.length - offset), offset);
      if (!count) throw new Error('Derivative unavailable');
      offset += count;
    }
    const signature = asset.type === 'application/pdf' ? Buffer.from('%PDF-') : Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
    if (!Buffer.from(data.subarray(0, signature.length)).equals(signature) || sha256(data) !== asset.sha256) {
      throw new Error('Derivative unavailable');
    }
    if (asset.type === 'image/png') {
      const header = Buffer.from(data.subarray(0, 24));
      if (header.length !== 24 || header.toString('ascii', 12, 16) !== 'IHDR' ||
          header.readUInt32BE(16) !== asset.width || header.readUInt32BE(20) !== asset.height) {
        throw new Error('Derivative dimensions changed');
      }
    }
    return data;
  } finally { closeSync(fd); }
}
