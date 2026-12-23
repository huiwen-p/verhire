import { isIP } from 'node:net';

import { z } from 'zod';

export interface StorageConfig {
  readonly endpoint: string;
  readonly region: string;
  readonly bucket: string;
  readonly accessKeyId: string;
  readonly secretAccessKey: string;
}

export interface AppConfig {
  readonly production: boolean;
  readonly port: number;
  readonly host: string;
  readonly databaseUrl: string;
  readonly databaseSsl: boolean;
  readonly databaseSslCa: string | undefined;
  readonly corsOrigins: readonly string[];
  readonly jwtSecret: string | undefined;
  readonly storage: StorageConfig | undefined;
  readonly aiEngineUrl: string;
  readonly docSandboxUrl: string;
  readonly issuerSimUrl: string;
}

const DEV_ORIGINS = ['http://localhost:5173', 'http://127.0.0.1:5173'];
const STORAGE_KEYS = [
  'MINIO_ENDPOINT',
  'MINIO_BUCKET',
  'MINIO_ACCESS_KEY',
  'MINIO_SECRET_KEY',
] as const;

const optionalText = z.string().trim().min(1).optional();

const rawSchema = z.object({
  NODE_ENV: z.enum(['development', 'test', 'production']).default('development'),
  PORT: z.coerce.number().int().min(1).max(65_535).default(3000),
  HOST: z
    .string()
    .trim()
    .refine(
      (value) =>
        isIP(value) !== 0 ||
        /^(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$/i.test(
          value,
        ),
      'Expected an IP address or hostname',
    )
    .default('0.0.0.0'),
  DATABASE_URL: z.string().url(),
  DATABASE_SSL: z.enum(['0', '1']).default('0'),
  DATABASE_SSL_CA: optionalText,
  CORS_ORIGIN: z.string().default(''),
  JWT_SECRET: optionalText,
  MINIO_ENDPOINT: z.string().url().optional(),
  MINIO_REGION: z.string().trim().min(1).default('us-east-1'),
  MINIO_BUCKET: optionalText,
  MINIO_ACCESS_KEY: optionalText,
  MINIO_SECRET_KEY: optionalText,
  AI_ENGINE_URL: z.string().url().default('http://127.0.0.1:8001'),
  DOC_SANDBOX_URL: z.string().url().default('http://127.0.0.1:8002'),
  ISSUER_SIM_URL: z.string().url().default('http://127.0.0.1:3100'),
});

type RawConfig = z.infer<typeof rawSchema>;

export class ConfigError extends Error {
  constructor(readonly problems: readonly string[]) {
    super(`Invalid configuration: ${problems.join('; ')}`);
    this.name = 'ConfigError';
  }
}

function withoutEmpty(env: Readonly<Record<string, string | undefined>>): Record<string, string> {
  const kept: Record<string, string> = {};
  for (const [key, value] of Object.entries(env)) {
    if (value !== undefined && value.trim() !== '') {
      kept[key] = value;
    }
  }
  return kept;
}

function storageOf(
  value: RawConfig,
  production: boolean,
  problems: string[],
): StorageConfig | undefined {
  const missing = STORAGE_KEYS.filter((key) => value[key] === undefined);
  if (missing.length === STORAGE_KEYS.length && !production) {
    return undefined;
  }
  if (missing.length > 0) {
    problems.push(`${missing.join(', ')} required${production ? ' in production' : ' together'}`);
    return undefined;
  }
  const { MINIO_ENDPOINT, MINIO_BUCKET, MINIO_ACCESS_KEY, MINIO_SECRET_KEY } = value;
  if (!MINIO_ENDPOINT || !MINIO_BUCKET || !MINIO_ACCESS_KEY || !MINIO_SECRET_KEY) {
    return undefined;
  }
  return {
    endpoint: MINIO_ENDPOINT,
    region: value.MINIO_REGION,
    bucket: MINIO_BUCKET,
    accessKeyId: MINIO_ACCESS_KEY,
    secretAccessKey: MINIO_SECRET_KEY,
  };
}

export function loadConfig(env: Readonly<Record<string, string | undefined>>): AppConfig {
  const parsed = rawSchema.safeParse(withoutEmpty(env));
  if (!parsed.success) {
    throw new ConfigError(
      parsed.error.issues.map((issue) => `${issue.path.join('.')}: ${issue.message}`),
    );
  }

  const value = parsed.data;
  const production = value.NODE_ENV === 'production';
  const problems: string[] = [];

  const storage = storageOf(value, production, problems);
  const origins = value.CORS_ORIGIN.split(',')
    .map((origin) => origin.trim())
    .filter((origin) => origin.length > 0);

  if (production && origins.length === 0) {
    problems.push('CORS_ORIGIN is required in production');
  }
  if (production && origins.includes('*')) {
    problems.push('CORS_ORIGIN must not be * in production');
  }
  if (production && (!value.JWT_SECRET || value.JWT_SECRET.length < 32)) {
    problems.push('JWT_SECRET must have at least 32 characters in production');
  }

  if (problems.length > 0) {
    throw new ConfigError(problems);
  }

  return {
    production,
    port: value.PORT,
    host: value.HOST,
    databaseUrl: value.DATABASE_URL,
    databaseSsl: value.DATABASE_SSL === '1',
    databaseSslCa: value.DATABASE_SSL_CA,
    corsOrigins: origins.length > 0 ? origins : DEV_ORIGINS,
    jwtSecret: value.JWT_SECRET,
    storage,
    aiEngineUrl: value.AI_ENGINE_URL.replace(/\/+$/, ''),
    docSandboxUrl: value.DOC_SANDBOX_URL.replace(/\/+$/, ''),
    issuerSimUrl: value.ISSUER_SIM_URL.replace(/\/+$/, ''),
  };
}
