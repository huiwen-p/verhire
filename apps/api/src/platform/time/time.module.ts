import { randomUUID } from 'node:crypto';

import { Global, Module } from '@nestjs/common';

import { CLOCK, ID_GENERATOR } from '../../shared';

import type { Clock, IdGenerator } from '../../shared';

export const systemClock: Clock = { now: () => new Date() };
export const uuidGenerator: IdGenerator = { next: () => randomUUID() };

@Global()
@Module({
  providers: [
    { provide: CLOCK, useValue: systemClock },
    { provide: ID_GENERATOR, useValue: uuidGenerator },
  ],
  exports: [CLOCK, ID_GENERATOR],
})
export class TimeModule {}
