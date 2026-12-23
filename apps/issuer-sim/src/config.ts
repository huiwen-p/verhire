import { z } from 'zod';

export interface IssuerConfig {
  readonly port: number;
  readonly host: string;
}

const schema = z.object({
  PORT: z.coerce.number().int().min(1).max(65_535).default(3100),
  HOST: z.string().trim().min(1).default('0.0.0.0'),
});

export function loadIssuerConfig(
  env: Readonly<Record<string, string | undefined>> = process.env,
): IssuerConfig {
  const parsed = schema.parse(env);
  return { port: parsed.PORT, host: parsed.HOST };
}
