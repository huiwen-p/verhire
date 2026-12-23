import { createServer } from 'node:http';

import { healthLiveSchema } from '@verihire/contracts';

import type { Server } from 'node:http';

export function createIssuerServer(): Server {
  return createServer((req, res) => {
    if (req.method === 'GET' && req.url === '/health') {
      const payload = healthLiveSchema.parse({ status: 'ok' });
      res.writeHead(200, { 'content-type': 'application/json' });
      res.end(JSON.stringify({ success: true, data: payload }));
      return;
    }
    res.writeHead(404, { 'content-type': 'application/json' });
    res.end(JSON.stringify({ success: false, error: 'Not found' }));
  });
}
