# Draft Detective on AWS (Pulumi)

One Pulumi program that deploys Draft Detective to your own AWS account: ECS on
a single EC2 instance at a fixed size, RDS Postgres, EFS for uploads, and HTTPS
through CloudFront.

It is a starting point that works as it is in a commercial AWS region. Most
changes are config (see Config); an account with its own rules, such as AWS
GovCloud or a required set of tags, needs the changes in Adapting it.

## Architecture

![The AWS architecture one stack deploys: CloudFront, the load balancer, one EC2 instance running the ECS task, RDS, EFS and the supporting services](docs/architecture.svg)

How a request travels:

1. **CloudFront** answers on HTTPS. There are two addresses, one per app,
   because the frontend and the API both serve paths under `/api`. Nothing is
   cached.
2. **The load balancer** is internal: it sits in the private subnets with no
   public address, and CloudFront reaches it through VPC origins, so requests
   never cross the public internet after CloudFront. It answers only requests
   that carry the secret header the stack's distributions add. Port 80 goes to
   the frontend, 8000 to the API.
3. **One ECS task on one EC2 instance** runs three containers: `migrate` applies
   the database migrations and exits, then `api` starts; `frontend` calls the API
   from its server side over the task's own network (`http://api:8000`). Browsers
   call the API through its CloudFront address.
