# Twiggy Genie: Application Architecture

> **Scope:** This document describes the architecture inferred from the supplied project README. It distinguishes documented behavior from proposed implementation structure. Exact Python modules, database tables, routes beyond those listed, and internal call chains should be verified against the source code before treating this as an implementation specification.

## 1. Architecture at a glance

Twiggy Genie is a **single-service, Python/FastAPI food-ordering simulator**. It uses a local SQLite database, a fixed restaurant/dish catalogue, a rule-based conversational planner, and eight structured ordering tools exposed through MCP and REST. An optional local Ollama model can help interpret requests the rules do not recognize.

### Primary design goals

- Run locally with Python 3.12 and no paid model API keys.
- Keep the default planning path deterministic and inexpensive.
- Reuse the same ordering operations across the web UI, REST, and MCP clients.
- Enforce persistent user constraints independently of natural-language interpretation.
- Require fresh, explicit confirmation before placing simulated orders.
- Keep deployment simple: one process/instance with persistent local state.

### High-level component diagram

```mermaid
flowchart TD
    U[Web UI / Chat / Microphone] --> API[FastAPI Service]
    RC[REST Client] --> API
    MC[MCP Client / Inspector] --> MCP[MCP Streamable HTTP Endpoint]
    MCP --> API
    API --> AUTH[Authentication and Session Handling]
    API --> CHAT[Conversation Handler]
    CHAT --> RULES[Rule-based Tool Planner]
    RULES -. Unparsed discovery request .-> OLLAMA[Optional Local Ollama]
    RULES --> TOOLS[Ordering Tool Layer]
    OLLAMA --> RULES
    API --> TOOLS
    TOOLS --> POLICY[Profile / Cart / Checkout Validation]
    POLICY --> DB[(SQLite State)]
    TOOLS --> CAT[(Catalogue: data/)]
    TOOLS --> DB
    TOOLS --> API
    API --> U
```

**Note:** This is a logical architecture, not a verified module-import diagram. The FastAPI application may implement several logical components within the same Python files.

## 2. High-level components

| Component | Responsibility | Inputs | Outputs / dependencies |
| --- | --- | --- | --- |
| Web interface | Account creation, chat, cart/preview display, microphone-assisted input | User text, UI actions, speech transcript | FastAPI HTTP/streamed responses |
| FastAPI service | Entry point, routing, request handling, response streaming | Browser, REST and MCP requests | Conversation handling, tools, authentication |
| Authentication and sessions | Demo accounts, bearer tokens, session lifetime | Credentials, eval token requests | Authenticated user/session context; SQLite |
| Conversation handler | Interpret chat turns and manage pending conversational actions | User message, current state | Planner/tool actions and response text |
| Rule-based planner | Match supported intents and Hinglish patterns | User text, context | Structured search/cart/order tool requests |
| Optional Ollama discovery | Suggest search filters for unparsed requests | User text and dish names | Candidate filters only, not approvals |
| Ordering tools | Execute search, menu, cart, checkout, tracking and cancellation operations | Validated structured arguments | Results and updated simulated state |
| Policy/validation boundary | Enforce diet, allergens, budget, one-restaurant basket, confirmation rules | Profile, catalogue, cart, confirmation | Allowed operation or rejection |
| SQLite | Persist local application state | Users, sessions, carts, orders | State for subsequent requests |
| Catalogue | Supply restaurant and dish information | Data files under `data/` | Search and menu results |
| MCP interface | Expose eight tools to compatible agents | Streamable HTTP, bearer token | Tool schemas and responses |
| Evaluation/test suite | Check rules, MCP protocol and conversational outcomes | Disposable users, test cases | Console results and `results.json` |

## 3. Low-level logical components

The following breakdown is useful for understanding and maintaining the code. **These are logical responsibilities, not claims that identically named classes or modules exist.**

### 3.1 API and transport layer

- **Web routes:** serve the browser application and chat experience.
- **Authentication routes:** accept account/login operations and establish identity.
- **Evaluation-token route:** `POST /api/eval/token` creates a new demo user and token from profile settings.
- **Tool REST routes:** `POST /api/TOOL_NAME` accepts JSON arguments and bearer authentication.
- **MCP endpoint:** `/mcp` supports Streamable HTTP, session initialization, schema discovery and tool execution.
- **Options endpoint:** `/api/options` is used as a deployment health/configuration smoke check.
- **API reference:** `/docs` exposes FastAPI's API documentation.
- **Streaming response handling:** returns incremental conversational output; reverse proxies should not buffer it.

