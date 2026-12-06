import { useWorkspace } from '../context/WorkspaceContext';
import useResource from './useResource';

const REFRESH_INTERVAL = 30_000;

export default function useDashboard(enabled = true) {
  const { api, upcomingClinicId, hasClinicScope } = useWorkspace();
  return useResource(enabled ? api.dashboard : null, upcomingClinicId, hasClinicScope ? REFRESH_INTERVAL : 0);
}
