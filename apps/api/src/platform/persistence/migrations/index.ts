import type { MigrationInterface } from 'typeorm';

export const MIGRATIONS: ReadonlyArray<new () => MigrationInterface> = [];
