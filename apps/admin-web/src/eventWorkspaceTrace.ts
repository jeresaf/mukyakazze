import {useId, useLayoutEffect} from 'react';

type Fields = Record<string, string | number | null>;
export type EventWorkspaceTrace = Fields & {event: string};

declare global {
  interface Window {
    __mukEventWorkspaceTrace?: (record: EventWorkspaceTrace) => void;
  }
}

export function traceEventWorkspace(event: string, fields: Fields) {
  window.__mukEventWorkspaceTrace?.({event, ...fields});
}

export function useEventWorkspaceCommit(component: string, fields: Fields) {
  const instance = useId();
  useLayoutEffect(() => {
    traceEventWorkspace('mount', {component, instance, ...fields});
    return () => traceEventWorkspace('unmount', {component, instance, ...fields});
  }, [component, instance]);
  useLayoutEffect(() => {
    traceEventWorkspace('commit', {component, instance, ...fields});
  });
}
