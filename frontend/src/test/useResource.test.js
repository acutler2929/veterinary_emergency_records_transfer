import { renderHook, waitFor } from '@testing-library/react';
import { expect, it } from 'vitest';
import useResource from '../hooks/useResource';

it('does not render one record under a different route ID', async () => {
  const rendered = [];
  const loader = async (id) => ({ id });
  const { rerender, result } = renderHook((id) => {
    const state = useResource(loader, id);
    rendered.push([id, state.data?.id]);
    return state;
  }, { initialProps: '42' });

  await waitFor(() => expect(result.current.data).toEqual({ id: '42' }));
  rerender('43');
  await waitFor(() => expect(result.current.data).toEqual({ id: '43' }));
  expect(rendered).not.toContainEqual(['43', '42']);
});
