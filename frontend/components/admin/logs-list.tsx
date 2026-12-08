'use client';

import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { getErrorMessage } from '@/lib/api-error';
import {
  downloadAllLogsApiAdminLogsDownloadAllGet,
  downloadLogDayApiAdminLogsDownloadDayDayGet,
  listLogsApiAdminLogsGet,
  LogDayInfo,
} from '@/lib/generated-api';
import { type FileResponse, saveFileResponse } from '@/lib/file-download';
import { useToastMutation } from '@/lib/hooks/use-toast-mutation';
import { formatBytes } from '@/lib/utils';
import { useQuery } from '@tanstack/react-query';
import { format } from 'date-fns';
import { Download, FileArchive, Loader2 } from 'lucide-react';

export function LogsList() {
  const {
    data: logDays,
    isLoading,
    error,
  } = useQuery({
    queryKey: ['admin', 'logs'],
    queryFn: () => listLogsApiAdminLogsGet(),
  });

  const download = useToastMutation({
    mutationFn: async (day: LogDayInfo) => {
      const file = (await downloadLogDayApiAdminLogsDownloadDayDayGet({
        path: { day: day.date },
        responseStyle: 'fields',
      })) as unknown as FileResponse;
      saveFileResponse(file, `logs-${day.date}.zip`);
    },
    errorMessage: 'Failed to download log files',
  });
  const downloading = download.isPending ? download.variables?.date : null;

  const downloadAll = useToastMutation({
    mutationFn: async () => {
      const file = (await downloadAllLogsApiAdminLogsDownloadAllGet({
        responseStyle: 'fields',
      })) as unknown as FileResponse;
      saveFileResponse(file, 'logs.zip');
    },
    errorMessage: 'Failed to download log files',
  });

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div>
          <CardTitle>Application Logs</CardTitle>
          <CardDescription className="mt-1">
            One row per day. Every API process writes its own file, and a day downloads as a zip of all of them.
          </CardDescription>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => downloadAll.mutate()}
          disabled={!logDays?.length || downloadAll.isPending}
        >
          {downloadAll.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileArchive className="h-4 w-4" />}
          Download all
        </Button>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <div className="flex items-center justify-center py-12">
            <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
          </div>
        ) : error ? (
          <div className="text-center py-8">
            <p className="text-destructive">{getErrorMessage(error, 'Failed to load log files')}</p>
          </div>
        ) : !logDays || logDays.length === 0 ? (
          <div className="text-center py-12 text-muted-foreground">No log files found.</div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Day</TableHead>
                <TableHead>Files</TableHead>
                <TableHead>Size</TableHead>
                <TableHead>Last Written</TableHead>
                <TableHead className="text-right">Download</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {logDays.map((day: LogDayInfo) => (
                <TableRow key={day.date}>
                  <TableCell className="font-mono text-sm">{day.date}</TableCell>
                  <TableCell className="text-muted-foreground text-sm">{day.file_count}</TableCell>
                  <TableCell className="text-muted-foreground text-sm">{formatBytes(day.size_bytes)}</TableCell>
                  <TableCell className="text-muted-foreground text-sm">
                    {format(new Date(day.modified_at), 'MMM d, yyyy HH:mm')}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => download.mutate(day)}
                      disabled={downloading === day.date}
                    >
                      {downloading === day.date ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <Download className="h-4 w-4" />
                      )}
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
