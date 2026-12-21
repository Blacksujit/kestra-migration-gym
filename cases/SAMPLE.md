# Sample of real blueprints (spec 03, phase A)

Written by `scripts/sample_blueprints.py`. Do not edit by hand.

- Blueprints commit: `f4973437f402c055ce87f81e7d202a14c54b9370`
- Upstream (after #265 and #277) commit: `da4f83501129db3f6e7328c81b95e47b14b4ac24`
- Agent-skills commit for the construct list: `1366d3cda23092cd28c8b2cd7370eba148e65912`
- Migration guide index read: https://kestra.io/docs/migration-guide/v2.0.0/ on 2026-12-21
- Sample: `random.Random(20261221).sample` of 15 over sorted selected paths, when more are selected

## Construct list

| construct | source | section | certain |
|---|---|---|---|
| `ForEach` | agent-skills `skills/upgrading-instances/references/foreach-to-loop.md` | Pattern mapping | yes |
| `ForEachItem` | agent-skills `skills/upgrading-instances/references/foreach-to-loop.md` | ForEachItem | yes |
| `EachSequential` | agent-skills `skills/upgrading-instances/references/foreach-to-loop.md` | Pattern mapping | yes |
| `EachParallel` | agent-skills `skills/upgrading-instances/references/foreach-to-loop.md` | Pattern mapping | yes |
| `taskrun.value` | agent-skills `skills/upgrading-instances/references/foreach-to-loop.md` | Expression mapping | yes |
| `taskrun.iteration` | agent-skills `skills/upgrading-instances/references/foreach-to-loop.md` | Expression mapping | yes |
| `parents[n]` | agent-skills `skills/upgrading-instances/references/foreach-to-loop.md` | Expression mapping | yes |
| `subflowOutputs` | agent-skills `skills/upgrading-instances/references/foreach-to-loop.md` | Pattern mapping | yes |
| `ForEach > AllowFailure` | agent-skills `skills/upgrading-instances/references/foreach-to-loop.md` | Pattern mapping | yes |
| `execution.Count` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Removed types | yes |
| `execution.Resume` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Removed types | yes |
| `trigger.Toggle` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Removed types | yes |
| `log.Fetch` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Removed types | yes |
| `listeners` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Removed types | yes |
| `git.Push` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Removed types | yes |
| `nashorn Eval/FileTransform` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Removed types | yes |
| `jython` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Removed types | yes |
| `runner property` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Removed types | yes |
| `windowAdvance` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Removed types | yes |
| `json()` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Mechanical fixes | yes |
| `json filter` | migration guide index | Flows: json() function and | json filter | yes |
| `read(version=)` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Mechanical fixes | yes |
| `checks condition` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Mechanical fixes | yes |
| `ION read()` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Mechanical fixes (ION binary read()) | no |
| `fs.local.Delete` | agent-skills `skills/upgrading-instances/references/removed-constructs.md` | Mechanical fixes | yes |
| `pluginDefaults` | agent-skills `skills/upgrading-instances/references/plugin-defaults.md` | whole file | yes |
| `trigger conditions` | agent-skills `skills/upgrading-instances/references/trigger-conditions.md` | 1. conditions on any trigger | yes |
| `preconditions` | agent-skills `skills/upgrading-instances/references/trigger-conditions.md` | 2. Flow trigger preconditions | yes |
| `multipleConditions` | agent-skills `skills/upgrading-instances/references/trigger-conditions.md` | 2. Flow trigger multipleConditions | yes |
| `onChildFailure` | migration guide index | Flows: Parallel and Dag onChildFailure | yes |
| `CANCELED state` | migration guide index | Flows: CANCELED state name | yes |
| `http sslOptions` | migration guide index | HTTP task and trigger properties | yes |
| `http basicAuthUser/Password` | migration guide index | HTTP task and trigger properties | yes |
| `http connectTimeout` | migration guide index | HTTP task and trigger properties | no |
| `http readTimeout` | migration guide index | HTTP task and trigger properties | no |
| `http proxy options` | migration guide index | HTTP task and trigger properties | yes |
| `http logLevel` | migration guide index | HTTP task and trigger properties | no |
| `http allowFailed` | migration guide index | HTTP task and trigger properties | no |
| `http removed options` | migration guide index | HTTP task and trigger properties | no |
| `git Sync/PushDashboards` | migration guide index | Governance and plugins | yes |
| `ee.git.Clone` | migration guide index | Governance and plugins | yes |

## Totals

| stage | flows |
|---|---|
| scanned (yaml files under flows/) | 690 |
| use at least one construct | 288 |
| excluded or held: excluded: needs a secret with no recorder stand-in | 232 |
| excluded or held: needs-review: has triggers | 22 |
| excluded or held: needs-review: only uncertain constructs matched | 10 |
| excluded or held: needs-review: plugins outside core, check the test images and the recorder stand-in | 21 |
| excluded (rule 4) | 232 |
| needs-review (not sampled) | 53 |
| selected | 3 |
| sampled | 3 |
| excluded at adaptation (hand judgement, see reason) | 3 |
| cases drafted | 0 |

## Flows that use at least one construct

| path | constructs | outcome | reason | upstream | sampled |
|---|---|---|---|---|---|
| `flows/agent-text-summarizer.yaml` | `pluginDefaults` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.ai.agent.AIAgent, io.kestra.plugin.ai.provider.GoogleGemini | changed | - |
| `flows/ai-add-tasks-deepseek.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request, io.kestra.plugin.deepseek.ChatCompletion | changed | - |
| `flows/ai-blog-post-generator.yaml` | `ION read()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request, io.kestra.plugin.openai.ChatCompletion | unchanged | - |
| `flows/ai-book-summary-perplexity.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.email.MailSend, io.kestra.plugin.perplexity.ChatCompletion | changed | - |
| `flows/ai-daily-digest-email-anthropic.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.anthropic.ChatCompletion, io.kestra.plugin.core.http.Request, io.kestra.plugin.email.MailSend | changed | - |
| `flows/ai-document-data-extraction.yaml` | `json filter`, `ION read()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.postgresql.Queries, io.kestra.plugin.openai.ChatCompletion | changed | - |
| `flows/ai-gdpr-breach-notification.yaml` | `ION read()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ai.provider.MistralAI, io.kestra.plugin.ai.retriever.TavilyWebSearch, io.kestra.plugin.email.MailSend, io.kestra.plugin.hubspot.contacts.Search | changed | - |
| `flows/ai-gdpr-compliance-audit.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ai.provider.MistralAI, io.kestra.plugin.ai.retriever.TavilyWebSearch, io.kestra.plugin.email.MailSend | changed | - |
| `flows/ai-gdpr-dpa-reviewer.yaml` | `ION read()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ai.provider.MistralAI, io.kestra.plugin.ai.retriever.TavilyWebSearch, io.kestra.plugin.googleworkspace.sheets.CreateSpreadsheet, io.kestra.plugin.googleworkspace.sheets.Load | changed | - |
| `flows/ai-gdpr-dpia-assistant.yaml` | `ION read()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ai.provider.MistralAI, io.kestra.plugin.ai.retriever.TavilyWebSearch, io.kestra.plugin.googleworkspace.sheets.CreateSpreadsheet, io.kestra.plugin.googleworkspace.sheets.Load | changed | - |
| `flows/ai-gdpr-privacy-policy-analyzer.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ai.provider.MistralAI, io.kestra.plugin.ai.retriever.TavilyWebSearch | changed | - |
| `flows/ai-github-daily-healthcheck.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ai.agent.AIAgent | changed | - |
| `flows/ai-github-pr-review.yaml` | `json filter` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request, io.kestra.plugin.core.trigger.Webhook, io.kestra.plugin.openai.ChatCompletion | unchanged | - |
| `flows/ai-incident-triage-rag.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ai.provider.GoogleGemini, io.kestra.plugin.core.trigger.Webhook | changed | - |
| `flows/ai-inventory-forecasting.yaml` | `ForEach`, `taskrun.value`, `json filter`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request, io.kestra.plugin.email.MailSend, io.kestra.plugin.jdbc.postgresql.Queries, io.kestra.plugin.openai.ChatCompletion | changed | - |
| `flows/ai-jira-itops-triage.yaml` | `json filter`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ai.provider.GoogleGemini, io.kestra.plugin.core.http.Request, io.kestra.plugin.core.trigger.Webhook | changed | - |
| `flows/ai-model-router.yaml` | `json filter`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.anthropic.ChatCompletion, io.kestra.plugin.gemini.ChatCompletion, io.kestra.plugin.openai.ChatCompletion, io.kestra.plugin.perplexity.ChatCompletion | changed | - |
| `flows/ai-plan-my-day.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ai.agent.AIAgent, io.kestra.plugin.core.trigger.Webhook | changed | - |
| `flows/ai-product-recommender.yaml` | `http allowFailed` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ai.agent.AIAgent | changed | - |
| `flows/ai-rss-news-digest.yaml` | `ForEach`, `taskrun.value`, `json filter` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.email.MailSend, io.kestra.plugin.openai.ChatCompletion | changed | - |
| `flows/ai-servicenow-incident-triage.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ai.provider.GoogleGemini, io.kestra.plugin.core.trigger.Webhook, io.kestra.plugin.servicenow | changed | - |
| `flows/ai-slack-chatbot-with-memory.yaml` | `ION read()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request, io.kestra.plugin.core.trigger.Webhook, io.kestra.plugin.openai.ChatCompletion | unchanged | - |
| `flows/ai-stock-analysis-alerts.yaml` | `ForEach`, `taskrun.value`, `json filter`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.postgresql.Queries, io.kestra.plugin.openai.ChatCompletion | changed | - |
| `flows/ai-summarize-weekly-git-commits.yaml` | `ION read()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.openai.Responses | changed | - |
| `flows/ai-text-to-sql-openai.yaml` | `json filter`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.postgresql.Queries, io.kestra.plugin.openai.ChatCompletion | changed | - |
| `flows/airbyte-cloud-dbt-cloud.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.airbyte.cloud.jobs.Sync, io.kestra.plugin.dbt.cloud.TriggerRun | changed | - |
| `flows/airbyte-cloud-dbt.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.airbyte.cloud.jobs.Sync, io.kestra.plugin.dbt.cli.Build | changed | - |
| `flows/airbyte-sync-parallel-with-dbt.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.airbyte.connections.Sync, io.kestra.plugin.dbt.cli.Build | changed | - |
| `flows/airbyte-sync-parallel.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.airbyte.connections.Sync | changed | - |
| `flows/airflow-trigger-dag.yaml` | `http basicAuthUser/Password` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.airflow.dags.TriggerDagRun | changed | - |
| `flows/algolia-index-sync.yaml` | `ForEach`, `taskrun.value`, `json()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.algolia.Index, io.kestra.plugin.jdbc.postgresql | changed | - |
| `flows/amqp-consumer-dead-letter-queue.yaml` | `json filter`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.amqp, io.kestra.plugin.core.http.Request | changed | - |
| `flows/ansible-config-drift.yaml` | `ForEach`, `taskrun.value` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.ansible.cli.AnsibleCLI | changed | - |
| `flows/ansible-deploy-configuration.yaml` | `ION read()` | needs-review | only uncertain constructs matched: ION read() | changed | - |
| `flows/ansible-render-templated-playbooks.yaml` | `ION read()` | needs-review | only uncertain constructs matched: ION read() | changed | - |
| `flows/ansible-rolling-patch-wave.yaml` | `ForEach`, `taskrun.value` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.ansible.cli.AnsibleCLI | changed | - |
| `flows/apify-cost-quality-guardrail.yaml` | `json filter` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.apify.actor.Run, io.kestra.plugin.apify.dataset.Get, io.kestra.plugin.pagerduty.PagerDutyAlert | unchanged | - |
| `flows/apify-scrape-to-postgres.yaml` | `json filter` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.apify.actor.Run, io.kestra.plugin.apify.dataset.Get, io.kestra.plugin.jdbc.postgresql.CopyIn, io.kestra.plugin.jdbc.postgresql.Query | unchanged | - |
| `flows/apify-web-data-to-rag.yaml` | `json filter` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ai.rag.IngestDocument, io.kestra.plugin.ai.retriever.EmbeddingStoreRetriever, io.kestra.plugin.apify.actor.Run, io.kestra.plugin.apify.dataset.Get | unchanged | - |
| `flows/argocd-app-management.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.argocd.apps.Status, io.kestra.plugin.argocd.apps.Sync, io.kestra.plugin.kubernetes.kubectl.Apply | changed | - |
| `flows/argocd-event-driven-sync.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.argocd.apps.Status, io.kestra.plugin.argocd.apps.Sync, io.kestra.plugin.core.trigger.Webhook | changed | - |
| `flows/argocd-single-tenant-wave-rollout.yaml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.argocd.apps.Status, io.kestra.plugin.argocd.apps.Sync | changed | - |
| `flows/asset-cleanup-license-vms.yaml` | `preconditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.trigger.Webhook | changed | - |
| `flows/asset-fleet-security-audit.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.trigger.Webhook | changed | - |
| `flows/asset-provision-servers.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.trigger.Webhook | changed | - |
| `flows/asset-upgrade-servers.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ai.agent.AIAgent, io.kestra.plugin.core.trigger.Webhook | changed | - |
| `flows/auto-resubmit-failed-executions.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/aws-emr-serverless-spark.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.cloudwatch.Query, io.kestra.plugin.aws.emr.StartServerlessJobRun | changed | - |
| `flows/aws-glue-athena-dynamodb.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.athena.Query, io.kestra.plugin.aws.dynamodb.PutItem, io.kestra.plugin.aws.glue.StartJobRun | changed | - |
| `flows/aws-s3-fanout.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.lambda.Invoke, io.kestra.plugin.aws.s3.Trigger, io.kestra.plugin.aws.sns.Publish | changed | - |
| `flows/azure-blob-backup-retention-cutover.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.azure.storage.blob.Copy, io.kestra.plugin.azure.storage.blob.DeleteList, io.kestra.plugin.azure.storage.blob.List | changed | - |
| `flows/azure-blob-to-bigquery.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.azure.storage.blob.Trigger, io.kestra.plugin.dbt.cloud.TriggerRun, io.kestra.plugin.gcp.bigquery.Load | changed | - |
| `flows/azure-function-deploy-from-git.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.azure, io.kestra.plugin.core.http.Request | changed | - |
| `flows/beam-flink-portable-pipeline.yaml` | `preconditions`, `http readTimeout` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.beam.RunPipeline | changed | - |
| `flows/beam-python-yaml-transform.yaml` | `http readTimeout` | needs-review | only uncertain constructs matched: http readTimeout | changed | - |
| `flows/beam-wordcount-direct.yaml` | `http readTimeout` | needs-review | only uncertain constructs matched: http readTimeout | changed | - |
| `flows/bigquery-incremental-partitions.yaml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.gcp.bigquery, io.kestra.plugin.gcp.bigquery.LoadFromGcs | changed | - |
| `flows/bigquery-pubsub-streaming-insert.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.gcp.bigquery, io.kestra.plugin.gcp.bigquery.Load, io.kestra.plugin.gcp.pubsub.Trigger | changed | - |
| `flows/bulk-approve-paused-executions.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request | changed | - |
| `flows/ci-cd-github-webhook.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.trigger.Webhook, io.kestra.plugin.scripts.python.Script | changed | - |
| `flows/cis-compliance-scan-remediation.yaml` | `preconditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.trigger.Webhook | changed | - |
| `flows/clickhouse-event-ingestion-ttl-rollup.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.clickhouse | changed | - |
| `flows/cloudflare-cache-purge-on-deploy.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.cloudflare.cache.Purge, io.kestra.plugin.core.trigger.Webhook | changed | - |
| `flows/cloudflare-canary-deploy.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.cloudflare.cache.Purge, io.kestra.plugin.cloudflare.dns.records.Upsert, io.kestra.plugin.cloudflare.waf.accessrules.Create, io.kestra.plugin.cloudflare.waf.accessrules.Delete | changed | - |
| `flows/cloudflare-dns-from-terraform.yaml` | `ION read()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.cloudflare.cache.Purge, io.kestra.plugin.cloudflare.dns.records.Upsert | changed | - |
| `flows/cloudflare-multizone-dns-from-git.yaml` | `ForEach`, `taskrun.value`, `ION read()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.cloudflare.dns.records.Batch, io.kestra.plugin.cloudflare.zones.List | changed | - |
| `flows/copy-flows-to-new-tenant.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Download, io.kestra.plugin.core.http.Request | changed | - |
| `flows/create-github-issue-on-failure.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.github.issues.Create | changed | - |
| `flows/create-hubspot-ticket-on-failure.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.hubspot.tickets.Create | changed | - |
| `flows/create-jira-ticket-on-failure.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jira.issues.Create | changed | - |
| `flows/create-linear-issue-on-failure.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.linear.issues.Create | changed | - |
| `flows/create-pagerduty-alert-on-failure.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.pagerduty.PagerDutyExecution | changed | - |
| `flows/create-vm-gcp-terraform.yaml` | `json()`, `ION read()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.terraform.cli.TerraformCLI | unchanged | - |
| `flows/create-zendesk-ticket-on-failure.yaml` | `trigger conditions` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.zendesk.tickets.Create | changed | - |
| `flows/data-pipeline-assets.yml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.duckdb | changed | - |
| `flows/datahub-multi-source-catalog-sync.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.datahub.Ingestion | changed | - |
| `flows/dataproc-gcs-to-bigquery-lakehouse.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.gcp, io.kestra.plugin.gcp.bigquery.LoadFromGcs, io.kestra.plugin.gcp.dataproc.batches.PySparkSubmit, io.kestra.plugin.microsoft365.teams.TeamsIncomingWebhook | changed | - |
| `flows/dataproc-readiness-gated-pyspark.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.gcp, io.kestra.plugin.gcp.bigquery.Query, io.kestra.plugin.gcp.dataproc.batches.PySparkSubmit | changed | - |
| `flows/dataproc-serverless-spark-batch.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.gcp, io.kestra.plugin.gcp.dataproc.batches.SparkSubmit | changed | - |
| `flows/dbt-cloud-approval-gate.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.trigger.Webhook, io.kestra.plugin.dbt.cloud.TriggerRun | changed | - |
| `flows/dbt-cloud-chained-jobs.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.dbt.cloud.TriggerRun | changed | - |
| `flows/digitalocean-dns-blue-green-cutover.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.digitalocean.domain.record.Create, io.kestra.plugin.digitalocean.domain.record.Delete, io.kestra.plugin.digitalocean.domain.record.Get, io.kestra.plugin.digitalocean.domain.record.List | changed | - |
| `flows/digitalocean-droplet-snapshot-backup.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.digitalocean.droplet.Action, io.kestra.plugin.digitalocean.droplet.List | changed | - |
| `flows/discord-alert.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/dlt-duckdb-analytics-chain.yaml` | `json()` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.dlt.CLI, io.kestra.plugin.jdbc.duckdb.Query | unchanged | - |
| `flows/dlt-elt-chess-api-to-duckdb.yaml` | `json()` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.scripts.python.Script, io.kestra.plugin.scripts.runner.docker.Docker | unchanged | - |
| `flows/dlt-json-to-duckdb.yaml` | `json()` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.scripts.python.Script, io.kestra.plugin.scripts.runner.docker.Docker | unchanged | - |
| `flows/dlt-rest-api-to-duckdb.yaml` | `json()` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.dlt.Run | unchanged | - |
| `flows/dlt-schema-contract-guard.yaml` | `json()` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.dlt.Run | unchanged | - |
| `flows/documentdb-api-ingest.yaml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.documentdb | changed | - |
| `flows/documentdb-read-transform-report.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.documentdb | changed | - |
| `flows/documentdb-upsert-sync.yaml` | `pluginDefaults`, `http allowFailed` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.documentdb | changed | - |
| `flows/dremio-sql-python.yaml` | `ION read()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.dremio.Query | unchanged | - |
| `flows/dropbox-backup-to-s3.yaml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.s3, io.kestra.plugin.dropbox | changed | - |
| `flows/dropbox-hr-resume-intake.yaml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.dropbox | changed | - |
| `flows/dropbox-report-distribution.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.dropbox | changed | - |
| `flows/every-monday.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/extract-load-mysql.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.mysql.Query | changed | - |
| `flows/fabric-onelake-upload.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.postgresql.CopyOut, io.kestra.plugin.microsoft.fabric.onelake.Upload | changed | - |
| `flows/failure-alert-discord.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/failure-alert-email.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.email.MailSend | changed | - |
| `flows/failure-alert-gmail.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.email.MailSend | changed | - |
| `flows/failure-alert-googlechat.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.googleworkspace.chat.GoogleChatExecution | changed | - |
| `flows/failure-alert-sentry-1.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.sentry.SentryExecution | changed | - |
| `flows/failure-alert-sentry.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.sentry.SentryExecution | changed | - |
| `flows/failure-alert-slack.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/failure-alert-teams.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.microsoft365.teams.TeamsExecution | changed | - |
| `flows/failure-alert-twilio.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.twilio.notify.TwilioExecution | changed | - |
| `flows/failure-alert-zenduty.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.zenduty.ZendutyExecution | changed | - |
| `flows/fivetran-dbt-cloud.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.dbt.cloud.TriggerRun, io.kestra.plugin.fivetran.connectors.Sync | changed | - |
| `flows/fivetran-sync-parallel-dbt-core.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.dbt.cli.Build, io.kestra.plugin.fivetran.connectors.Sync | changed | - |
| `flows/flaky-system-health-check.yaml` | `http allowFailed` | needs-review | only uncertain constructs matched: http allowFailed | unchanged | - |
| `flows/flow-condition-executionflow.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/flow-condition-executionlabels.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.email.MailExecution | changed | - |
| `flows/flow-condition-executionnamespace.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/flow-condition-executionstatus.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/flow-condition-hasretryattempt.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/flow-condition-not.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/flow-downstream.yaml` | `windowAdvance`, `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/gcp-create-vm-approval-gate.yaml` | `ION read()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.terraform.cli.TerraformCLI | changed | - |
| `flows/gcp-deploy-ad-domain-controller.yaml` | `ION read()` | excluded | needs a secret with no recorder stand-in: ?, io.kestra.plugin.ansible.cli.AnsibleCLI, io.kestra.plugin.gcp.cli.GCloudCLI, io.kestra.plugin.terraform.cli.TerraformCLI | unchanged | - |
| `flows/gcp-provision-vm-ad-dns.yaml` | `ION read()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ansible.cli.AnsibleCLI, io.kestra.plugin.terraform.cli.TerraformCLI | unchanged | - |
| `flows/gcs-download-transform-load.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.gcp, io.kestra.plugin.gcp.bigquery.Load, io.kestra.plugin.gcp.gcs.Download | changed | - |
| `flows/gcs-object-arrival-load-to-bigquery.yaml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.gcp, io.kestra.plugin.gcp.bigquery.Load, io.kestra.plugin.gcp.gcs.Trigger | changed | - |
| `flows/gemini-batch-review-moderation.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.gemini.StructuredOutputCompletion | changed | - |
| `flows/generate-seo-summary.yaml` | `ION read()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.openai.ChatCompletion | unchanged | - |
| `flows/get-all-namespaces.yaml` | `json()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request | changed | - |
| `flows/git-flows-files-kv-sync-from-gitlab.yaml` | `ForEach`, `taskrun.value`, `json()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request, io.kestra.plugin.git.SyncFlows, io.kestra.plugin.git.SyncNamespaceFiles | changed | - |
| `flows/git-flows-files-kv-sync-to-gitlab.yaml` | `ForEach`, `taskrun.value`, `parents[n]`, `json()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request, io.kestra.plugin.git.PushFlows, io.kestra.plugin.git.PushNamespaceFiles | changed | - |
| `flows/github-cross-repo-dispatch.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.github.actions.RunWorkflow, io.kestra.plugin.github.repositories.Search | changed | - |
| `flows/github-search.yaml` | `ION read()` | needs-review | only uncertain constructs matched: ION read() | unchanged | - |
| `flows/gitlab-triage-stale-issues.yml` | `json filter`, `ION read()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.gitlab.issues.Create, io.kestra.plugin.gitlab.issues.Search | unchanged | - |
| `flows/google-sheet-airtable-sync.yaml` | `json filter` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.airtable.records.Create, io.kestra.plugin.googleworkspace.sheets.SheetModifiedTrigger | unchanged | - |
| `flows/google-sheets-to-mailchimp-sync.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request | changed | - |
| `flows/hackernews-etl-to-postgres.yaml` | `ForEach`, `taskrun.value`, `json filter` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.openai.ChatCompletion, io.kestra.plugin.scripts.python.Script | changed | - |
| `flows/hex-parameterized-regional-reports.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.hex.projects.Run | changed | - |
| `flows/hightouch-airbyte-dbt-activation.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.airbyte.connections.Sync, io.kestra.plugin.hightouch.Sync | changed | - |
| `flows/hightouch-dbt-test-gate.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.hightouch.Sync, io.kestra.plugin.pagerduty.PagerDutyAlert | changed | - |
| `flows/hubspot-postgres-sync.yml` | `ForEach`, `taskrun.value`, `json()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.hubspot.contacts.Create, io.kestra.plugin.jdbc.postgresql | changed | - |
| `flows/huggingface_message_classification.yaml` | `json()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.huggingface.Inference, io.kestra.plugin.jdbc.postgresql | changed | - |
| `flows/incident-response-jira-slack.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.postgresql.Queries, io.kestra.plugin.jira.issues.Create | changed | - |
| `flows/influxdb-load-query-data.yaml` | `json()` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.influxdb.Load, io.kestra.plugin.jdbc.duckdb.Queries, io.kestra.plugin.serdes.csv.CsvToIon | unchanged | - |
| `flows/infrastructure-assets.yml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws | changed | - |
| `flows/infrastructure-automation.yaml` | `ION read()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.docker.Build | unchanged | - |
| `flows/jenkins-event-driven-job.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request, io.kestra.plugin.core.trigger.Webhook, io.kestra.plugin.jenkins.JobBuild | changed | - |
| `flows/json-from-api-to-mongodb.yaml` | `json()` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.mongodb.Load, io.kestra.plugin.scripts.python.Script, io.kestra.plugin.scripts.runner.docker.Docker | unchanged | - |
| `flows/jsonata-webhook-payload-reshape.yaml` | `json filter` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request, io.kestra.plugin.core.trigger.Webhook | unchanged | - |
| `flows/k8-pod-lifecycle.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.kubernetes | changed | - |
| `flows/k8s-ai-incident-monitor.yaml` | `ION read()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ai.completion.ChatCompletion, io.kestra.plugin.kubernetes.kubectl.Get | changed | - |
| `flows/k8s-deployment-restart-remediation.yaml` | `pluginDefaults`, `http logLevel` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.trigger.Webhook, io.kestra.plugin.kubernetes | changed | - |
| `flows/k8s-namespace-logs-and-events.yaml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.kubernetes.kubectl.Get, io.kestra.plugin.scripts.shell.Commands | changed | - |
| `flows/klaviyo-campaign-performance-report.yaml` | `pluginDefaults`, `http readTimeout` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request, io.kestra.plugin.klaviyo | changed | - |
| `flows/klaviyo-recipient-estimation-alert.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.klaviyo | changed | - |
| `flows/klaviyo-send-job-monitoring.yaml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.klaviyo | changed | - |
| `flows/kubernetes-gpu-pod-artifact.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.kubernetes.core.PodCreate | changed | - |
| `flows/kubernetes-multicluster-apply.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.kubernetes.kubectl.Apply, io.kestra.plugin.kubernetes.kubectl.Get | changed | - |
| `flows/kubernetes-vault-rotation-restart.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request, io.kestra.plugin.kubernetes.kubectl.Get, io.kestra.plugin.kubernetes.kubectl.Patch, io.kestra.plugin.kubernetes.kubectl.Restart | changed | - |
| `flows/kvm-provision-vm.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: ? | changed | - |
| `flows/kvm-scheduled-maintenance-window.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: ?, io.kestra.plugin.email.MailSend | changed | - |
| `flows/kvm-self-healing-monitor.yaml` | `pluginDefaults`, `trigger conditions` | excluded | needs a secret with no recorder stand-in: ? | changed | - |
| `flows/ldap-employee-offboarding-deprovision.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.trigger.Webhook, io.kestra.plugin.ldap.Modify, io.kestra.plugin.ldap.Search | changed | - |
| `flows/line-critical-flow-alert.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.line.LineExecution | changed | - |
| `flows/line-failure-alert.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.line.LineExecution | changed | - |
| `flows/line-sla-duration-alert.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.line.LineExecution | changed | - |
| `flows/linkedin-comment-reactor.yaml` | `json filter` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.linkedin.CommentTrigger | changed | - |
| `flows/liquibase-nightly-schema-drift.yaml` | `ION read()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.liquibase.Diff | unchanged | - |
| `flows/local-fs-archive-processed-outputs.yaml` | `ForEach`, `taskrun.value`, `fs.local.Delete` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.fs.local.Delete, io.kestra.plugin.fs.local.Move, io.kestra.plugin.fs.local.Trigger | changed | - |
| `flows/mariadb-wordpress-housekeeping-cleanup.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.mariadb.Queries, io.kestra.plugin.jdbc.mariadb.Query | changed | - |
| `flows/meilisearch-zero-result-queries-review.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.meilisearch.Search | changed | - |
| `flows/microservices-and-apis.yaml` | `http allowFailed` | needs-review | only uncertain constructs matched: http allowFailed | changed | - |
| `flows/minio-bucket-retention-cleanup.yaml` | `ForEach`, `taskrun.value`, `json filter`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.minio | changed | - |
| `flows/miro-kickoff-pack-fanout.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.miro.boards.Copy | changed | - |
| `flows/miro-stale-board-cleanup.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.miro.boards.Delete, io.kestra.plugin.miro.boards.List | changed | - |
| `flows/monday-board-lifecycle-governance.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.monday.boards.Query | changed | - |
| `flows/monday-stale-item-sweep.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.monday.items.Move, io.kestra.plugin.monday.items.Query | changed | - |
| `flows/namespace-failure-alert-slack.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/nats-pipeline-completion-fanout.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.postgresql.Query, io.kestra.plugin.nats | changed | - |
| `flows/netbox-ansible-by-role-site.yaml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ee.netbox.device.List | changed | - |
| `flows/netbox-drift-reconciliation.yaml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ee.netbox.device.Create, io.kestra.plugin.ee.netbox.device.List, io.kestra.plugin.github.issues.Create | changed | - |
| `flows/netbox-vm-provision-register.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.trigger.Webhook, io.kestra.plugin.ee.netbox.contactassignment.Create, io.kestra.plugin.ee.netbox.device.Create, io.kestra.plugin.ee.netbox.ipam.AssignIpAddress, io.kestra.plugin.proxmox.vm.Create | changed | - |
| `flows/nutanix-inventory-chargeback.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ee.nutanix.ahv.ListVms, io.kestra.plugin.googleworkspace.sheets.Load | changed | - |
| `flows/nutanix-safe-patching-workflow.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ee.nutanix, io.kestra.plugin.ee.nutanix.ahv.CreateVm | changed | - |
| `flows/nutanix-vmware-ahv-migration.yaml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ee.nutanix.ahv.StartVm, io.kestra.plugin.microsoft365.teams.TeamsIncomingWebhook | changed | - |
| `flows/odoo-create-leads-from-webhook.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.trigger.Webhook, io.kestra.plugin.odoo.Query | changed | - |
| `flows/odoo-daily-sales-digest.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.odoo.Query | changed | - |
| `flows/odoo-export-invoices-to-warehouse.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.s3.Upload, io.kestra.plugin.odoo.Query | changed | - |
| `flows/ollama-model-warmup.yaml` | `ForEach`, `taskrun.value` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.ollama.cli.OllamaCLI | changed | - |
| `flows/opa-compliance-audit.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.cli.AwsCLI, io.kestra.plugin.ee.opa.policy.Evaluate, io.kestra.plugin.kubernetes.kubectl.Get | changed | - |
| `flows/opa-policy-lifecycle.yaml` | `ION read()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ee.opa.policy.Upload, io.kestra.plugin.googleworkspace.chat.GoogleChatIncomingWebhook | changed | - |
| `flows/opsgenie-notify-on-failure.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.opsgenie.OpsgenieExecution | changed | - |
| `flows/oracle-extract-load-batch.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.oracle | changed | - |
| `flows/oracle-incremental-sync-trigger.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.oracle, io.kestra.plugin.jdbc.oracle.Trigger | changed | - |
| `flows/oracle-report-to-email.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.email.MailSend, io.kestra.plugin.jdbc.oracle | changed | - |
| `flows/parallel-files.yaml` | `ForEach`, `taskrun.value` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.scripts.shell.Commands | changed | - |
| `flows/parallel-python.yaml` | `ForEach`, `taskrun.value` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.scripts.python.Commands, io.kestra.plugin.scripts.runner.docker.Docker | changed | - |
| `flows/parallel-subflows.yaml` | `pluginDefaults` | excluded-at-adaptation | cannot adapt: runs Subflow tasks for flow1, flow2 and flow3, which do not exist in the gym; creating them is not an allowed adaptation, and the recorder sees no effect | changed | yes |
| `flows/patch-orchestration-uat-prod.yaml` | `json filter` | excluded-at-adaptation | cannot adapt: runs two Subflow tasks for ssh-patch-vm-approval-rollback, which is not in the gym, and its logic depends on that child's outputs | changed | yes |
| `flows/pipedrive-stale-deal-alert.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.pipedrive.deals.List | changed | - |
| `flows/postgres-s3-python-script.yaml` | `json()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.s3.Upload, io.kestra.plugin.scripts.python.Script | unchanged | - |
| `flows/postgres-to-pandas-dataframes.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.postgresql.CopyOut | changed | - |
| `flows/postgres-trigger-databricks-data-quality.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.s3.Upload, io.kestra.plugin.databricks, io.kestra.plugin.databricks.sql.Query, io.kestra.plugin.jdbc.postgresql.Trigger | changed | - |
| `flows/powerbi-multi-dataset-refresh.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.powerbi.RefreshGroupDataset | changed | - |
| `flows/produce-to-rabbitmq.yaml` | `ION read()` | needs-review | only uncertain constructs matched: ION read() | changed | - |
| `flows/product-order-approval-hitl.yaml` | `http allowFailed` | needs-review | only uncertain constructs matched: http allowFailed | unchanged | - |
| `flows/prometheus-k8s-cpu-spike-alerts.yaml` | `json filter` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request | unchanged | - |
| `flows/proxmox-backup-restore-drill.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.proxmox.backup.List, io.kestra.plugin.proxmox.backup.Restore, io.kestra.plugin.proxmox.vm.Delete | changed | - |
| `flows/proxmox-node-drain.yaml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.proxmox.cluster.ListResources, io.kestra.plugin.proxmox.vm.Migrate | changed | - |
| `flows/proxmox-safe-patching.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.proxmox.snapshot.Create, io.kestra.plugin.proxmox.snapshot.Rollback, io.kestra.plugin.scripts.shell.Commands | changed | - |
| `flows/pubsub-publish-pipeline-events.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.email.MailSend, io.kestra.plugin.gcp, io.kestra.plugin.gcp.bigquery.Query | changed | - |
| `flows/pubsub-realtime-to-postgres.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.gcp, io.kestra.plugin.jdbc.postgresql.Query, io.kestra.plugin.microsoft365.teams.TeamsIncomingWebhook | changed | - |
| `flows/pulsar-realtime-trigger.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.mysql.Query | changed | - |
| `flows/purge-disk-space-interactively.yaml` | `pluginDefaults` | excluded-at-adaptation | cannot adapt: PurgeLogs and PurgeExecutions act on the server's own data, make no external call to replace with a recorder request (gate 2 needs one recorded effect), and would delete the gym's own run records | changed | yes |
| `flows/python-csv-each-parallel.yaml` | `ForEach`, `taskrun.value` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.scripts.python.Script, io.kestra.plugin.scripts.runner.docker.Docker | changed | - |
| `flows/python-partitions-metrics.yaml` | `ForEach`, `taskrun.value` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.scripts.python.Script, io.kestra.plugin.scripts.runner.docker.Docker | changed | - |
| `flows/query-clickhouse.yaml` | `pluginDefaults` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.jdbc.clickhouse.Query | changed | - |
| `flows/redis-set-parallel.yaml` | `ForEach`, `taskrun.value`, `json()` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.redis.string.Set | changed | - |
| `flows/rss-to-mastodon-feed.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request | changed | - |
| `flows/s3-dataset-assets.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws | changed | - |
| `flows/s3-map-over-objects.yaml` | `ForEach`, `taskrun.value`, `json()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.s3.List | changed | - |
| `flows/s3-parallel-uploads.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.s3.Upload | changed | - |
| `flows/s3-trigger-postgres-dbt.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.s3.Trigger, io.kestra.plugin.dbt.cli.Run, io.kestra.plugin.jdbc.postgresql.Batch | changed | - |
| `flows/s3-trigger-python.yaml` | `ION read()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.s3.Trigger | unchanged | - |
| `flows/s3-trigger.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.s3.Trigger | changed | - |
| `flows/salesforce-postgres-sync.yml` | `ForEach`, `taskrun.value`, `json()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ee.salesforce.Create | changed | - |
| `flows/sap-hana-multi-statement-etl.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.hana | changed | - |
| `flows/sap-hana-query-to-s3.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.s3.Upload, io.kestra.plugin.jdbc.hana | changed | - |
| `flows/schedule-condition-datetimebetween.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/schedule-condition-dayweek.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/schedule-condition-dayweekinmonth.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/schedule-condition-not.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/schedule-condition-or.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/schedule-condition-publicholiday.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/schedule-condition-timebetween.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/schedule-condition-weekend.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/scheduled-api-to-postgres-etl.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.postgresql | changed | - |
| `flows/sendgrid-notify-on-failure.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.twilio.sendgrid.SendGridMailExecution | changed | - |
| `flows/service-now-custom-table.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.servicenow.Get, io.kestra.plugin.servicenow.Post, io.kestra.plugin.servicenow.Update | changed | - |
| `flows/servicenow-change-request-runbook.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.trigger.Webhook, io.kestra.plugin.servicenow.Update | changed | - |
| `flows/servicenow-cmdb-patch-wave.yaml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.trigger.Webhook, io.kestra.plugin.servicenow.Get, io.kestra.plugin.servicenow.Update | changed | - |
| `flows/servicenow-incident-on-failure.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.servicenow.Get, io.kestra.plugin.servicenow.Post | changed | - |
| `flows/servicenow-incident-triage-scan.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request | changed | - |
| `flows/servicenow-webhook-powershell-healthcheck.yaml` | `json filter` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.trigger.Webhook, io.kestra.plugin.servicenow.Post | changed | - |
| `flows/sifflet-rule-pack-fanout.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.sifflet.RunRule | changed | - |
| `flows/sla-breach-root-cause-analysis.yaml` | `preconditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/slack-failure-alert.yaml` | `trigger conditions` | needs-review | has triggers: probe starts executions by hand, triggers never fire there | changed | - |
| `flows/snowflake-incremental-merge-upsert.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.snowflake | changed | - |
| `flows/snowflake-query-trigger.yaml` | `ForEach`, `taskrun.value`, `json()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.snowflake.Query, io.kestra.plugin.jdbc.snowflake.Trigger | changed | - |
| `flows/snowflake-trigger-postgres-dbt.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.dbt.cli.Run, io.kestra.plugin.jdbc.postgresql.Batch, io.kestra.plugin.jdbc.snowflake.Trigger | changed | - |
| `flows/snowflake.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.snowflake.Query, io.kestra.plugin.jdbc.snowflake.Upload | changed | - |
| `flows/sql-server-event-driven-queue-processor.yaml` | `ForEach`, `taskrun.value`, `json()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.sqlserver.Trigger | changed | - |
| `flows/sql-server-incremental-batch-sync.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.sqlserver.Batch, io.kestra.plugin.jdbc.sqlserver.Query | changed | - |
| `flows/sql-server-scheduled-report-export.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.email.MailSend, io.kestra.plugin.jdbc.sqlserver | changed | - |
| `flows/sql-server-transactional-merge-upsert.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.sqlserver.Queries, io.kestra.plugin.jdbc.sqlserver.Query | changed | - |
| `flows/squadcast-heartbeat-silence-pager.yaml` | `http allowFailed` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.squadcast.SquadcastIncomingWebhook | changed | - |
| `flows/ssh-disk-cleanup-maintenance.yaml` | `json filter`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.fs.ssh | changed | - |
| `flows/ssl-certificate-expiry-monitor.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.email.MailSend | changed | - |
| `flows/stripe-to-crm-sync.yaml` | `json filter` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request, io.kestra.plugin.scripts.python.Script | unchanged | - |
| `flows/surreal-db-slack.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.surrealdb.Query | changed | - |
| `flows/surreal-db.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.surrealdb.Query | changed | - |
| `flows/telegram-notify-on-failure.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.telegram.TelegramExecution | changed | - |
| `flows/temporal-batch-launcher.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.temporal.workflow.Trigger | changed | - |
| `flows/temporal-signal-broadcast.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.temporal.workflow.Signal | changed | - |
| `flows/tencent-qq-approval-notification.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.tencent.qq | changed | - |
| `flows/tencent-qq-failure-alert.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.tencent.qq.QQExecution | changed | - |
| `flows/tencent-qq-pipeline-digest.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.kestra, io.kestra.plugin.tencent.qq | changed | - |
| `flows/terraform-ansible-argocd-chain.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.argocd.apps.Status, io.kestra.plugin.argocd.apps.Sync, io.kestra.plugin.terraform.cli.TerraformCLI | changed | - |
| `flows/terragrunt-output-inventory.yaml` | `ION read()` | needs-review | only uncertain constructs matched: ION read() | unchanged | - |
| `flows/todoist-overdue-escalation.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.todoist.ListTasks, io.kestra.plugin.todoist.UpdateTask | changed | - |
| `flows/todoist-recurring-ops-checklist.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.todoist.CreateTask | changed | - |
| `flows/todoist-task-hygiene-sweeper.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.todoist.DeleteTask, io.kestra.plugin.todoist.ListTasks | changed | - |
| `flows/trello-new-card-router.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.trello.cards.Comment, io.kestra.plugin.trello.cards.Trigger | changed | - |
| `flows/trello-release-checklist-builder.yaml` | `ForEach`, `taskrun.value` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.trello.cards.Create | changed | - |
| `flows/vcenter-build-deploy-images.yaml` | `ForEach`, `taskrun.value` | needs-review | plugins outside core, check the test images and the recorder stand-in: io.kestra.plugin.docker.Build, io.kestra.plugin.git.Clone, io.kestra.plugin.scripts.powershell.Commands | changed | - |
| `flows/vertex-ai-batch-row-enrichment.yaml` | `ForEach`, `taskrun.value`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.email.MailSend, io.kestra.plugin.gcp, io.kestra.plugin.gcp.bigquery.Query | changed | - |
| `flows/vertex-ai-event-classification-guardrail.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.gcp, io.kestra.plugin.gcp.bigquery.Query | changed | - |
| `flows/vertica-load-csv-analytics.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.vertica | changed | - |
| `flows/vertica-scheduled-rollup-to-s3.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.aws.s3, io.kestra.plugin.aws.s3.Upload, io.kestra.plugin.jdbc.vertica | changed | - |
| `flows/vertica-trigger-on-new-rows.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.vertica, io.kestra.plugin.jdbc.vertica.Trigger | changed | - |
| `flows/vm-event-based-cleanup.yaml` | `ForEach`, `taskrun.value`, `json()` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request, io.kestra.plugin.ee.vmware.vcenter.Trigger | changed | - |
| `flows/vmware-provision-configure-register.yaml` | `ION read()`, `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ansible.cli.AnsibleCLI, io.kestra.plugin.ee.vmware, io.kestra.plugin.servicenow.Post | changed | - |
| `flows/vmware-safe-patching.yaml` | `pluginDefaults`, `http connectTimeout`, `http readTimeout` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.ee.vmware | changed | - |
| `flows/website-monitoring-with-alerts.yaml` | `ForEach`, `taskrun.value`, `http connectTimeout`, `http readTimeout`, `http allowFailed` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.email.MailSend | changed | - |
| `flows/weekly-confluence-recap.yaml` | `ForEach`, `taskrun.value`, `taskrun.iteration`, `json()`, `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.confluence.pages.Update, io.kestra.plugin.core.http.Request, io.kestra.plugin.googleworkspace.calendar.ListEvents | changed | - |
| `flows/weekly-notion-recap.yaml` | `ForEach`, `taskrun.value`, `taskrun.iteration`, `json()`, `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.core.http.Request, io.kestra.plugin.googleworkspace.calendar.ListEvents, io.kestra.plugin.notion.page.Update | changed | - |
| `flows/whatsapp-notify-on-failure.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.meta.whatsapp.WhatsAppExecution | changed | - |
| `flows/zenduty-failure-alert.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.zenduty.ZendutyExecution | changed | - |
| `flows/zulip-data-pipeline-digest.yaml` | `pluginDefaults` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.jdbc.postgresql, io.kestra.plugin.zulip.ZulipIncomingWebhook | changed | - |
| `flows/zulip-failure-alert.yaml` | `trigger conditions` | excluded | needs a secret with no recorder stand-in: io.kestra.plugin.zulip.ZulipExecution | changed | - |
