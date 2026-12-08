import { DatabaseSync } from 'node:sqlite';
import { isAbsolute } from 'node:path';

export function database(path: string, readOnly = false) {
  if (!isAbsolute(path)) throw new Error('An absolute isolated database path is required');
  const db = new DatabaseSync(path, { readOnly, enableForeignKeyConstraints: true });
  db.exec('PRAGMA busy_timeout = 3000; PRAGMA trusted_schema = OFF;');
  return db;
}

export function transaction<T>(db: DatabaseSync, operation: () => T, write = true): T {
  db.exec(write ? 'BEGIN IMMEDIATE' : 'BEGIN');
  try {
    const result = operation();
    db.exec('COMMIT');
    return result;
  } catch (error) {
    db.exec('ROLLBACK');
    throw error;
  }
}