4. **RDS Postgres** holds the data and **EFS** the uploaded files, both in
   private subnets. Outbound calls (model APIs, Langfuse, sign-in) leave through
   the NAT gateway; S3 traffic (ECR's image layers) takes a free S3 gateway
   endpoint instead.
5. At start, ECS pulls the images from **ECR** and reads the app's secrets from
   **Secrets Manager** into environment variables; the containers' output goes
   to **CloudWatch Logs**, a **CloudWatch dashboard** charts the stack's
   metrics, and **CloudWatch alarms** email when something stays wrong (see
   Day to day).

How a deploy works:

![How a deploy works: pulumi up builds and pushes the images, keeps its state in S3, decrypts config with KMS and applies the AWS resources; people edit the app keys in Secrets Manager](docs/deploy.svg)

`pulumi up` runs wherever you deploy from, a laptop or a CI runner: it builds
both images with Docker, pushes them to ECR, and creates or updates the AWS
resources, keeping its record of them in the S3 state bucket. The app's keys never pass through it: people edit them in
Secrets Manager (see Secrets).

Both diagrams are drawn by `docs/diagrams.py`: change the coordinates there and
run `uv run python docs/diagrams.py` from `infra/`, then check the SVGs in a
browser.

What it creates, by module in `deploy/`:

| Module | Resources |
|---|---|
| `network.py` | VPC across two availability zones, public and private subnets, one NAT gateway, an S3 gateway endpoint |
| `cdn.py` | Two CloudFront distributions, the frontend's and the API's: HTTPS on `*.cloudfront.net`, no caching; VPC origins to the internal load balancer |
| `security.py` | Security groups: CloudFront to load balancer, load balancer to instance, instance to database and EFS |
| `loadbalancer.py` | Application load balancer, HTTP: `:80` frontend, `:8000` API; internal behind CloudFront; refuses requests without CloudFront's secret header |
| `compute.py`, `iam.py` | ECS cluster, one EC2 instance in an Auto Scaling group of exactly one, roles |
| `containers.py`, `service.py` | The task (migrate, api, frontend containers) and the service that runs it |
| `database.py` | RDS Postgres 16 (pgvector is built in) |
| `storage.py` | EFS file system and access point for uploads |
| `images.py` | ECR repositories; builds and pushes both images on `pulumi up` |
| `app_secrets.py` | Two Secrets Manager secrets: the app's keys (set by people) and what the stack generates |
| `dashboard.py`, `dashboard_widgets.py` | A CloudWatch dashboard of metrics AWS already collects, and the API's latest error lines |
| `alarms.py` | CloudWatch alarms on the same metrics and on the logs' error lines, emailed through an SNS topic |

## Design choices

- **No autoscaling.** Scaling in or out stops workflow runs in the middle. One
  instance sized for the load is simpler than a job queue, and enough for a
  team. Size it with `instanceType`.
- **ECS, not Kubernetes.** No cluster version to keep upgrading and no
  control-plane fee.
- **RDS, not a Postgres container.** Backups, patching and storage growth are
  managed.
- **No tracing or monitoring stack.** The app sends traces to whatever
  `LANGFUSE_HOST` names, if anything.

## Where to run Pulumi

Any machine or CI runner can deploy, given:

- **AWS credentials** for the target account: a profile, SSO, environment
  variables, or a role a CI job assumes (see Deploying from CI).
- **The Pulumi CLI, `uv` and Docker.** `pulumi up` builds both images where it
  runs. Pulumi installs the program's Python dependencies itself, with `uv`.
- **The state bucket and the stack's config file** (see First deploy).

Nothing is tied to one machine. The state lives in S3, and Pulumi locks it while
a deploy runs, so people and CI jobs can take turns deploying the same stack.

### Docker

Any Docker engine works. The image builder finds it through `DOCKER_HOST`, not
`docker context`, so an engine that listens elsewhere than the default socket
needs `DOCKER_HOST`. With Colima, for example:

```bash
export DOCKER_HOST="unix://$HOME/.colima/default/docker.sock"
```

The builder carries its own buildx client, so the `docker-buildx` plugin is
optional.

Images are built for the instance's architecture. The default, `m7g.xlarge`, is
Graviton (arm64): it builds natively on Apple Silicon and on arm64 Linux, such as
GitHub's `ubuntu-24.04-arm` runners, and through emulation, much more slowly,
elsewhere. An x86 instance type (`m7i`) builds natively on x86 machines.

## First deploy

All commands run from `infra/`, with AWS credentials for the target account.
The values are examples: pick your own region, stack name and tags.

```bash
# 1. Once per account and region: the state bucket and the secrets key.
#    Add Key=Value tags after the region if your account wants them (see Tags).
scripts/bootstrap-state.sh us-east-1
pulumi login 's3://<bucket the script printed>?region=us-east-1'

# 2. A stack per environment.
pulumi stack init dev --secrets-provider 'awskms://alias/draft-detective-pulumi?region=us-east-1'
pulumi config set aws:region us-east-1
# Optional: tags on every resource (see Tags), and the other keys in Config.
# stack.example.yaml shows them all.

# 3. The names of the app's keys (values come in step 5). The backend won't
#    start without one sign-in provider: Google, or the three Entra keys.
pulumi config set --plaintext --path 'appSecretKeys[0]' AUTH_GOOGLE_ID
pulumi config set --plaintext --path 'appSecretKeys[1]' AUTH_GOOGLE_SECRET
pulumi config set --plaintext --path 'appSecretKeys[2]' LANGFUSE_HOST   # and so on

# 4. Create the empty app-keys secret, and nothing else yet.
pulumi up --target 'urn:pulumi:<stack>::draft-detective::aws:secretsmanager/secret:Secret::dd-<stack>-app-secrets'

# 5. In the AWS console, set a value for every key listed in step 3
#    (see Secrets: "Editing a value").

# 6. Deploy. The first run is slow: creating RDS and building the images take most of it.
pulumi up
pulumi stack output frontendUrl
```

`pulumi stack init` writes the stack's config to `Pulumi.<stack>.yaml`. Git
ignores it, because it describes one deployment (its region, tags and secrets
key), and the file is needed for every later `pulumi up`. Keep it with the
state, where whoever deploys can fetch it:

```bash
aws s3 cp Pulumi.<stack>.yaml 's3://<state bucket>/stack-config/'   # after each config change
aws s3 cp 's3://<state bucket>/stack-config/Pulumi.<stack>.yaml' .  # on another machine
```

The stack generates `AUTH_SECRET`, the database password and `DATABASE_URL`, and
sets `AUTH_URL`, `FRONTEND_URL` and `MCP_BASE_URL` from CloudFront's
addresses. Any other variable the backend reads (see `lib/config/env.py`) goes in
the app-keys secret, or in `appEnv` when it's neither secret nor something people
should change in the AWS console.

## Secrets

Two Secrets Manager secrets, each a JSON object of environment variables:

- **`dd-<stack>/app-secrets`, the app's keys:** sign-in, Langfuse, Teams, model
  keys, and settings people should be able to change, such as `ADDIN_NAME`.
  People edit the values in the AWS console. Pulumi creates the secret empty and
  never reads or writes its value, so keys never pass through git, Pulumi's
  state or the machine that deploys.
- **`dd-<stack>/generated`, what the stack makes:** `AUTH_SECRET`, `AUTH_URL`
  and `DATABASE_URL`. Pulumi rewrites it on every `pulumi up`; don't edit it.

The containers get only the keys named in `appSecretKeys`; the frontend gets
only the sign-in ones and `ADDIN_NAME`. To add a key, set its value first, then
add its name to `appSecretKeys` and `pulumi up`: a listed key the secret lacks
stops the containers from starting.

**Editing a value**, in the stack's region in the AWS console:

1. Secrets Manager → `dd-<stack>/app-secrets` → **Retrieve secret value** → **Edit**.
2. Change or add the key in the **Key/value** view, then **Save**.
3. Restart the app, which reads secrets only when it starts: ECS → Clusters →
   the stack's cluster → the service → **Update** → check **Force new
   deployment** → **Update**. No `pulumi up` needed. From a terminal:

```bash
aws ecs update-service --cluster "$(pulumi stack output clusterName)" \
  --service "$(pulumi stack output serviceName)" --force-new-deployment
```

**In an account that has never used Auto Scaling, the first `pulumi up` may fail**
with `Authentication Failure. Launching EC2 instance failed.` AWS creates the
Auto Scaling service role on first use, and the first launch can come before the
role works. AWS retries on its own and the instance starts; run `pulumi up`
again to finish.

**Sign-in** needs an OAuth app: create it once the stack is up, then set its
keys (see Secrets). Register these return addresses in it:

- `<frontendUrl>/api/auth/callback/google` and
  `<frontendUrl>/api/auth/callback/microsoft-entra-id`, for the web app.
- `<apiUrl>/mcp/auth/callback`, for MCP clients (see `DEVELOPMENT.md`).

With Microsoft Entra ID, MCP sign-in also asks for the scope
`api://<client-id>/mcp-access`: give the app registration `api://<client-id>`
as its Application ID URI, and a scope named `mcp-access` under **Expose an
API**.

## HTTPS

CloudFront gives each app an `https://<id>.cloudfront.net` address on AWS's
certificate, so the stack needs no domain. Two of them, because the frontend
and the API both serve paths under `/api`. Nothing is cached.

HTTPS ends at CloudFront. From there, requests reach the load balancer through
CloudFront VPC origins: network interfaces CloudFront places in the private
subnets. The load balancer is internal, with no public address, so the plain
HTTP hop behind CloudFront stays on AWS's network, and nothing on the internet
can reach the load balancer directly. It also answers only requests that carry
the secret header the stack's distributions add.

- **CloudFront drops a request after 60 seconds of silence** from the app (the
  most it allows without a quota increase). Streamed responses are fine; a
  request that waits a long time for its first byte is not.
- **Creating or changing a VPC origin takes up to 15 minutes.** A change that
  replaces the load balancer (such as switching `cloudFront` on an existing
  stack) leaves the site unreachable until CloudFront finishes moving over.
- **VPC origins exist in most commercial regions, not all**, and not in a few
  availability zones. The stack refuses those zones with a message; pick two
  others with `availabilityZones`. Check AWS's "Supported AWS Regions for VPC
  origins" before picking a region.
- **CloudFront doesn't exist in AWS GovCloud.** There, set `cloudFront` to
  `false` and add a domain (see Adapting it).
- **With `cloudFront` set to `false` the stack is plain HTTP**, the load
  balancer moves to the public subnets, open to `allowedCidrs`, and the API won't start: the MCP sign-in refuses an `http://`
  address unless it is `localhost` (`Issuer URL must be HTTPS`). Pointing
  `appEnv.MCP_BASE_URL` at `http://localhost:8000/mcp` lets it start, with MCP
  unusable.

## Tags

Tags are optional. Set them once per stack in `aws:defaultTags`, which the AWS
provider adds to every resource it can tag:

```bash
pulumi config set --path 'aws:defaultTags.tags.CostCenter' my-team
```

The stack repeats them where the provider can't reach: the instance and disk the
Auto Scaling group launches, and the ECS tasks (they copy the service's tags).
To make a tag mandatory, as an account that splits its bill by tag may want,
list its key in `requiredTags`: `pulumi up` then refuses to run without it.

```bash
pulumi config set --plaintext --path 'requiredTags[0]' CostCenter
```

A tag shows up in Cost Explorer only after someone with billing access
activates it as a cost allocation tag.

## Config

Set with `pulumi config set <key> <value>`. Everything has a default.

| Key | Default | What it does |
|---|---|---|
| `instanceType` | `m7g.xlarge` | The one EC2 instance. The architecture follows it (`m7g` arm64, `m7i` x86). |
| `apiWorkers` | `4` | Uvicorn worker processes in the API container (`WORKERS`). |
| `apiMemoryReservationMb` | `4096` | Memory ECS sets aside for the API. A soft limit: the API may use more. |
| `frontendMemoryReservationMb` | `512` | The same for the frontend. |
| `rootVolumeGb` | `60` | The instance's disk, which holds the images. |
| `dbInstanceClass` | `db.t4g.small` | RDS instance size. |
| `dbAllocatedStorageGb` / `dbMaxAllocatedStorageGb` | `20` / `100` | RDS storage, grown automatically up to the max. |
| `dbEngineVersion` | `16` | Postgres major version. |
| `protectData` | `false` | `true` for any real environment: deletion protection and a final snapshot on RDS, EFS backups, Pulumi `protect` on both. |
| `cloudFront` | `true` | HTTPS through CloudFront. `false` leaves the load balancer on plain HTTP (see HTTPS). |
| `allowedCidrs` | `["0.0.0.0/0"]` | Who may reach the load balancer, when `cloudFront` is `false`. |
| `vpcCidr` | `10.40.0.0/16` | The VPC's address range. |
| `availabilityZones` | the region's first two | The subnets' two zones, by name. Set it before the first deploy when a default zone can't host a VPC origin. A running stack's subnets can't move: changing it then fails, and the stack has to be rebuilt. |
| `logRetentionDays` | `30` | CloudWatch log retention. |
| `alarmEmails` | `[]` | Who the alarms email. Set it with `--secret` (see Day to day). Empty: the alarms still show their state in the console. |
| `requiredTags` | `[]` | Tag keys `aws:defaultTags` must carry (see Tags). |
| `appEnv` | `{}` | Extra non-secret environment variables for the API. |
| `appSecretKeys` | `[]` | Names of the keys in the app-keys secret the containers get (see Secrets). |
| `frontendBuildArgs` | `{}` | Extra build arguments for the frontend image, e.g. `NEXT_PUBLIC_POSTHOG_KEY`. |

## Day to day

```bash
pulumi up                       # deploy: rebuilds images, rolls the task if they changed
aws logs tail "$(pulumi stack output logGroupName)" --follow
aws ssm start-session --target <instance id>   # a shell on the instance, no SSH
pulumi destroy                  # remove everything (refused while protectData is true)
```

The stack's CloudWatch dashboard (`pulumi stack output dashboardName`, under
CloudWatch → Dashboards) shows whether the app is up, its traffic and response
times, the instance's CPU and memory, the database and uploads, and the API's
latest error lines. It charts only metrics AWS already collects, about 20 of
them, so it costs nothing beyond itself: an account's first three dashboards of
up to 50 metrics are free, and each one past that costs a few dollars a month.
The error table runs a Logs Insights query each time the dashboard loads, billed
by the log data it scans: a fraction of a cent at this app's volume. Server-error
counts show no line while there are none: AWS records them only when one happens.

The API logs at INFO. For more, set `appEnv.LOG_LEVEL` to `DEBUG` and deploy:
the app's own debug lines and health checks then show too.

A deploy starts the new task beside the old one and switches the load balancer
once it's healthy, so the site stays up. Workflow runs on the old task still
stop: it gets two minutes after SIGTERM. Deploy when no long run is in flight.

Changing `instanceType` replaces the instance: a few minutes of downtime.

The instance runs AWS's latest ECS-optimized image as of its launch. A newer
image doesn't replace it on a deploy; to move to it, replace the instance on
purpose, at a quiet time:

```bash
aws autoscaling start-instance-refresh \
  --auto-scaling-group-name "$(pulumi stack output instanceGroupName)"
```

### Alarms

Eight alarms watch the stack. Each has to hold for a while before it fires, so a
restart or a deploy doesn't set one off:

| Alarm | Fires when |
|---|---|
| `dd-<stack>-api-down`, `dd-<stack>-web-down` | no healthy API (or website) container for 3 minutes; no data counts as down |
| `dd-<stack>-5xx` | 5 or more server errors in 5 minutes, the containers' and the load balancer's together |
| `dd-<stack>-log-errors` | an ERROR, CRITICAL or traceback line in the logs |
| `dd-<stack>-memory` | the containers use more than 85% of the instance's memory for 10 minutes |
| `dd-<stack>-cpu` | the instance's CPU stays above 90% for 15 minutes |
| `dd-<stack>-db-disk` | the database has under 1 GB free (RDS grows its disk before that, up to `dbMaxAllocatedStorageGb`) |
| `dd-<stack>-db-cpu` | the database's CPU stays above 80% for 15 minutes |

The thresholds are constants at the top of `deploy/alarms.py`. Each alarm emails
when it fires and again when it clears, through an SNS topic
(`pulumi stack output alarmTopicArn`). Set who gets them as a secret, so the
addresses are encrypted in the stack's config file and state:

```bash
pulumi config set --secret --path 'alarmEmails[0]' ops@example.com
pulumi config set --secret --path 'alarmEmails[1]' oncall@example.com
pulumi up
```

AWS emails each new address a confirmation link; the alarms reach it once it's
clicked. To check the path end to end, force one alarm and watch it clear
itself at its next check:

```bash
aws cloudwatch set-alarm-state --alarm-name dd-<stack>-cpu \
  --state-value ALARM --state-reason "testing the alarm email"
```

Alarms cost $0.10 a month for each metric they watch (nine here: the 5xx alarm
adds up two), and an account's first ten are free. The error-line count is one
custom metric, about $0.30 a month while errors happen.
Email through SNS is free at this volume.

## Checks

```bash
uv run pytest      # builds the stack against Pulumi's mocks: no AWS, no CLI
uv run mypy .
```

The tests check what is reachable from where (the load balancer is internal,
only CloudFront reaches it, and only with its secret header), that secret values never enter the
task definition, that the app gets its HTTPS addresses, and that IAM ARNs follow
the account's partition (GovCloud's is `aws-us-gov`).

