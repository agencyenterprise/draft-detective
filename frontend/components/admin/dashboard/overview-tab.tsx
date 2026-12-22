'use client';

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { AdminDashboardResponse, DashboardFailureCause } from '@/lib/generated-api';
import { ActivityCharts } from './activity-charts';
import { AssessmentUsage } from './assessment-usage';
import { AssessmentsTable } from './assessments-table';
import { RunOutcomes } from './run-outcomes';
import { StatTile } from './stat-tile';

/** The Overview tab: headline figures, activity, and how each assessment fared. */
export function OverviewTab({
  data,
  rangeLabel,
  comparisonLabel,
  causes,
  onShowRuns,
}: {
  data: AdminDashboardResponse;
  rangeLabel: string;
  comparisonLabel: string;
  causes: DashboardFailureCause[] | undefined;
  onShowRuns: (workflowType: string, causeKey: string | null) => void;
}) {
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile
          label="Active users"
          value={data.active_users.current}
          previous={data.active_users.previous}
          comparisonLabel={comparisonLabel}
          hint={`${data.total_users.toLocaleString('en-US')} registered · ${data.new_users.current.toLocaleString('en-US')} new`}
        />
        <StatTile
          label="Assessments run"
          value={data.assessments_run.current}
          previous={data.assessments_run.previous}
          comparisonLabel={comparisonLabel}
          hint="Workflows a user chose to run"
        />
        <StatTile
          label="Projects created"
          value={data.projects_created.current}
          previous={data.projects_created.previous}
          comparisonLabel={comparisonLabel}
        />
        <StatTile
          label="Feedback shared"
          value={data.feedback_received.current}
          previous={data.feedback_received.previous}
          comparisonLabel={comparisonLabel}
          hint={`${data.feedback.thumbs_up} up · ${data.feedback.thumbs_down} down`}
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Activity</CardTitle>
          <CardDescription>
            Per {data.granularity}, over the last {rangeLabel}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ActivityCharts activity={data.activity} granularity={data.granularity} />
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Most used assessments</CardTitle>
            <CardDescription>Runs started in this period, share of all assessment runs</CardDescription>
          </CardHeader>
          <CardContent>
            <AssessmentUsage workflows={data.workflows} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Health</CardTitle>
            <CardDescription>Outcomes across every workflow, and how users rated the results</CardDescription>
          </CardHeader>
          <CardContent>
            <RunOutcomes workflows={data.workflows} feedback={data.feedback} />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Assessment detail</CardTitle>
          <CardDescription>
            Median time is measured over completed runs. Internal workflows run as dependencies of the assessments
            above. Open a row with failures to see their causes.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <AssessmentsTable workflows={data.workflows} causes={causes} onShowRuns={onShowRuns} />
        </CardContent>
      </Card>
    </div>
  );
}
