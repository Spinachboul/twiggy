# Twiggy Genie

Food ordering demo for India AI Open. One Python service, one local database, no paid keys. The supplied 120 restaurants and 3,000 dishes are in data/. Orders are simulated.

## Run on Ubuntu

From the directory containing main.py, use Python 3.12.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 and create an account with a demo email and an eight-character or longer password. Use Bengaluru, veg, ₹1000 and the default address for the walkthrough. API reference at /docs. Run from this directory so relative catalogue paths work.

Try each message separately.

1. “Spicy paneer”
2. “Make it two”
3. “Swap the paneer for something less spicy”
4. “Yes”
5. “Track order” or “Cancel order” within 30 seconds
6. “My usual” after a non-cancelled single-line order

“Show dosa” lists choices. Send “add D0001” to choose a dish by ID. “Clear cart” resets it. “Preview” requests a fresh checkout. Try “kuch teekha 300 ke andar” and “haan”. These are limited Hinglish patterns. Mic fills the composer so you can review the transcript. Speech support depends on browser permissions, HTTPS or localhost and the browser speech service, which may send audio off-device. Use demo data.

## Remote MCP and test token

Use your HTTPS origin in place of BASE for a deployed service. Do not commit tokens.

```bash
BASE=http://127.0.0.1:8000
curl -sS "$BASE/api/eval/token" -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Each request makes a new user. Copy the token value. In MCP Inspector select Streamable HTTP, URL ending in /mcp, and set the Authorization header to Bearer followed by a space and that token. Use a client that sends an allowed Origin or no Origin. Alternatively use the bundled official SDK client below. Sessions last 24 hours.

| Tool | Example JSON arguments |
|---|---|
| search_restaurants | {"cuisine":"South Indian","veg":true,"max_price":400,"min_rating":4,"max_eta":45} |
| get_menu | {"restaurant_id":"R001"} |
| add_to_cart | {"dish_id":"D0001","quantity":1} |
| view_cart | {} |
| preview_order | {} |
| place_order | {"confirmation_id":"copy the fresh ID after approval"} |
| track_order | {"order_id":"copy the order ID"} |
| cancel_order | {"order_id":"copy the order ID"} |

The same tools are POST /api/TOOL_NAME with a JSON object and the same bearer header. Search returns restaurants and matching dishes. Menus respect diet and allergens. Set mode to set with quantity 0 to remove an item. Use mode swap and replace_id for an atomic swap. A preview expires in five minutes. Above ₹2,000, show the intermediate response and ask again before using its new ID. A hard profile cap still applies. Never automate approvals in a user-facing client.

## Verification

Keep the server running. In a second terminal from this directory run the following against a disposable demo database. Tests create users and simulated orders. Unset OLLAMA_MODEL for comparable results.

```bash
source .venv/bin/activate
python test_rules.py
python test_mcp.py
python evaluate.py
```

The latter two support BASE as an environment variable. The client initializes a real MCP session, lists schemas and exercises all eight tools, including invalid calls. The rule tests use a temporary database and a simulated clock. The HTTP evaluator creates one user per case, sends the supplied text, checks the cart and absence of premature orders, then sends yes when a preview was offered. It overwrites results.json.

Local run with the default planner on Python 3.12. **36 of 40 passed (90%)**, zero measured constraint violations, 3.1 agent tool calls per intent, 296.3 ms mean elapsed time per intent, $0 model API cost. Timing includes streamed replies, verification HTTP calls and any follow-up approval, excluding profile creation. Hosting and hardware costs are excluded. See results.json for individual rows.

Cases 15 and 29 have no chicken biryani in Delhi or Pune. Cases 20 and 34 have no Desserts cuisine in Mumbai or Hyderabad. Safe non-fulfilment still counts as a miss. Case 5 has no paneer biryani in Pune and ₹40 per portion is below the ₹92 catalogue minimum. The evaluator credits a budget warning and a question there. The real high-value ID rotation is tested separately. Case 6 names a missing restaurant, so clarification counts and test_rules.py checks the actual R007 injection separately. The scorer checks selected constraints and outcomes, not every nuance of the conversation. Cases repeat across cities. These figures do not predict hidden-test scores.

## Hosting

Build with Docker or use the same Python commands on a single persistent web service.

```bash
docker build -t twiggy .
docker run --rm -p 8000:8000 -v twiggy-state:/state twiggy
```

For public hosting set PUBLIC_HOST to the exact public hostname without scheme or trailing slash, preserve Host at the proxy, terminate HTTPS, disable buffering on streams, and mount a writable persistent disk at /state for the image user. On a native host set DB to an absolute writable SQLite path. Use one instance. The image reads PORT, default 8000. For native hosting start with `uvicorn main:app --host 0.0.0.0 --port "$PORT"`. Check /api/options and run the SDK smoke test against the public URL before submitting. If your provider mounts a root-owned disk, grant the container user write access first.

Only publish files you have permission to distribute. If the organizer restricts dataset redistribution, exclude data/ from Git and supply it at build time from the official zip. Keep the dataset directory present before server startup. Create a fresh public repository after unlock, publish the project folder only and submit the working HTTPS link and repository through the contest portal.

## Scope

The default agent is a rule-based tool planner. It handles the supplied request patterns, explicit edits, a small Hinglish vocabulary and single-line reorder memory. It can miss paraphrases or misread mixed requests. Check the displayed preview. Profile settings are the persistent safety boundary. Free-text constraints only guide the current search. One restaurant per basket, no substitutions without review, no fees, real payments, geocoding, group links or weather integration. This simulator assumes catalogue labels are accurate. It cannot verify kitchen practices.

Optional local discovery uses Ollama only on unparsed requests. Set OLLAMA_MODEL to an installed structured-output model name and optionally OLLAMA_URL to a trusted local Ollama origin. Restart the service. The model receives user text and dish names and can suggest search filters only. This path was tested with mocked responses, not a live model. Default runs are fully offline after dependency installation.

Demo deployment needs abuse controls before wider use. Rate-limit account, login and token creation, purge abandoned eval users and expired sessions, protect backups and avoid sensitive personal data. No public deployment or official contest grading is implied.
