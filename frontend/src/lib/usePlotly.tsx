import { useEffect, useState } from 'react';
import { loadPlotly, type PlotlyStatic } from './plotly';

/**
 * Loads the bundled Plotly module once and exposes a visible degraded state
 * if the chunk fails to load (instead of silently rendering an empty panel).
 */
export function usePlotly() {
  const [plotly, setPlotly] = useState<PlotlyStatic | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let alive = true;
    loadPlotly()
      .then(m => { if (alive) setPlotly(m); })
      .catch(() => { if (alive) setFailed(true); });
    return () => { alive = false; };
  }, []);

  return { plotly, failed };
}

export const CHART_LOAD_ERROR = (
  <div style={{ padding: '1rem', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
    Chart library failed to load — reload the page to retry.
  </div>
);
