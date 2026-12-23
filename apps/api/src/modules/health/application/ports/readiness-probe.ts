export const READINESS_PROBES = Symbol('ReadinessProbes');

export interface ReadinessProbe {
  readonly component: string;
  check(): Promise<void>;
}
