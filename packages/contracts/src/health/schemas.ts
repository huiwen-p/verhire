import { z } from 'zod';

export const healthLiveSchema = z.object({
  status: z.literal('ok'),
});
export type HealthLive = z.infer<typeof healthLiveSchema>;

export const healthReadySchema = z.object({
  status: z.literal('ready'),
  components: z.record(z.literal('ok')),
});
export type HealthReady = z.infer<typeof healthReadySchema>;
