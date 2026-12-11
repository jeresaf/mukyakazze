import { magazineEnvironmentSchema } from '../connector/protocol.ts';
import { readMagazineProjection, readOperationalMagazine } from './projection.ts';

export class MagazineUnavailable extends Error {}

export function magazineEdition() {
  try {
    if (process.env.PUBLIC_WEB_MODE === 'operational-projection' && process.env.PUBLIC_WEB_OPER_MAGAZINE_ENV) {
      const edition = readOperationalMagazine(process.env.PUBLIC_WEB_OPER_MAGAZINE_PROJECTION ?? '',
        process.env.PUBLIC_WEB_OPER_MAGAZINE_ANCHOR ?? '',
        magazineEnvironmentSchema.parse(process.env.PUBLIC_WEB_OPER_MAGAZINE_ENV));
      if (edition && process.env.PUBLIC_WEB_OPER_MAGAZINE_PDF !== '1') {
        return { ...edition, detail: { ...edition.detail, download: null } };
      }
      return edition;
    }
    if (process.env.PUBLIC_WEB_MODE !== 'synthetic-projection' || !process.env.PUBLIC_WEB_MAGAZINE_PROJECTION) return null;
    return readMagazineProjection(process.env.PUBLIC_WEB_MAGAZINE_PROJECTION, process.env.PUBLIC_WEB_MAGAZINE_ANCHOR ?? '');
  } catch {
    throw new MagazineUnavailable();
  }
}
