import type { FileRole } from '../../generated-api';

export type UploadStatus = 'pending' | 'uploading' | 'paused' | 'completing' | 'completed' | 'error';

export interface UploadProgress {
  uploaded_size: number;
  total_size: number;
  progress_percent: number;
}

export interface UploadFileState {
  id: string;
  file: File;
  status: UploadStatus;
  progress: UploadProgress;
  error?: string;
}

export interface UseUploadOptions {
  /** The project ID to upload the files to. */
  projectId: string;
  /** The role of the file to upload. */
  fileRole?: FileRole;
  /** When set, the backend will force-match the uploaded file to this reference. */
  referenceId?: string;
  /**
   * Called once every file handed over since the last reset has completed, failed or been cancelled one by one,
   * however many of them uploaded. Not called after `cancelAll`, which returns the same news to its caller. The batch
   * starts empty only on `reset()`, so call it before handing over each new batch.
   */
  onSettled?: (outcome: UploadOutcome) => void;
}

/** How a batch of uploads ended. */
export interface UploadOutcome {
  /** The files that uploaded, in the order they finished. */
  completed: File[];
  /** How many files were handed over, counting the ones that failed or were cancelled. */
  total: number;
}

export interface UseUploadReturn {
  files: UploadFileState[];
  isUploading: boolean;
  overallProgress: number;
  completedCount: number;
  totalCount: number;
  addFiles: (files: File[]) => void;
  removeFile: (fileId: string) => void;
  startUpload: (filesToUpload?: File[]) => void;
  pauseFile: (fileId: string) => void;
  resumeFile: (fileId: string) => void;
  pauseAll: () => void;
  resumeAll: () => void;
  /** Stops every unfinished upload, and returns the files that had already uploaded. */
  cancelAll: () => File[];
  reset: () => void;
}

export interface SingleUploadOptions {
  projectId: string;
  fileRole: FileRole;
  onProgress?: (progress: UploadProgress) => void;
}

export function createProgress(uploaded: number, total: number): UploadProgress {
  return {
    uploaded_size: uploaded,
    total_size: total,
    progress_percent: total > 0 ? Math.round((uploaded / total) * 100) : 0,
  };
}

export { formatBytes } from '@/lib/utils';

export function isActiveStatus(status: UploadStatus): boolean {
  return status === 'pending' || status === 'uploading' || status === 'completing';
}
