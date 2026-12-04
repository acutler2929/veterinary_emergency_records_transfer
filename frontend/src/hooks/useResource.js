import { useEffect, useState } from 'react';

const loadingState = { data: null, loading: true, error: null };

export default function useResource(loader, id) {
  const [state, setState] = useState(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    const request = { loader, id, attempt };
    Promise.resolve()
      .then(() => loader(id))
      .then((data) => {
        if (active) setState({ request, data, loading: false, error: null });
      })
      .catch((error) => {
        if (active) setState({ request, data: null, loading: false, error });
      });
    return () => {
      active = false;
    };
  }, [loader, id, attempt]);
  const current = state &&
    state.request.loader === loader && state.request.id === id && state.request.attempt === attempt;
  const { data, loading, error } = current ? state : loadingState;
  return { data, loading, error, retry: () => setAttempt((value) => value + 1) };
}
