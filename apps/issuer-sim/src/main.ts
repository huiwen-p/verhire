import { loadIssuerConfig } from './config';
import { createIssuerServer } from './server';

const config = loadIssuerConfig();
const server = createIssuerServer();

server.listen(config.port, config.host, () => {
  process.stdout.write(`issuer-sim listening on ${config.host}:${String(config.port)}\n`);
});