**Boundary:** HTTP and MCP adapters should translate requests into shared application operations rather than duplicate business rules.

### 3.2 Identity, profiles and sessions

- Maintain an authenticated user context for tool execution.
- Store profile settings such as city, diet, allergens and budget.
- Enforce profile settings even when a free-text request asks for something incompatible.
- Issue bearer tokens for demo evaluation users.
- Apply the documented 24-hour session lifetime.
- Keep tokens out of logs, source control and client-side public configuration.

### 3.3 Conversation and planning

- Recognize supported intents, for example:
  - `Spicy paneer`: dish search.
  - `Make it two`: quantity edit referring to conversational context.
  - `Swap the paneer for something less spicy`: substitution request.
  - `Preview`: fresh checkout preview.
  - `Yes` / `haan`: approval of a pending action when applicable.
  - `Track order`, `Cancel order`, `My usual`: post-checkout actions.
- Maintain enough conversation context to resolve references such as *it*, *the paneer*, or *my usual*.
- Ask for clarification rather than inventing unavailable restaurants or dishes.
- Route only unparsed discovery requests to Ollama when configured.
- Do not treat a model-suggested filter as an authorization to place an order.

**Known limitation:** The rule planner covers a bounded vocabulary and may misinterpret paraphrases, compound requests or unsupported Hinglish.

### 3.4 Tool execution layer

| Tool | Core responsibility | Important checks |
| --- | --- | --- |
| `search_restaurants` | Filter restaurants and matching dishes | Cuisine, vegetarian flag, price, rating, ETA and user constraints |
| `get_menu` | Return a restaurant's eligible menu | Restaurant ID, diet and allergens |
| `add_to_cart` | Add, set quantity, remove or atomically swap a dish | Valid dish, quantity, basket restaurant, profile constraints |
| `view_cart` | Return the current basket | Authenticated user context |
| `preview_order` | Produce checkout summary and fresh confirmation ID | Cart state, profile cap, eligible items |
| `place_order` | Create a simulated order after approval | Valid fresh confirmation ID, expiry, high-value reapproval |
| `track_order` | Return simulated order status | Valid order ID and appropriate user context |
| `cancel_order` | Cancel an eligible simulated order | Order eligibility and 30-second window |

**Important semantics:**

- Remove an item with `mode: "set"` and `quantity: 0`.
- Swap with `mode: "swap"` and `replace_id`.
- A checkout preview expires after **five minutes**.
- Above **₹2,000**, the intermediate response must be shown and the user asked again using the newly issued confirmation ID.
- The hard profile budget cap still applies.
- Never automatically submit user approval from an MCP or browser client.

### 3.5 Data and persistence layer

**Documented data sources**

- `data/`: fixed catalogue containing **120 restaurants** and **3,000 dishes**.
- SQLite: local persistent application state.
- Docker volume `/state`: persistent storage for the container deployment.
- Native-host `DB`: absolute writable SQLite database path.

**Conceptual data entities (not a verified database schema)**

| Entity | Logical fields / relationships |
| --- | --- |
| User | Identity, credentials/profile association |
| Profile | City, diet, allergens, budget, default address |
| Session | User association, token/session expiry |
| Restaurant | Catalogue ID, cuisine, rating, delivery estimate |
| Dish | Catalogue ID, restaurant association, price, dietary/allergen labels |
| Cart / Cart item | User, restaurant, dish, quantity |
| Checkout preview | Cart snapshot, confirmation ID, expiry, approval state |
| Order / Order item | User, ordered dishes, simulated status, placement/cancellation timestamps |

The precise schema, password storage method, transaction boundaries and migration strategy are **not established by the README** and require code review.

## 4. Key runtime flows

### 4.1 Restaurant discovery and cart update

