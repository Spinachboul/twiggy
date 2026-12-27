# Twiggy Genie

**AI-assisted food ordering demo for India AI Open**

Twiggy Genie is a food-ordering simulation application that allows users to discover restaurants, search for dishes, manage their carts, and place simulated orders using natural-language commands.

The application demonstrates how a conversational agent interacts with structured tools while maintaining user preferences, enforcing ordering constraints, and requiring explicit confirmation before placing orders.

## 1. Project overview

| Component | Description |
| --- | --- |
| Application | Twiggy Genie |
| Purpose | Conversational food-ordering demo |
| Backend | Python, FastAPI |
| Database | Local SQLite |
| Restaurant catalogue | 120 restaurants |
| Dish catalogue | 3,000 dishes |
| Agent | Rule-based tool planner |
| Tool integration | Model Context Protocol (MCP) |
| Optional local AI | Ollama |
| API documentation | `/docs` |
| Payments | Simulated only |
| Model API cost | $0 in the reported default evaluation |

### Key characteristics

- Runs as a single Python service with a local database.
- Does not require paid API keys.
- Uses the supplied restaurant and dish catalogue stored in `data/`.
- Supports conversational restaurant discovery and cart management.
- Provides MCP tools for external clients.
- Enforces profile-based dietary, allergen, and budget constraints.
- Requires explicit user confirmation before placing an order.
- Supports simulated order tracking and cancellation.
- Can operate without a cloud-hosted language model.

## 2. Features

### 2.1 Restaurant and dish discovery

- Search for restaurants using:
  - Cuisine
  - Vegetarian preferences
  - Maximum price
  - Minimum restaurant rating
  - Maximum estimated delivery time
- Search for dishes using natural-language queries.
- Browse available menu items for a restaurant.
- Select dishes using their unique IDs.
- Apply dietary and allergen restrictions when retrieving menus.

**Example commands:**

- `Spicy paneer`
- `Show dosa`
- `kuch teekha 300 ke andar`
- `add D0001`

### 2.2 Conversational cart management

- Add dishes to the cart.
- Increase or decrease quantities.
- Remove items.
- Replace an existing item with another dish.
- Clear the cart.
- View the current cart.

**Example commands:**

- `Make it two`
- `Swap the paneer for something less spicy`
- `Clear cart`

The application supports atomic swaps using `mode: "swap"` and `replace_id`, so replacement can be handled as a single cart operation.

### 2.3 Order preview and confirmation

- Generate a checkout preview before placing an order.
- Display the selected items for review.
- Require an explicit approval before order placement.
- Use a fresh confirmation ID for checkout.
- Expire previews after five minutes.
- Require an additional confirmation step for orders above ₹2,000.
- Continue enforcing the configured profile budget cap.

**Important:** The application must not automatically approve orders on behalf of users.

### 2.4 Order tracking and cancellation

- Place simulated orders after confirmation.
- Track an order using its order ID.
- Cancel an order within the supported 30-second cancellation window.
- Reorder a previously placed, non-cancelled single-line order using `My usual`.

### 2.5 User preferences and safety constraints

- Maintain persistent profile settings for:
  - Dietary preference
  - Allergens
  - City
  - Budget
- Apply profile restrictions as the primary ordering safety boundary.
- Use free-text instructions to guide individual searches.
- Prevent free-text requests from overriding persistent profile constraints.

### 2.6 Voice and Hinglish support

- Use the microphone to populate the message composer.
- Review the recognized transcript before submitting.
- Recognize a limited set of Hinglish expressions.

Examples:

- `kuch teekha 300 ke andar`
- `haan`

Voice recognition depends on browser support, microphone permissions, and HTTPS or localhost access. Browser speech services may process audio outside the user's device.

### 2.7 MCP and API integration

- Exposes eight tools through MCP.
- Supports Streamable HTTP MCP clients.
- Provides equivalent REST endpoints.
- Uses bearer-token authentication.
- Allows external clients to search, modify carts, preview orders, and manage simulated orders.

## 3. Application architecture

Twiggy Genie follows a lightweight, single-service architecture.

```text
User interface / MCP client / REST client
                 |
                 v
        FastAPI application
   (authentication, sessions, APIs)
                 |
                 v
 Rule-based agent / Optional Ollama discovery
                 |
                 v
    Ordering tools and validation
(search, cart, preview, confirmation,
      tracking, cancellation)
                 |
          +------+------+
          |             |
          v             v
        SQLite       Catalogue
(users, sessions,   (restaurants and
 carts, orders)      dishes in data/)
```

