import type { DomainEvent } from './domain-event';

export abstract class AggregateRoot<
  TId extends string = string,
  TEvent extends DomainEvent = DomainEvent,
> {
  private readonly pending: TEvent[] = [];
  private loadedVersion: number;
  private dirty = false;

  protected constructor(
    readonly id: TId,
    version: number,
  ) {
    if (!Number.isInteger(version) || version < 0) {
      throw new RangeError(`Invalid aggregate version: ${String(version)}`);
    }
    this.loadedVersion = version;
  }

  get persistedVersion(): number {
    return this.loadedVersion;
  }

  get version(): number {
    return this.dirty ? this.loadedVersion + 1 : this.loadedVersion;
  }

  get hasChanges(): boolean {
    return this.dirty;
  }

  protected touch(): void {
    this.dirty = true;
  }

  protected raise(event: TEvent): void {
    this.touch();
    this.pending.push(event);
  }

  protected announceCreation(event: TEvent): void {
    this.pending.push(event);
  }

  pullEvents(): TEvent[] {
    return this.pending.splice(0);
  }

  markPersisted(): void {
    this.loadedVersion = this.version;
    this.dirty = false;
  }
}
