import { useEffect, useState } from 'react';

const loadingState = { data: null, loading: true, error: null };
const idleState = { ...loadingState, loading: false };

export default function useResource(loader, id, refreshInterval = 0) {
  const [state, setState] = useState(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!loader) return;
    let active = true;
    let inFlight = false;
    const request = { loader, id, attempt };
    async function load() {
      if (inFlight) return;
      inFlight = true;
      try {
        const data = await loader(id);
        if (active) setState({ request, data, loading: false, error: null });
      } catch (error) {
        if (active) setState({ request, data: null, loading: false, error });
      } finally {
        inFlight = false;
      }
    }
    function refresh() {
      if (!document.hidden) void load();
    }
    void load();
    const timer = refreshInterval && window.setInterval(refresh, refreshInterval);
    if (refreshInterval) window.addEventListener('focus', refresh);
    return () => {
      active = false;
      if (refreshInterval) {
        window.clearInterval(timer);
        window.removeEventListener('focus', refresh);
      }
    };
  }, [loader, id, attempt, refreshInterval]);
  const current = state &&
    state.request.loader === loader && state.request.id === id && state.request.attempt === attempt;
  const { data, loading, error } = current ? state : loader ? loadingState : idleState;
  return { data, loading, error, retry: () => setAttempt((value) => value + 1) };
}
