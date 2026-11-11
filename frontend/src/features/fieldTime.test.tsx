import { expect, it } from 'vitest';
import { zonedISO, localValue, formatTime } from './fieldTime';
it('interprets the appointment in the site timezone and stores UTC',()=>{
  expect(zonedISO('2026-11-12T09:00','Europe/Istanbul')).toBe('2026-11-12T06:00:00.000Z');
  expect(localValue('2026-11-12T06:00:00Z','Europe/Istanbul')).toBe('2026-11-12T09:00');
  expect(formatTime('2026-11-12T06:00:00Z','Europe/Istanbul')).toContain('09:00');
});
it('rejects nonexistent and ambiguous local DST times',()=>{
  expect(()=>zonedISO('2026-03-08T02:30','America/New_York')).toThrow(/does not exist/);
  expect(()=>zonedISO('2026-11-01T01:30','America/New_York')).toThrow(/ambiguous/);
});
