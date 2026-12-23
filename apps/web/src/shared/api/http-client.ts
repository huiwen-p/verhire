import type { ApiError, ApiErrorCode, ResponseEnvelope } from '@verihire/contracts';

export class HttpError extends Error {
  readonly code: ApiErrorCode | null;

  constructor(
    readonly status: number,
    readonly body: ApiError | null,
  ) {
    super(body?.message ?? `HTTP error ${String(status)}`);
    this.name = 'HttpError';
    this.code = body?.code ?? null;
  }
}

export class HttpClient {
  private readonly fetchImpl: typeof fetch;

  constructor(
    private readonly baseUrl: string,
    fetchImpl?: typeof fetch,
  ) {
    this.fetchImpl = fetchImpl ?? globalThis.fetch.bind(globalThis);
  }

  async get<T>(path: string): Promise<T> {
    const response = await this.fetchImpl(`${this.baseUrl}${path}`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
    });
    if (!response.ok) {
      let body: ApiError | null = null;
      try {
        const parsed = (await response.json()) as { error?: ApiError };
        body = parsed.error ?? null;
      } catch {
        body = null;
      }
      throw new HttpError(response.status, body);
    }
    const envelope = (await response.json()) as ResponseEnvelope<T>;
    return envelope.data;
  }
}
