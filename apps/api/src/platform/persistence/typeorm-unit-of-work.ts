import { Logger } from '@nestjs/common';

import { transactionScope } from './transaction-context';

import type { DataSource } from 'typeorm';

import type { TransactionScope } from './transaction-context';
import type { DomainEvent, UnitOfWork } from '../../shared';

const MAX_DISPATCH_ROUNDS = 10;

export class TypeOrmUnitOfWork implements UnitOfWork {
  private readonly logger = new Logger('UnitOfWork');

  constructor(
    private readonly dataSource: DataSource,
    private readonly dispatch: (event: DomainEvent) => Promise<void>,
  ) {}

  async run<T>(work: () => Promise<T>): Promise<T> {
    if (transactionScope.current()) {
      return work();
    }
    const runner = this.dataSource.createQueryRunner();
    await runner.connect();
    const scope: TransactionScope = { manager: runner.manager, events: [], afterCommit: [] };
    let result: T;
    try {
      await runner.startTransaction();
      result = await transactionScope.run(scope, async () => {
        const value = await work();
        await this.drainEvents(scope);
        return value;
      });
      await runner.commitTransaction();
    } catch (error) {
      if (runner.isTransactionActive) {
        await runner.rollbackTransaction();
      }
      throw error;
    } finally {
      await runner.release();
    }
    for (const callback of scope.afterCommit) {
      try {
        await callback();
      } catch (error) {
        this.logger.error(`After-commit callback failed: ${describe(error)}`);
      }
    }
    return result;
  }

  record(events: readonly DomainEvent[]): void {
    required(transactionScope.current()).events.push(...events);
  }

  afterCommit(callback: () => Promise<void>): void {
    required(transactionScope.current()).afterCommit.push(callback);
  }

  private async drainEvents(scope: TransactionScope): Promise<void> {
    for (let round = 0; scope.events.length > 0; round += 1) {
      if (round >= MAX_DISPATCH_ROUNDS) {
        throw new Error('Domain event dispatch did not settle');
      }
      for (const event of scope.events.splice(0)) {
        await this.dispatch(event);
      }
    }
  }
}

function required(scope: TransactionScope | undefined): TransactionScope {
  if (!scope) {
    throw new Error('Outside of a unit of work');
  }
  return scope;
}

const describe = (error: unknown): string =>
  error instanceof Error ? (error.stack ?? error.message) : String(error);
