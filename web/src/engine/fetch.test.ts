import { describe, expect, it } from 'vitest';
import { fetchBytes, fetchJson, transient } from './fetch';

const ok = (text: string) => new Response(text, { status: 200 });
const status = (code: number) => new Response('', { status: code });

function script(...answers: (Response | Error)[]) {
  const urls: string[] = [];
  const waits: number[] = [];
  return {
    urls,
    waits,
    opts: {
      fetch: async (url: string) => {
        urls.push(url);
        const a = answers.shift();
        if (!a) throw new Error('no more answers');
        if (a instanceof Error) throw a;
        return a;
      },
      sleep: async (ms: number) => {
        waits.push(ms);
      },
    },
  };
}

describe('fetching the model files', () => {
  it('returns the bytes on the first good answer', async () => {
    const s = script(ok('abc'));
    expect(new TextDecoder().decode(await fetchBytes('a.bin', s.opts))).toBe('abc');
    expect(s.waits).toEqual([]);
  });

  it('tries again after a dropped connection or a passing server error', async () => {
    const s = script(new TypeError('Failed to fetch'), status(503), ok('x'));
    expect(new TextDecoder().decode(await fetchBytes('a.bin', s.opts))).toBe('x');
    expect(s.urls).toEqual(['a.bin', 'a.bin', 'a.bin']);
    expect(s.waits).toEqual([400, 1200]);
  });

  it('gives up after the last try with the last failure', async () => {
    const s = script(status(500), status(502), status(504));
    await expect(fetchBytes('a.bin', s.opts)).rejects.toThrow('a.bin: HTTP 504');
    expect(s.urls.length).toBe(3);
  });

  it('does not try again for a file that is not there', async () => {
    const s = script(status(404), ok('never'));
    await expect(fetchBytes('gone.bin', s.opts)).rejects.toThrow('gone.bin: HTTP 404');
    expect(s.urls.length).toBe(1);
    expect(s.waits).toEqual([]);
  });

  it('knows which answers pass', () => {
    expect([408, 429, 500, 503].every(transient)).toBe(true);
    expect([400, 403, 404, 410].some(transient)).toBe(false);
  });

  it('reads JSON, and refuses a page that is not JSON without trying again', async () => {
    const good = script(new Response('{"n":3}', { headers: { 'content-type': 'application/json' } }));
    expect(await fetchJson<{ n: number }>('m.json', good.opts)).toEqual({ n: 3 });
    const html = script(new Response('<!doctype html>', { headers: { 'content-type': 'text/html; charset=utf-8' } }), ok('{}'));
    await expect(fetchJson('m.json', html.opts)).rejects.toThrow('m.json: not JSON (text/html)');
    expect(html.urls.length).toBe(1);
  });

  it('tries again when a JSON body is cut off', async () => {
    const s = script(new Response('{"n":', { headers: { 'content-type': 'application/json' } }), new Response('{"n":1}', { headers: { 'content-type': 'application/json' } }));
    expect(await fetchJson('m.json', s.opts)).toEqual({ n: 1 });
    expect(s.waits).toEqual([400]);
  });
});