```mermaid
sequenceDiagram
    actor User
    participant UI as Browser / MCP Client
    participant API as FastAPI
    participant Planner as Rule Planner
    participant Tools as Ordering Tools
    participant Policy as Validation
    participant Data as Catalogue / SQLite
    User->>UI: "Spicy paneer"
    UI->>API: Message or tool call
    API->>Planner: Text + conversation context
    Planner->>Tools: Search request
    Tools->>Policy: Apply profile constraints
    Policy->>Data: Read catalogue/profile
    Data-->>Tools: Eligible matches
    Tools-->>API: Search results
    API-->>UI: Choices
    User->>UI: "Make it two"
    UI->>API: Cart edit
    API->>Tools: Update quantity
    Tools->>Policy: Validate item and basket
    Policy->>Data: Read/write cart state
    Tools-->>API: Updated cart
    API-->>UI: Cart response
```

### 4.2 Checkout confirmation and simulated order

```mermaid
sequenceDiagram
    actor User
    participant Client as UI / MCP Client
    participant API as FastAPI
    participant Order as Ordering Tools
    participant DB as SQLite
    User->>Client: Preview
    Client->>API: preview_order
    API->>Order: Validate cart and profile
    Order->>DB: Read cart / create preview state
    Order-->>Client: Summary + fresh confirmation ID
    Note over Client,Order: Preview valid for five minutes
    User->>Client: Explicit approval
    Client->>API: place_order(confirmation_id)
    API->>Order: Validate ID, expiry and profile cap
    alt Amount above ₹2,000
        Order-->>Client: Intermediate response + new ID
        Client-->>User: Ask for approval again
        User->>Client: Explicit second approval
        Client->>API: place_order(new confirmation_id)
        API->>Order: Revalidate approval
    end
    Order->>DB: Persist simulated order
    Order-->>Client: Order ID / status
```

**Checkout invariants:** A preview is not an order; confirmation must be explicit; expired or superseded IDs must not be reused; a client must not manufacture approvals. Exact atomicity and retry behavior should be verified in the implementation.

### 4.3 Tracking, cancellation and reorder

1. A successfully simulated order returns an order ID.
2. `track_order` reads its current simulated status.
3. `cancel_order` checks whether cancellation is allowed within **30 seconds**.
4. `My usual` uses an eligible prior **non-cancelled single-line order**.
5. Reordering should still be reviewed against the current profile and catalogue before checkout.

## 5. Security and safety boundaries

| Boundary | Current documented approach | Risk / limitation |
| --- | --- | --- |
| Authentication | Demo accounts and bearer tokens | Public abuse controls still needed |
| Session expiry | 24 hours | Expired-session cleanup required |
| Dietary/allergen filtering | Profile and catalogue labels | Cannot verify kitchen cross-contamination |
| Budget | Persistent profile cap | Free-text search budget is not a profile override |
| Checkout | Fresh, expiring confirmation ID | Must protect against replay and unintended approvals |
| High-value orders | Additional approval above ₹2,000 | New ID must be shown to the user |
| Transport | HTTPS recommended for deployment | Reverse proxy must preserve Host and support streams |
| MCP origin | Allowed Origin or no Origin | Origin policy needs correct deployment configuration |
| Persistence | Single writable SQLite instance | Backups and storage permissions need protection |
| Speech input | Browser-dependent microphone recognition | Browser service may send audio off-device |

**Before broader public use:** rate-limit account creation, login and eval-token creation; clean up abandoned users and sessions; secure backups; avoid real sensitive personal data; and add observability.

## 6. Deployment topology

```mermaid
flowchart LR
    Browser[Browser / External MCP Client] --> HTTPS[HTTPS Reverse Proxy]
    HTTPS --> APP[Single FastAPI Instance]
    APP --> STATE[(Persistent SQLite Volume)]
    APP --> DATA[(Catalogue data/)]
    APP -. Optional trusted local call .-> O[Ollama]
```