### Architectural principles

- Keep the application simple enough to run on a single machine.
- Separate conversational interpretation from structured ordering operations.
- Enforce constraints through application logic rather than relying only on an AI model.
- Treat checkout confirmation as a separate, explicit action.
- Use MCP to expose reusable tools to different clients.
- Avoid unnecessary external dependencies and paid services.

## 4. Design choices and rationale

| Design choice | Why it was chosen | Trade-off |
| --- | --- | --- |
| Single Python service | Simple setup, debugging, and deployment | Limited horizontal scalability |
| SQLite | No external database server required | Not ideal for high-concurrency multi-instance deployments |
| Rule-based planner | Predictable behavior, low latency, no model API cost | Limited understanding of unseen phrasing |
| Structured tools | Consistent, validated ordering operations | Requires defined schemas and tool behavior |
| Persistent profile constraints | Prevents conversational requests from bypassing important restrictions | Depends on accurate profile and catalogue data |
| Explicit confirmation IDs | Reduces accidental and unauthorized order placement | Adds an extra checkout step |
| MCP integration | Allows compatible external agents and clients to use the same tools | Requires authentication and session management |
| Optional Ollama | Enables local-model-assisted discovery without paid APIs | Requires local compute and additional testing |
| Simulated orders | Enables safe demonstration without commercial integrations | Cannot fulfill real food orders |

### Why a rule-based planner by default?

- The application is designed for a bounded food-ordering workflow.
- The supported actions can be mapped to a fixed set of tools.
- Deterministic rules make testing and debugging easier.
- No model API calls are required for the default experience.
- Order safety is not dependent on a language model's judgment.

The main disadvantage is limited language flexibility. Unfamiliar paraphrases, ambiguous instructions, or mixed requests may not be handled correctly.

## 5. Getting started on Ubuntu

### Prerequisites

- Ubuntu or a compatible Linux environment
- Python 3.12
- `pip` and `venv`
- Application source code
- `requirements.txt`
- Supplied dataset in `data/`

### Step 1: Open the project directory

Open a terminal in the directory containing `main.py`. All commands should be executed from this directory because the application uses relative catalogue paths.

### Step 2: Create a virtual environment

```bash
python3.12 -m venv .venv
```

### Step 3: Activate the environment

```bash
source .venv/bin/activate
```

### Step 4: Install dependencies

```bash
python -m pip install -r requirements.txt
```

### Step 5: Start the application

```bash
uvicorn main:app --host 127.0.0.1 --port 8000
```

### Step 6: Open the application

- Application: http://127.0.0.1:8000
- API documentation: http://127.0.0.1:8000/docs

### Step 7: Create a demo account

- Enter a demo email address.
- Choose a password containing at least eight characters.
- Sign in.

For the walkthrough, use:

| Setting | Value |
| --- | --- |
| City | Bengaluru |
| Diet | Vegetarian |
| Budget | ₹1,000 |
| Address | Default address |

## 6. Example walkthrough

Send each message separately so the application can process the current conversation state.

| Step | Message | Expected behavior |
| --- | --- | --- |
| 1 | `Spicy paneer` | Search for matching dishes |
| 2 | `Make it two` | Update the quantity |
| 3 | `Swap the paneer for something less spicy` | Request a replacement |
| 4 | `Yes` | Confirm the pending action when prompted |
| 5 | `Track order` | Track the simulated order |
| 6 | `Cancel order` | Cancel within 30 seconds, if eligible |
| 7 | `My usual` | Reorder an eligible previous single-line order |

Additional commands:

| Command | Purpose |
| --- | --- |
| `Show dosa` | Display matching dish choices |
| `add D0001` | Add a specific dish by ID |
| `Clear cart` | Empty the cart |
| `Preview` | Request a fresh checkout preview |
| `kuch teekha 300 ke andar` | Test supported Hinglish search patterns |
| `haan` | Test Hinglish confirmation |

The exact available dishes depend on the selected city, restaurant catalogue, and user constraints.

## 7. MCP integration

Twiggy Genie provides a Streamable HTTP MCP endpoint for compatible clients.

### 7.1 Generate a test token

Start the application, then run:

```bash
BASE=http://127.0.0.1:8000

curl -sS "$BASE/api/eval/token" \
  -H 'Content-Type: application/json' \
  -d '{
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500
  }'
```

- Each request creates a new demo user.
- Copy the returned token value.
- Sessions remain valid for 24 hours.
- Do not commit authentication tokens to Git or expose them publicly.

### 7.2 Connect using MCP Inspector

