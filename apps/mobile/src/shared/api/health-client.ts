import { healthLiveSchema } from '@verihire/contracts';

import type { HealthLive, ResponseEnvelope } from '@verihire/contracts';

export async function fetchApiHealth(
  baseUrl: string,
  fetchImpl: typeof fetch = globalThis.fetch,
): Promise<HealthLive> {
  const response = await fetchImpl(`${baseUrl.replace(/\/+$/, '')}/health`);
  if (!response.ok) {
    throw new Error(`Health check failed with HTTP ${String(response.status)}`);
  }
  const envelope = (await response.json()) as ResponseEnvelope<unknown>;
  return healthLiveSchema.parse(envelope.data);
}
