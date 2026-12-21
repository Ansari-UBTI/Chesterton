# Chesterton architecture and tech stack

Chesterton helps teams review rules and understand their cost. The React app calls a single Python API. That API calculates prices and savings, records decisions, and retrieves source documents for AI-assisted review.

![Chesterton architecture. The React browser app uses Microsoft Entra ID for sign-in and calls the FastAPI backend, which connects to Neon PostgreSQL and Azure OpenAI.](chesterton-architecture.png)

<details>
<summary>Editable Mermaid diagram</summary>

```mermaid
flowchart TB
    web["Browser app<br/>React · TypeScript · Vite<br/>Dashboard, rules, inbox and reports"]
    identity["Microsoft Entra ID"]

    subgraph backend["Python backend · one FastAPI application"]
        api["API routes<br/>Token validation and role checks"]
        core["Rule workflows<br/>Lifecycle, pricing and savings"]
        ai["AI features<br/>Document retrieval, rule extraction and chat"]
        api --> core
        api --> ai
    end

    db[("Neon PostgreSQL · pgvector<br/>Rules, decisions, documents and embeddings")]
    models["Azure OpenAI<br/>Chat and embedding models"]

    web <-->|MSAL sign-in| identity
    web -->|REST requests with bearer token| api
    api -->|JSON responses or SSE for chat| web
    core -->|Read and write records| db
    ai -->|Search documents and store chat history| db
    ai -->|Generate text and embeddings| models
```

</details>

| Layer | Technology and role |
| --- | --- |
| Browser | React Router handles navigation, TanStack Query manages server data, and Tailwind CSS styles the interface. |
| API | FastAPI and Pydantic define the OpenAPI contract used by the TypeScript client. Chat streams responses as server-sent events (SSE). |
| Storage | SQLAlchemy uses asyncpg to access PostgreSQL. The pgvector extension supports similarity search over document chunks in the same database as the rule records. |
| AI | The backend uses the OpenAI Python SDK to call Azure OpenAI. Pricing and savings calculations run in Python. |
| Deployment | The repository configures two Vercel projects, one for the Vite frontend and one for the FastAPI backend. |

The main implementation references are the [browser API client](../frontend/src/lib/api.ts), [FastAPI entry point](../backend/app/main.py), [domain logic](../backend/app/domain), [database session](../backend/app/db/session.py), and [document retrieval code](../backend/app/ai/rag.py).
