import type { DomainEvent } from '../kernel/domain-event';

export const CLOCK = Symbol('Clock');
export const ID_GENERATOR = Symbol('IdGenerator');
export const UNIT_OF_WORK = Symbol('UnitOfWork');
export const EVENT_BUS = Symbol('EventBus');

export interface Clock {
  now(): Date;
}

export interface IdGenerator {
  next(): string;
}

export interface UnitOfWork {
  run<T>(work: () => Promise<T>): Promise<T>;
  record(events: readonly DomainEvent[]): void;
  afterCommit(callback: () => Promise<void>): void;
}

export type DomainEventHandler<TEvent extends DomainEvent = DomainEvent> = (
  event: TEvent,
) => Promise<void>;

export interface EventBus {
  subscribe<TEvent extends DomainEvent>(
    type: TEvent['type'],
    handler: DomainEventHandler<TEvent>,
  ): void;
}
