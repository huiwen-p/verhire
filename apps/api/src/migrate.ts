import { loadConfig } from './platform/config/app-config';
import { processEnvironment } from './platform/config/env';
import { runMigrations } from './platform/persistence/data-source';

async function migrate(): Promise<void> {
  const config = loadConfig(processEnvironment());
  const applied = await runMigrations({
    url: config.databaseUrl,
    ssl: config.databaseSsl,
    ca: config.databaseSslCa,
  });
  process.stdout.write(
    applied.length > 0 ? `Applied migrations: ${applied.join(', ')}\n` : 'Schema is up to date\n',
  );
}

migrate().catch((error: unknown) => {
  process.stderr.write(
    `${error instanceof Error ? (error.stack ?? error.message) : String(error)}\n`,
  );
  process.exitCode = 1;
});
