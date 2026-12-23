import { z } from 'zod';

import type { DataSource } from 'typeorm';

export type LintRule =
  | 'missing-primary-key'
  | 'unindexed-foreign-key'
  | 'timestamp-without-time-zone'
  | 'enum-without-check';

export interface LintViolation {
  readonly rule: LintRule;
  readonly table: string;
  readonly detail: string;
}

const ENUM_LIKE_COLUMNS = new Set(['status', 'kind', 'role', 'outcome', 'provider']);
const FOREIGN_TABLES = new Set(['schema_migrations']);

export async function lintSchema(db: DataSource, schema = 'public'): Promise<LintViolation[]> {
  const tables = z
    .array(z.object({ name: z.string() }))
    .parse(
      await db.query(
        `SELECT c.relname AS name FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = $1 AND c.relkind IN ('r', 'p') ORDER BY 1`,
        [schema],
      ),
    )
    .map((row) => row.name)
    .filter((name) => !FOREIGN_TABLES.has(name));

  const columns = z
    .array(z.object({ table: z.string(), column: z.string(), type: z.string() }))
    .parse(
      await db.query(
        `SELECT c.relname AS "table", a.attname AS "column", format_type(a.atttypid, a.atttypmod) AS type
         FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
         JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = $1 AND c.relkind IN ('r', 'p') AND a.attnum > 0 AND NOT a.attisdropped`,
        [schema],
      ),
    );

  const constraints = z
    .array(z.object({ table: z.string(), type: z.string(), columns: z.array(z.string()) }))
    .parse(
      await db.query(
        `SELECT c.relname AS "table", k.contype::text AS type,
                ARRAY(SELECT a.attname FROM unnest(k.conkey) AS attnum
                      JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = attnum) AS columns
         FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid
         JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = $1`,
        [schema],
      ),
    );

  const violations: LintViolation[] = [];
  for (const table of tables) {
    const ownConstraints = constraints.filter((c) => c.table === table);
    if (!ownConstraints.some((c) => c.type === 'p')) {
      violations.push({ rule: 'missing-primary-key', table, detail: 'Missing primary key' });
    }
    for (const col of columns.filter((c) => c.table === table)) {
      if (col.type === 'timestamp without time zone') {
        violations.push({
          rule: 'timestamp-without-time-zone',
          table,
          detail: `${col.column} should be timestamptz`,
        });
      }
      if (
        ENUM_LIKE_COLUMNS.has(col.column) &&
        !ownConstraints.some((c) => c.type === 'c' && c.columns.includes(col.column))
      ) {
        violations.push({
          rule: 'enum-without-check',
          table,
          detail: `${col.column} missing CHECK constraint`,
        });
      }
    }
  }
  return violations;
}
