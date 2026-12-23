import { z } from 'zod';

import type { ZodType, ZodTypeDef } from 'zod';

import type { TransactionalEntityManager } from './transaction-context';

type RowSchema<T> = ZodType<T, ZodTypeDef, unknown>;

export class Sql {
  constructor(private readonly db: TransactionalEntityManager) {}

  async rows<T>(schema: RowSchema<T>, text: string, params: readonly unknown[] = []): Promise<T[]> {
    const raw: unknown = await this.db.current.query(text, [...params]);
    return z.array(schema).parse(raw);
  }

  async one<T>(
    schema: RowSchema<T>,
    text: string,
    params: readonly unknown[] = [],
  ): Promise<T | undefined> {
    const [first] = await this.rows(schema, text, params);
    return first;
  }

  async change(statement: string, params: readonly unknown[] = []): Promise<number> {
    const rows = await this.rows(
      z.object({ n: z.number() }),
      `WITH changed AS (${statement}) SELECT count(*)::int AS n FROM changed`,
      params,
    );
    return rows[0]?.n ?? 0;
  }

  async run(text: string, params: readonly unknown[] = []): Promise<void> {
    await this.db.current.query(text, [...params]);
  }
}
