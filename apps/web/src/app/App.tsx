import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Route, Routes } from 'react-router';

import { HealthPage } from '../features/health';
import { RootLayout } from '../layouts/RootLayout';

const queryClient = new QueryClient();

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <RootLayout>
          <Routes>
            <Route path="*" element={<HealthPage />} />
          </Routes>
        </RootLayout>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