## Deploying from CI

`examples/github-actions-deploy.yml` deploys a stack from GitHub Actions, on
demand. Add a `schedule` or `push` trigger to deploy on your own terms. It needs,
in the AWS account:

1. The state bucket and the stack, set up once as in First deploy, with the
   stack's config file copied to `s3://<state bucket>/stack-config/`.
2. GitHub's OIDC identity provider (`token.actions.githubusercontent.com`,
   audience `sts.amazonaws.com`), so the job signs in without stored AWS keys.
3. A role the job assumes. Its trust policy lets only your repository's
   deploying branch in: the condition
   `token.actions.githubusercontent.com:sub` equals
   `repo:<owner>/<repo>:ref:refs/heads/<branch>`. Its permissions must cover
   everything the stack creates (networking, EC2, ECS, RDS, EFS, IAM roles,
   CloudFront, Secrets Manager, ECR, logs and their metric filters, CloudWatch
   dashboards and alarms, and SNS topics and subscriptions), plus the state
   bucket and the secrets key.

A deploy stops workflow runs in flight (see Day to day), so deploy at quiet
times, or behind a GitHub environment that needs approval.

## Adapting it

Fork the stack's config first: everything in Config, the app's keys and tags
need no code change. The code is small modules (see the table above), meant to
be edited where an account needs more.

