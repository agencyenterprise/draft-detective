/**
 * React hook for managing multiple file uploads with progress tracking.
 * Used by the reference file dialog and the Review Assistant's request composer.
 */

import { useState, useCallback, useLayoutEffect, useRef, useMemo } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import Uppy from '@uppy/core';
import Tus from '@uppy/tus';
import { FileRole } from '../../generated-api';
import { UPLOAD_CONFIG, createTusOptions } from './config';
import type { UseUploadOptions, UseUploadReturn, UploadFileState, UploadStatus } from './types';
import { createProgress, isActiveStatus } from './types';
import { projectQueryKeys } from '@/lib/hooks/use-project-data';

export function useUpload(options: UseUploadOptions): UseUploadReturn {
  const { projectId, fileRole = FileRole.Support, referenceId, onSettled } = options;

  const queryClient = useQueryClient();
  const [files, setFiles] = useState<UploadFileState[]>([]);
  const uppyRef = useRef<Uppy | null>(null);
  const fileMapRef = useRef<Map<string, { file: File; state: UploadFileState }>>(new Map());

  // Refs for callbacks to get latest values in event handlers
  const callbackRefs = useRef({ onSettled });

  useLayoutEffect(() => {
    callbackRefs.current = { onSettled };
  });

  // The files handed over since the last reset: the Uppy ids still unsettled, the files that uploaded, and how many
  // came in. Uppy's handlers update it, so it is a ref rather than state.
  const batchRef = useRef(newBatch());

  /** Settles one file (or, without an id, checks the batch after a file was turned away); the last one reports. */
  const settle = useCallback((uppyId?: string) => {
    const batch = batchRef.current;
    if (uppyId !== undefined && !batch.open.delete(uppyId)) return;
    if (batch.open.size > 0) return;
    callbackRefs.current.onSettled?.({ completed: [...batch.completed], total: batch.total });
  }, []);

  const findUppyId = useCallback((fileId: string): string | undefined => {
    for (const [uppyId, entry] of fileMapRef.current.entries()) {
      if (entry.state.id === fileId) return uppyId;
    }
    return undefined;
  }, []);

  const updateFileState = useCallback((fileId: string, updates: Partial<UploadFileState>) => {
    setFiles((prev) => prev.map((f) => (f.id === fileId ? { ...f, ...updates } : f)));
  }, []);

  // Create Uppy instance with all event listeners registered immediately
  const getUppy = useCallback(() => {
    if (uppyRef.current) return uppyRef.current;

    const uppy = new Uppy({
      id: `uppy-${projectId}`,
      autoProceed: false,
      restrictions: {
        maxFileSize: UPLOAD_CONFIG.maxFileSize,
        allowedFileTypes: [...UPLOAD_CONFIG.allowedFileTypes],
      },
    });

    uppy.use(Tus, createTusOptions());

    uppy.on('upload-progress', (file, progress) => {
      if (!file) return;
      const entry = fileMapRef.current.get(file.id);
      if (entry) {
        updateFileState(entry.state.id, {
          status: 'uploading',
          progress: createProgress(progress.bytesUploaded ?? 0, progress.bytesTotal ?? 1),
        });
      }
    });

    uppy.on('upload-success', (file) => {
      if (!file) return;
      const entry = fileMapRef.current.get(file.id);
      if (entry) {
        updateFileState(entry.state.id, {
          status: 'completed',
          progress: createProgress(file.size ?? 0, file.size ?? 0),
        });
        // The project the file went to, set by addFiles from the render that added it.
        queryClient.invalidateQueries({ queryKey: projectQueryKeys.all(String(file.meta.project_id)) });
        batchRef.current.completed.push(entry.file);
        settle(file.id);
      }
    });

    uppy.on('upload-error', (file, error) => {
      if (!file) return;
      const entry = fileMapRef.current.get(file.id);
      if (entry) {
        const errorMessage = error?.message || 'Upload failed';
        updateFileState(entry.state.id, { status: 'error', error: errorMessage });
        toast.error(`Failed to upload ${file.name}: ${errorMessage}`);
        settle(file.id);
      }
    });

    uppy.on('pause-all', () => {
      setFiles((prev) => prev.map((f) => (f.status === 'uploading' ? { ...f, status: 'paused' as UploadStatus } : f)));
    });

    uppy.on('resume-all', () => {
      setFiles((prev) => prev.map((f) => (f.status === 'paused' ? { ...f, status: 'uploading' as UploadStatus } : f)));
    });

    uppyRef.current = uppy;
    return uppy;
  }, [projectId, queryClient, updateFileState, settle]);

  const addFiles = useCallback(
    (newFiles: File[]) => {
      const uppy = getUppy();
      const newStates: UploadFileState[] = [];
      let turnedAway = 0;
      batchRef.current.total += newFiles.length;

      for (const file of newFiles) {
        const stateId = `${projectId}-${file.name}-${Date.now()}-${Math.random()}`;
        const state: UploadFileState = {
          id: stateId,
          file,
          status: 'pending',
          progress: createProgress(0, file.size),
        };
        newStates.push(state);

        try {
          const meta: Record<string, string> = {
            filename: file.name,
            filetype: file.type ?? '',
            project_id: projectId,
            role: fileRole,
          };
          if (referenceId) {
            meta.reference_id = referenceId;
          }
          const uppyFileId = uppy.addFile({
            name: file.name,
            type: file.type,
            data: file,
            meta,
          });
          fileMapRef.current.set(uppyFileId, { file, state });
          batchRef.current.open.add(uppyFileId);
        } catch (err) {
          // Uppy turned the file away before it started (a restriction, or a
          // duplicate). Report it like a failed upload: no upload event follows.
          const error = err instanceof Error ? err : new Error('Failed to add file');
          state.status = 'error';
          state.error = error.message;
          toast.error(`Failed to upload ${file.name}: ${error.message}`);
          turnedAway += 1;
        }
      }

      setFiles((prev) => [...prev, ...newStates]);
      if (turnedAway > 0) settle();
    },
    [getUppy, projectId, fileRole, referenceId, settle],
  );

  const removeFile = useCallback(
    (fileId: string) => {
      const uppy = getUppy();
      const uppyId = findUppyId(fileId);
      if (uppyId) {
        try {
          uppy.removeFile(uppyId);
        } catch {
          // File might already be removed
        }
        fileMapRef.current.delete(uppyId);
      }
      setFiles((prev) => prev.filter((f) => f.id !== fileId));
      if (uppyId) settle(uppyId);
    },
    [getUppy, findUppyId, settle],
  );

  const startUpload = useCallback(
    (filesToUpload?: File[]) => {
      const uppy = getUppy();
      if (filesToUpload && filesToUpload.length > 0) {
        addFiles(filesToUpload);
      }
      setFiles((prev) => prev.map((f) => (f.status === 'pending' ? { ...f, status: 'uploading' as UploadStatus } : f)));
      uppy.upload();
    },
    [getUppy, addFiles],
  );

  const pauseFile = useCallback(
    (fileId: string) => {
      const uppy = getUppy();
      const uppyId = findUppyId(fileId);
      if (uppyId) {
        uppy.pauseResume(uppyId);
        updateFileState(fileId, { status: 'paused' });
      }
    },
    [getUppy, findUppyId, updateFileState],
  );

  const resumeFile = useCallback(
    (fileId: string) => {
      const uppy = getUppy();
      const uppyId = findUppyId(fileId);
      if (uppyId) {
        uppy.pauseResume(uppyId);
        updateFileState(fileId, { status: 'uploading' });
      }
    },
    [getUppy, findUppyId, updateFileState],
  );

  const pauseAll = useCallback(() => getUppy().pauseAll(), [getUppy]);
  const resumeAll = useCallback(() => getUppy().resumeAll(), [getUppy]);

  const cancelAll = useCallback(() => {
    // Nothing left to settle, so nothing reports: the caller hears what uploaded from the return value.
    batchRef.current.open.clear();
    getUppy().cancelAll();
    setFiles((prev) =>
      prev.map((f) =>
        isActiveStatus(f.status) || f.status === 'paused'
          ? { ...f, status: 'error' as UploadStatus, error: 'Cancelled' }
          : f,
      ),
    );
    return [...batchRef.current.completed];
  }, [getUppy]);

  const reset = useCallback(() => {
    if (uppyRef.current) {
      uppyRef.current.cancelAll();
      uppyRef.current.destroy();
      uppyRef.current = null;
    }
    fileMapRef.current.clear();
    batchRef.current = newBatch();
    setFiles([]);
  }, []);

  const isUploading = useMemo(() => files.some((f) => isActiveStatus(f.status)), [files]);
  const completedCount = useMemo(() => files.filter((f) => f.status === 'completed').length, [files]);
  const overallProgress = useMemo(
    () =>
      files.length > 0 ? Math.round(files.reduce((sum, f) => sum + f.progress.progress_percent, 0) / files.length) : 0,
    [files],
  );

  return {
    files,
    isUploading,
    overallProgress,
    completedCount,
    totalCount: files.length,
    addFiles,
    removeFile,
    startUpload,
    pauseFile,
    resumeFile,
    pauseAll,
    resumeAll,
    cancelAll,
    reset,
  };
}

function newBatch() {
  return { open: new Set<string>(), completed: [] as File[], total: 0 };
}
