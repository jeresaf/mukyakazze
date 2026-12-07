import type { ServerResponse } from 'node:http';
import { FixtureUnavailable, InvalidFilters } from './reader';

export type Failure = { status: 400 | 503 };

export function handleFailure(error: unknown, response: ServerResponse): Failure {
  if (!(error instanceof InvalidFilters || error instanceof FixtureUnavailable)) throw error;
  const status = error instanceof InvalidFilters ? 400 : 503;
  response.statusCode = status;
  response.setHeader('Cache-Control', 'no-store');
  if (status === 503) response.setHeader('Retry-After', '60');
  return { status };
}
