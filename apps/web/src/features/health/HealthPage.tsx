import { useQuery } from '@tanstack/react-query';

import { healthLiveSchema } from '@verihire/contracts';

import { HttpClient } from '../../shared/api/http-client';

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? '/api/v1';
const client = new HttpClient(apiBaseUrl);

export function HealthPage() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['health'],
    queryFn: async () => healthLiveSchema.parse(await client.get('/health')),
    retry: false,
  });

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
      <h1 className="text-xl font-semibold text-slate-900">VeriHire Workspace</h1>
      <p className="mt-2 text-sm text-slate-600">
        Nền tảng cấu hình đã sẵn sàng. API status:{' '}
        <span className="font-medium text-slate-900">
          {isLoading ? 'checking...' : isError ? 'offline' : (data?.status ?? 'unknown')}
        </span>
      </p>
    </section>
  );
}
