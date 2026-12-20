/**
 * Fetching the model's files, with a second and third try (#124). A phone on a train drops a
 * request now and then, and a static host answers 5xx or 429 for a moment: those are tried again
 * after a short wait. A 404 or another 4xx means the file is not there, and is not.
 */
export type Fetch = (url: string) => Promise<Response>;
export type Sleep = (ms: number) => Promise<void>;

const sleep: Sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Worth another try: no answer at all, a timeout, too many requests, or a server error. */
export const transient = (status: number): boolean => status === 408 || status === 429 || status >= 500;

export interface FetchOptions {
  fetch?: Fetch;
  sleep?: Sleep;
  /** The waits before the second and later tries, in ms. */
  waits?: number[];
}

/** Fetch a URL and read its body, trying again on passing failures. */
export async function fetchRead<T>(url: string, read: (r: Response) => Promise<T>, opts: FetchOptions = {}): Promise<T> {
  const get = opts.fetch ?? ((u: string) => fetch(u));
  const wait = opts.sleep ?? sleep;
  const waits = opts.waits ?? [400, 1200];
  for (let attempt = 0; ; attempt++) {
    let failure: Error;
    let again: boolean;
    try {
      const r = await get(url);
      if (r.ok) return await read(r);
      failure = new Error(`${url}: HTTP ${r.status}`);
      again = transient(r.status);
    } catch (error) {
      if (error instanceof NotJson) throw error;
      // No answer at all (offline, a reset connection), or the body was cut off.
      failure = error instanceof Error ? error : new Error(String(error));
      again = true;
    }
    if (!again || attempt >= waits.length) throw failure;
    await wait(waits[attempt]);
  }
}

/** A file that came back as something else, such as a dev server's index page. */
export class NotJson extends Error {}

export const fetchBytes = (url: string, opts: FetchOptions = {}): Promise<ArrayBuffer> => fetchRead(url, (r) => r.arrayBuffer(), opts);

/** A JSON file: an answer that is not JSON is an error, and is not tried again. */
export const fetchJson = <T>(url: string, opts: FetchOptions = {}): Promise<T> =>
  fetchRead(
    url,
    async (r) => {
      const type = r.headers.get('content-type') ?? '';
      if (type && !type.includes('json')) throw new NotJson(`${url}: not JSON (${type.split(';')[0]})`);
      return (await r.json()) as T;
    },
    opts,
  );
