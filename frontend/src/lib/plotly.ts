/**
 * Self-hosted Plotly loader.
 *
 * The chart library is bundled (plotly.js-dist-min, a real dependency — no
 * runtime CDN fetch), but importing it statically would put ~3.5 MB into the
 * initial chunk. Instead each chart component calls `loadPlotly()` and React
 * renders once the module resolves; Vite code-splits the bundle into its own
 * chunk, so first paint of the rest of the dashboard doesn't absorb it.
 *
 * If the dynamic import ever fails (corrupted chunk, exotic CSP), the promise
 * rejects and callers render a visible degraded state — never a silent empty
 * panel.
 */

/** Minimal surface of the bundled Plotly module the dashboard uses. */
export interface PlotlyStatic {
  react(
    el: HTMLElement,
    data: Array<Record<string, unknown>>,
    layout?: Record<string, unknown>,
    config?: Record<string, unknown>,
  ): Promise<void>;
  purge(el: HTMLElement): void;
  Plots: { resize(el: HTMLElement): void };
}

let pending: Promise<PlotlyStatic> | null = null;

export function loadPlotly(): Promise<PlotlyStatic> {
  if (!pending) {
    pending = import('plotly.js-dist-min').then(
      (mod) => ((mod.default ?? mod) as unknown) as PlotlyStatic,
    ).catch((err) => {
      // Allow a later retry (e.g. after a transient failure) instead of
      // caching a failed import forever.
      pending = null;
      throw err;
    });
  }
  return pending;
}
