'use client';

import { useEffect, useState, type ComponentProps } from 'react';
import { toast } from 'sonner';
import type { WorkflowConfigDialog as WorkflowConfigDialogContent } from './workflow-config-dialog-content';

export type { WorkflowConfigFormValues } from './workflow-config-dialog-content';

type Content = typeof WorkflowConfigDialogContent;

let loading: Promise<Content> | null = null;

/** One import for the life of the page. A failed one is forgotten, so the next open tries again. */
function loadContent(): Promise<Content> {
  loading ??= import('./workflow-config-dialog-content').then(
    (module) => module.WorkflowConfigDialog,
    (error: unknown) => {
      loading = null;
      throw error;
    },
  );
  return loading;
}

/** Runs `callback` once the browser is idle; Safari has no requestIdleCallback, so it gets a short timer. */
function whenIdle(callback: () => void): () => void {
  if (typeof window.requestIdleCallback === 'function') {
    const id = window.requestIdleCallback(callback, { timeout: 3000 });
    return () => window.cancelIdleCallback(id);
  }
  const id = window.setTimeout(callback, 1000);
  return () => window.clearTimeout(id);
}

/** Runs `callback` once the page has loaded and the browser is then idle, so it never competes with the first load. */
function afterLoadWhenIdle(callback: () => void): () => void {
  if (document.readyState === 'complete') return whenIdle(callback);
  let cancelIdle: (() => void) | undefined;
  const onLoad = () => {
    cancelIdle = whenIdle(callback);
  };
  window.addEventListener('load', onLoad, { once: true });
  return () => {
    window.removeEventListener('load', onLoad);
    cancelIdle?.();
  };
}

/**
 * The run-assessments dialog. It sits closed in the project header on every
 * tab, and its form, picker and lucide's map of every icon name are large, so
 * they stay out of the page's first load: the import starts once the page has
 * loaded and the browser is idle, so a click finds it already there, or on the
 * first open if that comes sooner.
 *
 * Not `next/dynamic`: a lazy component suspends on its first render, and React
 * holds a suspended boundary's reveal for at least 300 ms, which made the first
 * open half a second slower than before. Here the module is imported directly
 * and the dialog mounts, already open, once it has arrived. Once mounted it
 * stays, so closing it still animates; it resets its form on each open.
 */
export function WorkflowConfigDialog(props: ComponentProps<Content>) {
  const [Dialog, setDialog] = useState<Content | null>(null);
  const { isOpen, onCancel } = props;

  // Syncs with the browser's idle scheduler: a failure here is left for the open to report.
  useEffect(() => afterLoadWhenIdle(() => loadContent().catch(() => {})), []);

  // Syncs with the module loader, outside React.
  useEffect(() => {
    if (!isOpen || Dialog) return;
    let current = true;
    loadContent().then(
      (loaded) => current && setDialog(() => loaded),
      () => {
        if (!current) return;
        toast.error('Could not open the dialog. Check your connection and try again.');
        onCancel();
      },
    );
    return () => {
      current = false;
    };
  }, [isOpen, Dialog, onCancel]);

  return Dialog ? <Dialog {...props} /> : null;
}
