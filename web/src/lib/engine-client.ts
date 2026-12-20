/** Promise-based client for the engine worker. */
import type { Explained } from '../engine/engine';
import type { AskResult, CatalogueRef, Progress, ReadyInfo, Request, Response, Trace } from '../engine/protocol';
import type { ModelFile, Slice } from '../engine/types';

type Pending = { resolve: (r: Response) => void; reject: (e: Error) => void; onProgress?: (p: Progress) => void };
type Body<T> = T extends unknown ? Omit<T, 'id'> : never;

/** The part of a Worker the client uses, so tests can stand in for one. */
export type WorkerLike = Pick<Worker, 'postMessage' | 'terminate'> & {
  onmessage: ((event: MessageEvent<Response>) => void) | null;
  onerror: ((event: ErrorEvent | Event) => void) | null;
  onmessageerror: ((event: MessageEvent) => void) | null;
};

export class EngineClient {
  private worker: WorkerLike;
  private next = 1;
  private pending = new Map<number, Pending>();
  /** Why the worker can no longer answer, once it cannot (#124). */
  private broken: Error | null = null;

  constructor(worker?: WorkerLike) {
    this.worker = worker ?? (new Worker(new URL('../engine/worker.ts', import.meta.url), { type: 'module' }) as unknown as WorkerLike);
    // A worker that fails to load (its script gone after a redeploy) or dies only says so here:
    // without this every waiting call, and the page with it, would wait forever.
    this.worker.onerror = (event) => {
      event.preventDefault?.();
      const detail = 'message' in event && event.message ? `: ${event.message}` : '';
      this.fail(new Error(`The engine stopped${detail}. Reload the page to start it again.`));
    };
    this.worker.onmessageerror = () => this.fail(new Error('The engine sent a reply that could not be read.'));
    this.worker.onmessage = (event: MessageEvent<Response>) => {
      const msg = event.data;
      const p = this.pending.get(msg.id);
      if (!p) return;
      if (msg.type === 'progress') {
        p.onProgress?.(msg.progress);
        return;
      }
      this.pending.delete(msg.id);
      if (msg.type === 'error') p.reject(new Error(msg.message));
      else p.resolve(msg);
    };
  }

  /** Every waiting call fails with the reason, and so does every later one. */
  private fail(error: Error): void {
    this.broken ??= error;
    const waiting = [...this.pending.values()];
    this.pending.clear();
    for (const p of waiting) p.reject(this.broken);
    this.worker.terminate();
  }

  private call(body: Body<Request>, onProgress?: (p: Progress) => void): Promise<Response> {
    if (this.broken) return Promise.reject(this.broken);
    const id = this.next++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject, onProgress });
      try {
        this.worker.postMessage({ ...body, id } as Request);
      } catch (error) {
        // A body the structured clone cannot copy.
        this.pending.delete(id);
        reject(error instanceof Error ? error : new Error(String(error)));
      }
    });
  }

  async init(slice: Slice, model: ModelFile, catalogue: CatalogueRef | null, onProgress?: (p: Progress) => void): Promise<ReadyInfo> {
    const r = await this.call({ type: 'init', slice, model, catalogue }, onProgress);
    if (r.type !== 'ready') throw new Error('unexpected reply');
    return r.info;
  }

  async explain(history: [number, number][], beta?: number, theta?: number, allowed?: boolean[] | null): Promise<Explained> {
    const r = await this.call({ type: 'explain', history, beta, theta, allowed: allowed ?? null });
    if (r.type !== 'explained') throw new Error('unexpected reply');
    return r.result;
  }

  async trace(seeds: number[]): Promise<Trace[]> {
    const r = await this.call({ type: 'trace', seeds });
    if (r.type !== 'traced') throw new Error('unexpected reply');
    return r.traces;
  }

  async neighbours(rows: number[]): Promise<{ game: number; top: [number, number, number][] }[]> {
    const r = await this.call({ type: 'neighbours', rows });
    if (r.type !== 'neighbours') throw new Error('unexpected reply');
    return r.rows;
  }

  async ask(question: string, history: [number, number][], allowed: boolean[] | null, k = 10): Promise<AskResult> {
    const r = await this.call({ type: 'ask', question, history, allowed, k });
    if (r.type !== 'asked') throw new Error('unexpected reply');
    return r.result;
  }

  async verify(onProgress?: (p: Progress) => void) {
    const r = await this.call({ type: 'verify' }, onProgress);
    if (r.type !== 'verified') throw new Error('unexpected reply');
    return r.result;
  }
}