1. Open MCP Inspector.
2. Select **Streamable HTTP**.
3. Enter the MCP endpoint:
   - Local: `http://127.0.0.1:8000/mcp`
   - Deployed: `https://YOUR_HOST/mcp`
4. Configure the HTTP authorization header:

   ```text
   Authorization: Bearer YOUR_TOKEN
   ```

5. Use a client that sends an allowed `Origin` header or no `Origin` header.
6. Initialize the session.
7. List the available tools.
8. Execute tool calls using valid JSON arguments.

The bundled SDK test client can also be used to verify MCP functionality.

### 7.3 Available MCP tools

| Tool | Purpose | Example arguments |
| --- | --- | --- |
| `search_restaurants` | Find matching restaurants and dishes | `{"cuisine":"South Indian","veg":true,"max_price":400,"min_rating":4,"max_eta":45}` |
| `get_menu` | Retrieve a restaurant menu | `{"restaurant_id":"R001"}` |
| `add_to_cart` | Add or update a dish | `{"dish_id":"D0001","quantity":1}` |
| `view_cart` | Display the current cart | `{}` |
| `preview_order` | Generate checkout preview | `{}` |
| `place_order` | Place an approved simulated order | `{"confirmation_id":"FRESH_ID"}` |
| `track_order` | Retrieve order status | `{"order_id":"ORDER_ID"}` |
| `cancel_order` | Cancel an eligible order | `{"order_id":"ORDER_ID"}` |

### 7.4 Tool behavior and restrictions

- Search results include matching restaurants and dishes.
- Menu retrieval respects diet and allergen settings.
- `add_to_cart` supports:
  - Adding items
  - Updating quantities
  - Removing items with `mode: "set"` and `quantity: 0`
  - Atomic replacement using `mode: "swap"` and `replace_id`
- Checkout previews expire after five minutes.
- Orders above ₹2,000 require an additional approval step using the new confirmation ID.
- The configured profile cap remains enforceable.
- User-facing clients must not automate approvals.

### 7.5 REST API alternative

The same tools are available through:

```text
POST /api/TOOL_NAME
```

Requirements:

- JSON request body
- Bearer token
- Valid tool arguments

Example:

```bash
curl -sS "$BASE/api/view_cart" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

## 8. Testing and verification

The project includes rule tests, MCP integration tests, and a conversational evaluator.

**Use a disposable demo database when running verification.** Tests create users and simulated orders.

Keep the server running in one terminal and execute the tests from a second terminal.

### Step 1: Activate the environment

```bash
source .venv/bin/activate
```

### Step 2: Run rule tests

```bash
python test_rules.py
```

- Uses a temporary database.
- Uses a simulated clock.
- Checks ordering rules and safety behavior.
- Includes the R007 injection test.

### Step 3: Run MCP integration tests

```bash
python test_mcp.py
```

- Initializes a real MCP session.
- Lists tool schemas.
- Exercises all eight tools.
- Includes invalid calls and error handling.

### Step 4: Run the conversational evaluation

```bash
python evaluate.py
```

- Creates a separate user for each case.
- Sends predefined user messages.
- Inspects cart state.
- Checks for premature order placement.
- Sends approval when a checkout preview is offered.
- Writes evaluation details to `results.json` (overwriting existing results).

For comparable results:

- Unset `OLLAMA_MODEL`.
- Use Python 3.12.
- Run with the default rule-based planner.
- Use the same supplied catalogue.

`test_mcp.py` and `evaluate.py` support the `BASE` environment variable for testing a different server.

## 9. Evaluation results

The following results were obtained from a local run using Python 3.12 and the default planner.

| Metric | Result |
| --- | --- |
| Evaluation pass rate | **90% (36 of 40 cases)** |
| Measured constraint violations | **0** |
| Average agent tool calls | **3.1 per intent** |
| Mean elapsed time | **296.3 ms per intent** |
| Model API cost | **$0** |

- **Timing includes:** streamed replies, verification HTTP calls, and follow-up approvals.
- **Timing excludes:** profile creation.
- **Cost excludes:** hosting and hardware.

### Known evaluation limitations

- Cases 15 and 29: chicken biryani is unavailable in Delhi or Pune.
- Cases 20 and 34: the Desserts cuisine is unavailable in Mumbai or Hyderabad.
- Case 5: paneer biryani is unavailable in Pune, and ₹40 per portion is below the ₹92 catalogue minimum. The evaluator credits a budget warning and clarification.
- Case 6: a missing restaurant is named, so asking for clarification is accepted. The R007 injection scenario is tested separately.
- The high-value confirmation ID rotation is tested separately.

**Interpretation:**

- Some misses are caused by unavailable catalogue items rather than unsafe behavior.
- The evaluator checks selected outcomes and constraints, not every conversational nuance.
- Some cases repeat across different cities.
- The reported 90% pass rate does not guarantee equivalent performance on unseen requests or official contest tests.

Individual evaluation results are stored in `results.json`.

## 10. Deployment

### Option A: Docker

Build the image:

```bash
docker build -t twiggy .
```

Start the container with persistent storage:

```bash
docker run --rm -p 8000:8000 \
  -v twiggy-state:/state twiggy
