# Quantis Bank AI Platform

An agentic AI platform for trade, payment and settlement operations in a bank.

> **Personal learning project.** The trade, payment and settlement systems are
> **simulated** (mock services backed by PostgreSQL). No real bank data or
> integrations are involved.

![CI](../../actions/workflows/ci.yml/badge.svg)

## What it does

A trade is booked through the API, then a LangGraph workflow verifies it,
validates its payment instruction, tracks settlement, and opens a ticket in an
exception queue when anything fails. Large trades pause for human approval.
Every state change is written to an append-only audit log.

```
Client -> FastAPI (JWT, RBAC, validation)
       -> Services -> LangGraph workflow
            verify -> payment -> settlement -> exception
       -> MCP servers (payment, settlement, read-only trade)
       -> PostgreSQL (trades, approvals, payments, settlements,
                      exceptions, audit log, locks, jobs)

RAG:    document -> chunker -> Titan embeddings -> OpenSearch (kNN)
        question -> retrieval -> Nova Pro -> cited answer, or a refusal

Worker: polls Postgres, resumes approved trades, tracks settlements,
        retries with backoff, dead-letters into the exception queue
```

## Key design decisions

- **Rules decide, the LLM explains.** The LLM never has authority over money.
  Routing and decisions are deterministic code.
- **Maker-checker** is enforced in the service layer. Denied attempts are audited.
- **Audit in the same transaction** as the state change. The table is
  append-only, enforced by a database trigger.
- **Idempotent payments**: a unique constraint plus an idempotent create, so a
  retry never pays twice.
- **Least-privilege MCP tools**: there is no tool that can confirm a settlement.
  The investigator agent is read-only, allowlisted and step-limited, and the
  model never chooses which trade to look at.
- **Grounded RAG**: it refuses when retrieval finds nothing relevant or when the
  answer carries no citation. The score threshold was tuned on a golden set.
- **Human approval** uses a LangGraph `interrupt()` with a Postgres checkpointer,
  with a status-driven fallback. Business tables remain the source of truth.

## Tech stack

Python 3.14, FastAPI, SQLAlchemy, Alembic, PostgreSQL, LangGraph, Amazon Bedrock
(Titan Text Embeddings V2, Nova Pro), OpenSearch, MCP (stdio and bearer-authenticated
Streamable HTTP), Docker, GitHub Actions, AWS (ECS Fargate, RDS, Secrets Manager).

## Roles

| Role | Can do |
|---|---|
| trader | create and edit trades, read |
| ops | create, edit, cancel, run workflow, resolve exceptions, upload documents |
| approver | approve or reject trades (never their own) |
| admin | manage users, delete documents |

## Run locally

1. Copy `.env.example` to `.env`, fill in the values, and set up AWS credentials
   for Bedrock (`aws configure --profile quantis-dev`). **Never commit `.env`.**
2. Start the stack:
   ```
   docker compose -f docker/docker-compose.stack.yml up -d
   ```
3. Bootstrap (one-off jobs):
   ```
   docker compose -f docker/docker-compose.stack.yml run --rm api python -m scripts.seed_reference_data
   docker compose -f docker/docker-compose.stack.yml run --rm api python -m scripts.create_admin admin
   docker compose -f docker/docker-compose.stack.yml run --rm api python -m scripts.rag_cli init
   docker compose -f docker/docker-compose.stack.yml run --rm api python -m scripts.rag_cli ingest docs/sample
   ```
4. Open http://localhost:8001/docs and log in as the admin you created.

## Tests

```
python -m pytest -q
```
Needs a local PostgreSQL with a `quantis_test` database. No AWS access is needed:
the LLM, embedder and vector store are replaced by fakes. CI runs the same suite,
and also applies the migrations to an empty database.

## AWS deployment

Deployed once to `ap-southeast-2` and then torn down to stop billing: ECS Fargate
(API and worker as separate services from one image), RDS PostgreSQL, a VPC-only
OpenSearch domain with SigV4-signed requests, Secrets Manager, task roles (no
access keys in containers), Bedrock, and CloudWatch Logs. Migrations ran as a
one-off task before the services started.

## Known limits

- Trade, payment and settlement systems are mocks.
- No load balancer or HTTPS in the AWS deployment; the API was reached over a
  public IP. Single AZ, single instance.
- Dependencies are not pinned yet.
- The audit log has no hash chain; the append-only rule is a trigger, not
  write-once storage.
- Metrics cover the API process only, not the worker.
- No fine-tuning (LoRA/QLoRA), and LangChain is not used.