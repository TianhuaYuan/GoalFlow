# Cortex Runtime Architecture

Cortex is not a “manager agent delegates to specialist agents” product. Its
primary runtime is an event-driven learning loop:

```mermaid
flowchart LR
  A[Learning action] --> B[Learning event]
  B --> C[Evidence ledger]
  C --> D[State estimator]
  D --> E[Policy engine]
  E --> F[Intervention]
  F --> G[Task / review / coaching response]
  G --> B
```

## What is different

| Concern | Cortex | Traditional multi-agent supervisor |
| --- | --- | --- |
| Unit of coordination | Durable learning event | One user request |
| Shared memory | Evidence ledger with provenance | Prompt context / handoff summary |
| Agent role | On-demand capability, such as grading or planning | Persistent worker persona |
| Decision point | Policy consumes estimated learner state | Supervisor chooses next worker |
| Reliability | Idempotent event and action records | Retry the orchestration run |
| Evaluation | Intervention outcome and evidence coverage | Per-agent response quality |

The existing LangGraph workflow remains an execution adapter for high-latency
capabilities such as plan generation. It is no longer the product's source of
truth. `learning_events` records facts and `learning_evidence` records the
evidence that can justify a state update or an intervention.

## Final product modules

The product runtime is split into five application modules:

- `LearningRuntime`: records evidence, projects learning state and proposes interventions.
- `AssessmentRuntime`: owns question presentation, answer submission and grading evidence.
- `InterviewRuntime`: chooses follow-up questions from job requirements and learner evidence.
- `CapabilityRuntime`: persists jobs, retries, leases, invocations and resumable job events.
- `ContentRuntime`: owns material upload, parsing, indexing, deletion and reconciliation.

Existing workers remain adapters behind `CapabilityRuntime`. They cannot receive
SQLAlchemy sessions or write domain tables. The runtime accepts only structured
`CapabilityResult`; state changes happen in a domain transaction.

## Deployment modes

- `desktop`: SQLite/WAL, local files, local vector index, automatic Local Owner,
  loopback-only access.
- `web_private`: authenticated User/Workspace/Membership scope, PostgreSQL
  recommended, owner-invite onboarding and private network or Access gateway.

Both modes share the same repository scope and event contracts. A private web
deployment is not made safe by an environment label alone.

## Current contracts

- `quiz.attempted` is emitted after a graded attempt and produces quiz-score
  evidence plus an adaptive-policy intervention record.
- `task.completed` is emitted when a learner completes an assigned task.
- `focus.recorded` is emitted after a valid focus session is stored.
- `GET /api/learning-loop/events` and `/evidence` expose the audit trail for
  the UI, export tools, and future evaluator jobs.

## Upgrade path

1. Keep synchronous writes in the request transaction while the app is a
   single private deployment.
2. Add an outbox table and a background consumer before moving to multiple
   replicas; consumers must use `event_id` / idempotency keys.
3. Introduce state-estimator and policy consumers as independent workers only
   after their input and outcome metrics are defined.
4. Require every intervention to link to an evidence record and evaluate it by
   learner outcome, not by an LLM self-score.
