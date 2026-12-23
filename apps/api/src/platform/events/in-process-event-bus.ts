import type { DomainEvent, DomainEventHandler, EventBus } from '../../shared';

export class InProcessEventBus implements EventBus {
  private readonly handlers = new Map<string, DomainEventHandler[]>();

  subscribe<TEvent extends DomainEvent>(
    type: TEvent['type'],
    handler: DomainEventHandler<TEvent>,
  ): void {
    const typed: DomainEventHandler = (event) => handler(event as TEvent);
    this.handlers.set(type, [...(this.handlers.get(type) ?? []), typed]);
  }

  async dispatch(event: DomainEvent): Promise<void> {
    for (const handler of this.handlers.get(event.type) ?? []) {
      await handler(event);
    }
  }
}
