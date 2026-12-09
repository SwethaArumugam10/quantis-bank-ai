# Architecture

Quantis Bank AI is a learning project. Trades, payments, and settlements are
simulated; the workflow and audit trail are backed by PostgreSQL.

## System overview

```mermaid
flowchart LR
    Browser["React frontend"] -->|"REST / JWT"| API["FastAPI"]
    API --> Services["Application services"]
    Services --> DB[("PostgreSQL<br/>business data, audit, jobs")]
    Services --> Workflow["LangGraph trade workflow"]
    Workflow --> Verify["Trade verification"]
    Workflow --> Payment["Payment validation"]
    Workflow --> Settlement["Settlement tracking"]
    Workflow --> Exception["Exception handling"]
    Payment --> PaymentGateway["Payment service or MCP"]
    Settlement --> SettlementGateway["Settlement service or MCP"]
    Exception --> Investigator["Optional read-only investigator"]
    Investigator --> TradeMCP["Trade MCP tools"]
    Services --> Approval["Approval gate"]
    Approval --> Checkpointer["Postgres checkpointer"]
    Worker["Background worker"] --> DB
    Worker --> Workflow
    API --> RAG["Document and question APIs"]
    RAG --> Index["Chunking and embeddings"]
    Index --> Search[("OpenSearch")]
    RAG --> Search
    RAG --> Bedrock["Amazon Bedrock<br/>Titan embeddings / Nova Pro"]
    Exception --> Search
    Exception --> Bedrock
```

Payment and settlement use local service adapters by default and MCP gateways
when MCP is enabled. The investigator is optional and its trade tools are
read-only. Business decisions and workflow routing are deterministic; language
models provide explanations and grounded answers.

## Trade lifecycle

The workflow resumes from the trade's current status. Trades awaiting approval
pause in the approval gate; after approval, the worker can continue payment and
settlement processing.

```mermaid
flowchart TD
    Start["Run requested or worker picks due job"] --> Load["Load trade"]
    Load --> Status{"Current status"}
    Status -->|"PENDING_VERIFICATION"| Verify["Verify trade"]
    Verify -->|"VERIFIED"| Payment["Validate payment"]
    Verify -->|"PENDING_APPROVAL"| Gate["Pause approval gate"]
    Verify -->|"EXCEPTION"| HandleException["Open / update exception"]
    Status -->|"VERIFIED or APPROVED"| Payment
    Status -->|"PAYMENT_VALIDATED"| Settlement["Track settlement"]
    Status -->|"Other status"| Finish["Finish without action"]
    Payment -->|"PAYMENT_VALIDATED"| Settlement
    Payment -->|"Validation failure"| HandleException
    Settlement -->|"Settled or monitoring"| Finish
    Settlement -->|"Failed"| HandleException
    HandleException --> Finish
    Gate --> Decision["Approver decides"]
    Decision -->|"Approved"| Worker["Worker picks up APPROVED trade"]
    Worker --> Load
    Decision -->|"Rejected"| Finish
```

Each state-changing service records its audit event in the same database
transaction. The worker polls due jobs, records retries, and dead-letters jobs
that exceed the retry limit.

## Document retrieval and answers

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI
    participant Ingest as Document ingestion
    participant Retriever
    participant Bedrock as Titan / Nova Pro
    participant Index as OpenSearch

    User->>API: Upload document
    API->>Ingest: Extract text and split into chunks
    Ingest->>Bedrock: Embed chunks with Titan
    Bedrock-->>Ingest: Vectors
    Ingest->>Index: Replace indexed document chunks
    User->>API: Ask question
    API->>Retriever: Retrieve relevant chunks
    Retriever->>Bedrock: Embed question with Titan
    Bedrock-->>Retriever: Query vector
    Retriever->>Index: Search by vector
    Index-->>Retriever: Ranked source chunks
    Retriever-->>API: Relevant context
    API->>Bedrock: Generate grounded answer with citations
    Bedrock-->>API: Answer
    API-->>User: Cited answer or refusal
```
