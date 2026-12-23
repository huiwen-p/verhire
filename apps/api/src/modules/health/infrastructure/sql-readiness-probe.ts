import type { ReadinessProbe } from '../application/ports/readiness-probe';

export interface QueryRunnerLike {
  query(sql: string): Promise<unknown>;
}

export class SqlReadinessProbe implements ReadinessProbe {
  readonly component = 'database';

  constructor(private readonly db: QueryRunnerLike) {}

  async check(): Promise<void> {
    await this.db.query('SELECT 1');
  }
}
