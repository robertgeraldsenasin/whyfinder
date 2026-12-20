/**
 * Short notes at the foot of the screen (#122): what just happened, and often a way to take it back
 * ("Removed Rust. Undo"). One at a time, newest wins; each goes after six seconds, or ten when it
 * offers an action, and stays while the pointer or focus is on it.
 */
export interface Toast {
  id: number;
  text: string;
  action?: { label: string; run: () => void };
}

class Toasts {
  current = $state.raw<Toast | null>(null);
  private seq = 0;
  private timer = 0;
  private held = false;

  show(text: string, action?: Toast['action']): void {
    this.current = { id: ++this.seq, text, action };
    this.arm();
  }

  /** Run the toast's action, then put it away. */
  act(): void {
    const action = this.current?.action;
    this.dismiss();
    action?.run();
  }

  dismiss(): void {
    clearTimeout(this.timer);
    this.current = null;
  }

  hold(on: boolean): void {
    this.held = on;
    if (on) clearTimeout(this.timer);
    else this.arm();
  }

  private arm(): void {
    clearTimeout(this.timer);
    if (this.held || !this.current) return;
    const id = this.current.id;
    this.timer = setTimeout(() => this.current?.id === id && (this.current = null), this.current.action ? 10_000 : 6_000) as unknown as number;
  }
}

export const toasts = new Toasts();
