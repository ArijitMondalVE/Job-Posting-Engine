# AI Job Modification Engine (Phase 9)

## Overview
Phase 9 introduces controlled AI-assisted job description optimization and remote/hybrid conversion (`backend/app/services/job_modification/`). It reuses the Phase 7 `AIProvider` abstraction (`get_ai_provider()`) and routes all accepted modifications through Phase 8 human approval and controlled publishing.

## Distinction Between Lifecycle Stages
1. **AI Proposal Generation**: Creates a `JobModificationProposal` (`GENERATED`, `NEEDS_REVIEW`, `NEEDS_CLARIFICATION`) without mutating the `Job` or its active `JobGenerationVersion`.
2. **Proposal Acceptance**: Creates a **new immutable** `JobGenerationVersion` (`NEEDS_REVIEW`) and preserves the original/published version.
3. **Human Approval (Phase 8)**: An authorized reviewer must approve the new version (`JobApproval` with separation of duties).
4. **Publishing Eligibility & Publication (Phase 8)**: Evaluates company, Indeed, and exact-version eligibility before explicit user-confirmed publishing.

## Celery Queue
`generate_modification_proposal` and `evaluate_remote_eligibility_task` execute on the `job_modification` queue (`backend/app/workers/job_modification_tasks.py`).
