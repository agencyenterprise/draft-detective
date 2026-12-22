'use client';

import { useState, useCallback, useEffect } from 'react';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Label } from '@/components/ui/label';
import { FileUpload } from '@/components/ui/file-upload';
import { FileListItem } from '@/components/analysis-form/file-list-item';
import { UploadProgressList } from '@/components/ui/upload-progress-list';
import { useUpload } from '@/lib/hooks/upload';
import { FileRole, startMultipleWorkflowsApiWorkflowsStartMultiplePost, WorkflowRunType } from '@/lib/generated-api';
import { toast } from 'sonner';
import { useQueryClient } from '@tanstack/react-query';
import { projectQueryKeys } from '@/lib/hooks/use-project-data';
import { useToastMutation } from '@/lib/hooks/use-toast-mutation';

export interface FileUploadDialogProps {
  isOpen: boolean;
  title: string;
  description: string;
  multiple?: boolean;
  projectId: string;
  /** When set, force-matches the uploaded file to this reference instead of triggering the matching workflow. */
  referenceId?: string;
  onCancel: () => void;
  onComplete?: () => void;
}

export function FileUploadDialog({
  isOpen,
  title,
  description,
  multiple = false,
  projectId,
  referenceId,
  onCancel,
  onComplete,
}: FileUploadDialogProps) {
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const queryClient = useQueryClient();

  const startMatching = useToastMutation({
    mutationFn: () =>
      startMultipleWorkflowsApiWorkflowsStartMultiplePost({
        body: {
          project_id: projectId,
          workflow_types: [WorkflowRunType.ReferenceFileMatching],
        },
      }),
    successMessage: 'Files uploaded. Matching them to your references.',
    errorMessage: 'Failed to match the files to your references',
    // Not awaited: the mutation would wait for every project query to refetch before closing the dialog.
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: projectQueryKeys.all(projectId) });
    },
    onSettled: () => onComplete?.(),
  });
  const { mutate: startMatchingMutate, reset: resetStartMatching } = startMatching;
  const isStartingWorkflow = startMatching.isPending;

  const handleAllComplete = useCallback(() => {
    if (referenceId) {
      queryClient.invalidateQueries({ queryKey: projectQueryKeys.all(projectId) });
      toast.success('File uploaded and matched to reference.');
      onComplete?.();
      return;
    }
    startMatchingMutate();
  }, [referenceId, projectId, queryClient, onComplete, startMatchingMutate]);

  const uploadHook = useUpload({
    projectId,
    fileRole: FileRole.Support,
    referenceId,
    // When nothing uploaded, the progress view offers Done instead.
    onSettled: ({ completed }) => {
      if (completed.length > 0) handleAllComplete();
    },
  });

  // Start fresh each time the dialog opens, during render rather than in an
  // effect so the first open frame never shows the previous selection.
  const [wasOpen, setWasOpen] = useState(isOpen);
  if (isOpen !== wasOpen) {
    setWasOpen(isOpen);
    if (isOpen) setSelectedFiles([]);
  }

  // The upload hook owns an Uppy instance and the matching call lives in the
  // query client, so clearing them is a side effect.
  const resetUploads = uploadHook.reset;
  useEffect(() => {
    if (!isOpen) return;
    resetUploads();
    resetStartMatching();
  }, [isOpen, resetUploads, resetStartMatching]);

  const handleFilesChange = (newFiles: File[]) => {
    setSelectedFiles(multiple ? newFiles : newFiles.slice(-1));
  };

  const handleRemoveFile = (index: number) => {
    setSelectedFiles((prev) => prev.filter((_, i) => i !== index));
  };

  const handleClose = useCallback(() => {
    setSelectedFiles([]);
    uploadHook.reset();
    onCancel();
  }, [onCancel, uploadHook]);

  const handleConfirm = async () => {
    if (selectedFiles.length === 0) return;
    uploadHook.startUpload(selectedFiles);
  };

  const canSubmit = selectedFiles.length > 0;

  const getSubmitLabel = () => {
    if (multiple) {
      return `Upload ${selectedFiles.length} file${selectedFiles.length !== 1 ? 's' : ''}`;
    }
    return 'Upload';
  };

  const isUploading = uploadHook.isUploading || isStartingWorkflow;
  // Once files have been handed to the uploader we switch from the file-picker
  // view to the progress view. Both share the same dialog shell.
  const showProgress = uploadHook.files.length > 0;
  // Nothing is uploading or paused any more: every file finished or failed, so
  // the progress view must offer a way out even when none succeeded.
  const settled = showProgress && !isUploading && !uploadHook.files.some((f) => f.status === 'paused');

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        // While files are in flight the progress view can't be dismissed by
        // clicking outside or pressing Escape; use Cancel all instead.
        if (!open && (!showProgress || settled) && !isUploading) handleClose();
      }}
    >
      <DialogContent
        className="sm:max-w-3xl max-h-[90vh] flex flex-col overflow-hidden"
        showCloseButton={!showProgress || settled}
      >
        {showProgress ? (
          <>
            <DialogHeader className="flex-shrink-0">
              <DialogTitle>{isStartingWorkflow ? 'Starting file matching...' : 'Uploading files'}</DialogTitle>
              <DialogDescription>
                {isStartingWorkflow
                  ? 'Matching the uploaded files to your references.'
                  : 'Your files are being uploaded. You can cancel at any time.'}
              </DialogDescription>
            </DialogHeader>

            <UploadProgressList
              files={uploadHook.files}
              overallProgress={uploadHook.overallProgress}
              completedCount={uploadHook.completedCount}
              totalCount={uploadHook.totalCount}
              onCancelFile={uploadHook.removeFile}
              onPauseFile={uploadHook.pauseFile}
              onResumeFile={uploadHook.resumeFile}
              onCancelAll={() => {
                uploadHook.cancelAll();
                handleClose();
              }}
              onPauseAll={uploadHook.pauseAll}
              onResumeAll={uploadHook.resumeAll}
              className="flex-1 min-h-0"
            />

            {settled && (
              <DialogFooter className="flex-shrink-0">
                <Button onClick={handleClose}>Done</Button>
              </DialogFooter>
            )}
          </>
        ) : (
          <>
            <DialogHeader>
              <DialogTitle>{title}</DialogTitle>
              <DialogDescription>{description}</DialogDescription>
            </DialogHeader>

            <div className="space-y-4 flex-1 overflow-y-auto min-h-0">
              <div className="space-y-2">
                <Label>{multiple ? 'Select Source Files' : 'Select Source File'}</Label>
                <FileUpload
                  files={selectedFiles}
                  onFilesChange={handleFilesChange}
                  accept=".pdf,.doc,.docx,.txt,.md"
                  multiple={multiple}
                  maxSize={500}
                  className="h-36"
                  disabled={isUploading}
                  compact
                />
              </div>

              {selectedFiles.length > 0 && (
                <div className="space-y-2">
                  <Label>{multiple ? `Selected Files (${selectedFiles.length})` : 'Selected File'}</Label>
                  <div className="space-y-1">
                    {selectedFiles.map((file, index) => (
                      <FileListItem
                        key={index}
                        file={file}
                        type={FileRole.Support}
                        onRemove={() => handleRemoveFile(index)}
                      />
                    ))}
                  </div>
                </div>
              )}
            </div>

            <DialogFooter className="flex-shrink-0">
              <Button variant="outline" onClick={handleClose} disabled={isUploading}>
                Cancel
              </Button>
              <Button onClick={handleConfirm} disabled={!canSubmit || isUploading}>
                {getSubmitLabel()}
              </Button>
            </DialogFooter>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
