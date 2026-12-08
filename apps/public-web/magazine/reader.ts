import { readMagazineProjection } from './projection.ts';

export class MagazineUnavailable extends Error {}

export function magazineEdition() {
  if (process.env.PUBLIC_WEB_MODE !== 'synthetic-projection' || !process.env.PUBLIC_WEB_MAGAZINE_PROJECTION) return null;
  try {
    return readMagazineProjection(process.env.PUBLIC_WEB_MAGAZINE_PROJECTION, process.env.PUBLIC_WEB_MAGAZINE_ANCHOR ?? '');
  } catch {
    throw new MagazineUnavailable();
  }
}
