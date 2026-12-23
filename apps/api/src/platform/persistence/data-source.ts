import { DataSource } from 'typeorm';

import { MIGRATIONS } from './migrations';

import type { EntitySchema } from 'typeorm';

export interface DatabaseSettings {
  readonly url: string;
  readonly ssl: boolean;
  readonly ca?: string | undefined;
}

export type EntityDefinition = EntitySchema<object> | (new () => object);

export const MIGRATIONS_TABLE = 'schema_migrations';

export function dataSourceOptions(
  settings: DatabaseSettings,
  entities: readonly EntityDefinition[],
) {
  return {
    type: 'postgres' as const,
    url: settings.url,
    ssl: settings.ssl
      ? { rejectUnauthorized: true, ...(settings.ca ? { ca: settings.ca } : {}) }
      : false,
    entities: [...entities],
    migrations: [...MIGRATIONS],
    migrationsTableName: MIGRATIONS_TABLE,
    synchronize: false,
    migrationsRun: false,
  };
}

export async function runMigrations(settings: DatabaseSettings): Promise<string[]> {
  const dataSource = new DataSource(dataSourceOptions(settings, []));
  await dataSource.initialize();
  try {
    const applied = await dataSource.runMigrations({ transaction: 'all' });
    return applied
      .map((migration) => migration.name)
      .filter((name): name is string => Boolean(name));
  } finally {
    await dataSource.destroy();
  }
}