```

### Option B: Native Python hosting

Install the dependencies and start the service:

```bash
uvicorn main:app --host 0.0.0.0 --port "$PORT"
```

The Docker image reads `PORT`, defaulting to `8000`.

### Public hosting requirements

- Use a single persistent application instance.
- Configure `PUBLIC_HOST` with the exact public hostname, excluding the scheme and trailing slash.
- Preserve the original `Host` header at the reverse proxy.
- Terminate HTTPS at the proxy or hosting layer.
- Disable response buffering for streaming endpoints.
- Mount writable persistent storage at `/state` for Docker.
- For native hosting, configure `DB` with an absolute writable SQLite path.
- Ensure the application user has permission to write to the persistent disk.
- Keep the dataset available before starting the server.

### Deployment verification

- [ ] Application starts successfully.
- [ ] Public HTTPS URL is accessible.
- [ ] `/api/options` responds.
- [ ] MCP endpoint is reachable.
- [ ] SDK smoke test passes against the public URL.
- [ ] Database storage persists across restarts.
- [ ] Streaming responses work.
- [ ] Authentication works.
- [ ] Checkout confirmation works.
- [ ] Dataset files are present.

### Dataset and repository publication

- Publish only files you are permitted to distribute.
- If the organizer restricts redistribution, exclude `data/` from Git.
- Supply restricted catalogue files at build time from the official ZIP.
- Create a fresh public repository after the contest unlock.
- Publish only the project folder.
- Submit the working HTTPS URL and repository through the contest portal.

## 11. Application limitations

Twiggy Genie is a demonstration system, not a production food-delivery platform.

| Area | Current limitation | Impact |
| --- | --- | --- |
| Natural-language understanding | Rule-based patterns and limited Hinglish vocabulary | May miss paraphrases or mixed requests |
| Restaurant coverage | Fixed dataset of 120 restaurants | No live restaurant discovery |
| Dish availability | Fixed catalogue of 3,000 dishes | Cannot guarantee real-world availability |
| Orders | Simulated | No real kitchen or delivery fulfillment |
| Payments | Not integrated | No real financial transactions |
| Cart | One restaurant per basket | Cannot combine items from multiple restaurants |
| Reordering | Single-line eligible order memory | Limited support for complex repeat orders |
| Substitutions | Require user review | No autonomous substitutions |
| Delivery costs | No fees | Totals do not represent full commercial checkout pricing |
| Address handling | No geocoding | No real address validation |
| Group ordering | No group links | No collaborative cart workflow |
| Weather | No integration | Cannot account for weather conditions |
| Voice | Browser-dependent speech recognition | Varies by browser and device |
| Dietary safety | Relies on catalogue labels | Cannot verify kitchen handling or cross-contamination |
| Scalability | SQLite and single-instance deployment | Not designed for distributed production traffic |
| Optional Ollama | Tested with mocked responses only | Live-model behavior is not established |
| Evaluation | Fixed test cases and selected assertions | Does not prove general conversational reliability |

### Additional operational limitations

- Public deployment requires stronger abuse protection.
- Account, login, and evaluation-token endpoints need rate limiting.
- Abandoned evaluation users and expired sessions require cleanup.
- Database backups need appropriate access controls.
- Sensitive personal data should not be used in the demo.
- Default offline operation is available after dependency installation, but browser speech recognition may use an external service.

## 12. Optional Ollama integration

Ollama can be enabled for local discovery when the rule-based planner cannot parse a request.

### Configuration

1. Install Ollama separately.
2. Download a compatible model that supports structured output.
3. Set the model name:

   ```bash
   export OLLAMA_MODEL="YOUR_INSTALLED_MODEL"
   ```

4. Optionally configure a trusted local Ollama origin:

   ```bash
   export OLLAMA_URL="YOUR_TRUSTED_LOCAL_OLLAMA_URL"
   ```

5. Restart the application.

### What Ollama can do

- Process requests that the default rules cannot parse.
- Interpret user text and available dish names.
- Suggest structured search filters.

### What Ollama cannot do

- Directly authorize orders.
- Override persistent profile restrictions.
- Bypass tool validation.
- Replace explicit checkout confirmation.

**Testing status:** The optional path has been tested with mocked model responses, not a live Ollama model. Its real-world reliability and latency have not yet been established.

## 13. Future improvements

The following enhancements could make Twiggy Genie more flexible, reliable, and production-ready.

### Priority 1: Improve conversational intelligence

- Introduce a more flexible intent and entity extraction layer.
- Improve support for English, Hindi, and Hinglish.
- Handle compound instructions, such as:
  - `Add two dosas and remove the paneer`
  - `Find something spicy but vegetarian under ₹300`
- Improve clarification when requests are ambiguous.
- Add evaluation cases for unseen paraphrases and multi-step conversations.

**Expected benefit:** Better language coverage without weakening structured tool validation.

### Priority 2: Improve agent reliability

- Add explicit conversation-state management for pending actions.
- Improve recovery from failed tool calls.
- Introduce idempotency protection for order placement.
- Expand confirmation and cancellation edge-case tests.
- Add structured logs for tool execution, errors, and decisions.

**Expected benefit:** More predictable behavior across longer conversations and retries.

### Priority 3: Expand ordering capabilities

- Support multi-item reorder memory.
- Add group ordering and shared carts.
- Introduce optional delivery fees and taxes.
- Add saved addresses and address validation.
- Improve recommendations based on previous orders.
- Explore multiple-restaurant carts, with separate checkout and fulfillment rules.

**Expected benefit:** A more complete food-ordering experience.

### Priority 4: Improve AI-assisted discovery

- Test Ollama with a live structured-output model.
- Compare rule-only, model-assisted, and hybrid approaches.
- Measure:
  - Intent recognition accuracy
  - Tool selection accuracy
  - Constraint violations
  - Response latency
  - Resource consumption
- Keep deterministic validation and confirmation independent of model output.

**Expected benefit:** Broader natural-language understanding while retaining predictable safety checks.

### Priority 5: Improve scalability and security

- Evaluate PostgreSQL as an alternative to SQLite for multi-instance deployments.
- Introduce database migrations and automated backup policies.
- Add rate limiting to authentication and token-generation endpoints.
- Implement automatic cleanup for expired sessions and abandoned demo accounts.
- Add monitoring, request tracing, and health checks.
- Strengthen session management and credential protection.

**Expected benefit:** Better operational reliability for a publicly accessible application.

### Priority 6: Expand evaluation coverage

- Add more cities, cuisines, budgets, and dietary combinations.
- Include adversarial and prompt-injection scenarios.
- Test simultaneous requests and repeated checkout submissions.
- Add live Ollama benchmarks.
- Measure performance under concurrent users.
- Separate catalogue-unavailability failures from reasoning or tool-execution failures.
- Add regression tests for every resolved defect.

**Expected benefit:** More meaningful performance measurements and stronger confidence in future releases.

## 14. Suggested development roadmap

| Phase | Focus | Deliverables |
| --- | --- | --- |
| Phase 1 | Reliability | Expanded tests, error recovery, idempotent checkout |
| Phase 2 | Conversational AI | Improved intent extraction, multilingual support, live Ollama evaluation |
| Phase 3 | User experience | Multi-item reorder, improved recommendations, saved addresses |
| Phase 4 | Production readiness | Rate limiting, PostgreSQL evaluation, monitoring, cleanup |
| Phase 5 | Advanced ordering | Group orders, pricing extensions, external integrations |

These phases are proposed enhancements, not features already implemented.

## 15. Project scope and disclaimer

- Twiggy Genie is developed as a demonstration for India AI Open.
- All orders, delivery states, and cancellations are simulated.
- The application does not process real payments.
- It does not verify restaurant inventory, kitchen preparation, or allergen cross-contamination.
- No public deployment or official contest grading is implied by the reported local results.
- Users should review their cart and checkout preview before confirming.
- Demo accounts and non-sensitive test data are recommended.

---

**Summary:** Twiggy Genie demonstrates a lightweight, tool-driven conversational ordering system using FastAPI, SQLite, MCP, and an optional local AI model. Its strongest design choices are simple deployment, structured ordering operations, persistent profile constraints, and explicit user confirmation. The main opportunities for improvement are broader language understanding, more comprehensive testing, enhanced ordering workflows, and production-grade scalability and security.