### Local development

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```

### Docker

```bash
docker build -t twiggy .
docker run --rm -p 8000:8000 -v twiggy-state:/state twiggy
```

### Public hosting checklist

- [ ] Run **one application instance** with persistent SQLite storage.
- [ ] Configure `PUBLIC_HOST` as the exact hostname without scheme/trailing slash.
- [ ] Terminate HTTPS and preserve the `Host` header.
- [ ] Disable proxy buffering for streaming responses.
- [ ] Mount a writable `/state` volume for the image user, or set absolute `DB` on a native host.
- [ ] Provide `data/` before startup and follow catalogue redistribution restrictions.
- [ ] Verify `/api/options`, `/docs`, and `/mcp` as appropriate.
- [ ] Run the SDK MCP smoke test against the deployed HTTPS URL.

## 7. Testing and observability

| Test | Purpose | Command |
| --- | --- | --- |
| Rules | Constraint logic, simulated clock, R007 injection case | `python test_rules.py` |
| MCP | Real session initialization, schemas, eight tools and invalid calls | `python test_mcp.py` |
| Conversation evaluation | Intent outcomes, cart state, premature orders and approval flow | `python evaluate.py` |

- Keep the server running for HTTP/MCP tests.
- Run tests against a disposable database.
- Unset `OLLAMA_MODEL` for comparable default-planner results.
- `test_mcp.py` and `evaluate.py` support `BASE`.
- `evaluate.py` overwrites `results.json`.

**Reported local baseline:** 36/40 cases passed (90%), zero measured constraint violations, 3.1 agent tool calls per intent, 296.3 ms mean elapsed time per intent, and $0 model API cost. These figures exclude hardware/hosting costs and do not predict unseen-test results. The optional Ollama path was tested with mocked responses, not a live model.

## 8. Architectural limitations

- **Language:** Rule patterns and limited Hinglish may fail on unseen paraphrases or compound intents.
- **Data:** Fixed catalogue; no live inventory, geocoding, weather or real restaurant integrations.
- **Ordering:** One restaurant per cart; single-line reorder memory; substitutions require review.
- **Commerce:** Simulated orders only, with no payments, delivery fees or real fulfillment.
- **Scale:** Single FastAPI instance with SQLite; no demonstrated distributed concurrency model.
- **AI:** Ollama is optional and limited to filter suggestions; live-model performance is unverified.
- **Safety:** Dietary/allergen labels are assumed accurate and do not prove kitchen practices.
- **Operations:** Public abuse prevention, cleanup, backups and monitoring need further work.

## 9. Future architecture improvements

### Near term: correctness and testability

1. Define explicit typed request/response schemas for the eight tools and keep shared validation behind REST and MCP adapters.
2. Represent pending clarifications, cart edits and confirmations as explicit conversation states.
3. Add idempotency keys or equivalent duplicate-order protection, plus transactional cart/order writes.
4. Expand tests for expired IDs, simultaneous approvals, cancellation boundaries, replay attempts and prompt injection.
5. Add structured request/tool logs with correlation IDs, while redacting tokens and sensitive profile data.

### Medium term: language and product capabilities

1. Evaluate a hybrid planner: deterministic intents first, structured-output Ollama fallback for unsupported discovery queries.
2. Benchmark intent accuracy, tool selection, latency and constraint violations on unseen English/Hindi/Hinglish prompts.
3. Support multi-item reorder history, saved addresses, and more comprehensive pricing previews.
4. Introduce versioned catalogue ingestion and validation to detect missing, inconsistent or stale dish metadata.

### Longer term: production readiness

1. Consider PostgreSQL when multi-instance writes and concurrency requirements exceed SQLite's practical scope.
2. Separate API, background cleanup and catalogue update responsibilities only when operational load justifies it.
3. Add rate limiting, credential hardening, database migrations, encrypted backups and monitoring.
4. If real ordering is introduced, design explicit payment, restaurant acceptance, fulfillment and reconciliation boundaries before enabling transactions.

**Guiding principle:** Keep the current modular monolith until measured requirements justify additional services. Preserve deterministic safety and user confirmation regardless of how conversational planning evolves.

## 10. Source-code verification checklist

Before calling this a code-accurate low-level design, inspect the repository and confirm:

- [ ] Actual Python package/module names and route handlers.
- [ ] Database schema, indexes, foreign keys and transaction boundaries.
- [ ] Password hashing, token generation, storage and expiry enforcement.
- [ ] Conversation state persistence and handling of ambiguous references.
- [ ] Rule-to-tool dispatch logic and exact Ollama fallback conditions.
- [ ] Cart swap atomicity and checkout confirmation ID rotation.
- [ ] Order status transitions and cancellation clock behavior.
- [ ] MCP SDK integration, allowed origins and error responses.
- [ ] Frontend streaming protocol and browser speech implementation.
- [ ] Deployment configuration and exact test assertions.

---

*This document describes the architecture supported by the supplied README, with conceptual decomposition and proposed improvements clearly identified. It is not a source-code audit.*
