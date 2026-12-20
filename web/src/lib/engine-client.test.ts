import { describe, expect, it } from 'vitest';
import type { Response } from '../engine/protocol';
import { EngineClient, type WorkerLike } from './engine-client';

class FakeWorker implements WorkerLike {
  onmessage: ((event: MessageEvent<Response>) => void) | null = null;
  onerror: ((event: ErrorEvent | Event) => void) | null = null;
  onmessageerror: ((event: MessageEvent) => void) | null = null;
  posted: { id: number; type: string }[] = [];
  terminated = false;
  postMessage(message: unknown): void {
    this.posted.push(message as { id: number; type: string });
  }
  terminate(): void {
    this.terminated = true;
  }
  reply(data: unknown): void {
    this.onmessage?.({ data } as MessageEvent<Response>);
  }
}

describe('the engine client', () => {
  it('answers each call with its own reply, and passes progress on', async () => {
    const w = new FakeWorker();
    const client = new EngineClient(w);
    const seen: number[] = [];
    const a = client.verify((p) => seen.push(p.done));
    const b = client.trace([1]);
    const [va, vb] = w.posted;
    w.reply({ id: vb.id, type: 'traced', traces: [] });
    w.reply({ id: va.id, type: 'progress', progress: { phase: 'pi', done: 3, total: 9 } });
    w.reply({ id: va.id, type: 'verified', result: { ok: true } });
    expect(await b).toEqual([]);
    expect(await a).toEqual({ ok: true });
    expect(seen).toEqual([3]);
  });

  it('turns a worker error into a rejection', async () => {
    const w = new FakeWorker();
    const client = new EngineClient(w);
    const a = client.trace([1]);
    w.reply({ id: w.posted[0].id, type: 'error', message: 'row 9 not loaded' });
    await expect(a).rejects.toThrow('row 9 not loaded');
  });

  it('fails every waiting call, and every later one, when the worker dies or never loads', async () => {
    const w = new FakeWorker();
    const client = new EngineClient(w);
    const a = client.trace([1]);
    const b = client.neighbours([2]);
    let prevented = false;
    w.onerror?.({ message: 'worker.js: 404', preventDefault: () => (prevented = true) } as unknown as ErrorEvent);
    await expect(a).rejects.toThrow('The engine stopped: worker.js: 404');
    await expect(b).rejects.toThrow('The engine stopped');
    await expect(client.trace([3])).rejects.toThrow('The engine stopped');
    expect(w.posted.length).toBe(2);
    expect(w.terminated).toBe(true);
    expect(prevented).toBe(true);
  });

  it('fails when a reply cannot be read', async () => {
    const w = new FakeWorker();
    const client = new EngineClient(w);
    const a = client.trace([1]);
    w.onmessageerror?.({} as MessageEvent);
    await expect(a).rejects.toThrow('could not be read');
  });

  it('rejects a call whose body cannot be sent, and keeps working', async () => {
    const w = new FakeWorker();
    w.postMessage = () => {
      throw new DOMException('could not be cloned', 'DataCloneError');
    };
    const client = new EngineClient(w);
    await expect(client.trace([1])).rejects.toThrow('could not be cloned');
  });

  it('ignores replies to calls it never made', () => {
    const w = new FakeWorker();
    new EngineClient(w);
    expect(() => w.reply({ id: 99, type: 'traced', traces: [] })).not.toThrow();
  });
});
