import type { MapRun } from '@/lib/generated-api';
import { format } from 'date-fns';
import { AlertTriangle } from 'lucide-react';

export function MapFailure({ item }: { item: MapRun }) {
  const { run, total, checked } = item;
  return (
    <div role="alert" className="space-y-2 text-center text-sm">
      <AlertTriangle className="mx-auto size-6 text-destructive" />
      <h3 className="font-medium text-destructive">Reasoning map failed</h3>
      <p className="wrap-anywhere">{run.failure_message || 'The run ended before the map was ready.'}</p>
      <p className="text-xs text-muted-foreground">
        Started {format(new Date(run.created_at), 'MMM d, h:mm a')}
        {total > 0 && ` · ${checked} of ${total} checks completed`}
      </p>
    </div>
  );
}
