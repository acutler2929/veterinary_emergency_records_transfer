import { createContext, useContext } from 'react';
import { recordsApi } from '../services/api';

export const WorkspaceContext = createContext({
  api: recordsApi,
  preview: false,
  prefix: '',
  can: () => false,
});
export function useWorkspace() {
  return useContext(WorkspaceContext);
}