### AWS GovCloud

The stack builds every ARN from the account's partition (`aws-us-gov` there),
so IAM works as it is. What GovCloud lacks is CloudFront, so the HTTPS front
has to change:

- Set `cloudFront` to `false`, and `allowedCidrs` to the networks that may
  reach the site.
- Add a domain: an ACM certificate and a `:443` listener on the load balancer
  in `loadbalancer.py` (not built yet), and set `FRONTEND_URL`, `AUTH_URL` and
  `MCP_BASE_URL` from it in `stack.py`. Until then the stack serves plain HTTP,
  where the API won't start (see HTTPS).
- Check that `instanceType` and `dbInstanceClass` exist in the region.
- Use the GovCloud endpoints when you log in to the state bucket and create
  the secrets key: the commands are the same.

### Your own requirements

Security scanners, extra log destinations, a WAF or VPC endpoints are additions
to the modules in `deploy/`. Keep secrets out of the stack's config: put a value
in the app-keys secret and its name in `appSecretKeys`.

## Not included

- **A custom domain.** CloudFront's `*.cloudfront.net` addresses only. A domain
  needs an ACM certificate (in us-east-1 for CloudFront) and aliases on both
  distributions, or the `:443` listener above.
- **Restricting who can reach the site**, since `allowedCidrs` doesn't apply
  behind CloudFront: a WAF rule, or sign-in alone.
- **Instance size.** `m7g.xlarge` (4 vCPU, 16 GB) is a starting guess: size it
  to your heaviest jobs (large PDF and Word conversions).
- **Moving an existing install:** a `pg_dump` restored into RDS, and the uploads
  copied to EFS (AWS DataSync, or `rsync` from a task that mounts both).
- **Tracing** (Langfuse, Prometheus), and alerts anywhere but email: Slack
  through AWS Chatbot, or a pager, subscribe to the alarms' SNS topic.
- **An outside uptime check.** The alarms run inside AWS: one from outside
  (Route 53 health checks, or any uptime service) also catches a CloudFront or
  DNS failure. CloudFront's own metrics live in us-east-1, so alarms on them
  need a provider for that region.
