import type { ReactNode } from 'react';

export function RootLayout({ children }: { readonly children: ReactNode }) {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <main className="mx-auto max-w-5xl px-6 py-10">{children}</main>
    </div>
  );
}
