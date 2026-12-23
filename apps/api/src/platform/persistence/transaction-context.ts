import { AsyncLocalStorage } from 'node:async_hooks';

import type { DataSource, EntityManager } from 'typeorm';

import type { DomainEvent } from '../../shared';

export interface TransactionScope {
  readonly manager: EntityManager;
  readonly events: DomainEvent[];
  readonly afterCommit: (() => Promise<void>)[];
}

const storage = new AsyncLocalStorage<TransactionScope>();

export const transactionScope = {
  current(): TransactionScope | undefined {
    return storage.getStore();
  },
  run<T>(scope: TransactionScope, work: () => Promise<T>): Promise<T> {
    return storage.run(scope, work);
  },
};

export class TransactionalEntityManager {
  constructor(private readonly dataSource: DataSource) {}

  get current(): EntityManager {
    return transactionScope.current()?.manager ?? this.dataSource.manager;
  }
}
