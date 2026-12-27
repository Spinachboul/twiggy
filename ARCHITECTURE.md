# Architecture and design tradeoffs

## One service and two callers

An external assistant speaks MCP Streamable HTTP at /mcp. FastAPI serves the browser and JSON API. The chat worker calls the same FastMCP registry through server.call_tool. This avoids a second HTTP round trip and keeps validation in the SDK. Direct REST calls and MCP tools converge on commerce.py. The browser never opens the database.

The catalogue is read once per process into ID dictionaries. The query scans 3,000 dishes. This is cheap enough for the demo and preserves IDs. Drop every description before exposing a record. Restaurant and dish names are treated as text. The interface uses textContent. No untrusted description enters the optional model.

## Persistence

| Relation | Contents | Read/write rule |
|---|---|---|
| users | Profile, salted password hash or anonymous evaluation identity, cart JSON, latest preview and expiry | One row per account |
| sessions | SHA-256 digest of random bearer, user ID, expiry | Resolve identity from header |
| orders | Random ID, owner, receipt snapshot, creation timestamp, cancelled flag | Always filter by owner |

JSON works here because each basket is read and replaced as one unit. A snapshot keeps old receipts independent of later profile or catalogue changes. SQLite BEGIN IMMEDIATE serializes the check and write. Exceptions roll back the transaction. A separate database server would become useful with multiple replicas, reporting needs or high write contention. For that migration, lock the user row during checkout and retain the same tool contracts.

## Safety invariants

1. Middleware resolves the session into a request-scoped ContextVar. Tool arguments have no user ID. Sign-out revokes every session for the current account.
2. Search limits by city, open flag, diet, allergens and constraints. Veg means veg only. Jain adds jain_friendly. Eggetarian accepts veg and egg. Nonveg allows all three types. Integer prices are rupees. The profile budget is a hard ceiling.
3. Receipt reconstruction uses the catalogue, never prices supplied by a client. It checks all items, one restaurant, quantities and the total. Invalid edits roll back. Changing the profile clears the basket.
4. New previews overwrite older IDs. Edits remove the ID. Declining through chat revokes its submitted ID. Placement checks owner, equality, time and cart inside one transaction. Above ₹2,000 the first approval rotates the ID and creates no order. Final placement writes a snapshot and clears the cart and ID atomically. External MCP clients must collect human consent. A server-issued ID proves a preview occurred, not who clicked yes.
5. Each tool invocation is transactional. A complete chat turn spans multiple calls. Concurrent tabs can invalidate each other’s previews. A single instance with an immutable catalogue is assumed.

## Timing and memory

Coordinates provided in the profile define the destination. Otherwise the city average of restaurant coordinates is a reproducible proxy. The short-distance equirectangular approximation scales longitude by cosine latitude. Travel minutes are distance in km times two, rounded up, assuming 30 km/h. Dishes cook in parallel. Cart ETA is the slowest dish. The dataset is_open flag takes precedence over textual hours.

Order state advances every 15 seconds, independently of the displayed real-world ETA. The first 30 seconds permit cancellation. Elapsed time drives the state, so restarting the service needs no job recovery. A one-second SSE loop sends changes to authenticated fetch clients. Chat separately streams newline-delimited JSON after tool execution, with a trace then incremental words. These are generated templates, not live model tokens.

The cart carries multi-turn state, the browser carries the pending ticket, and the latest order provides limited memory. There is no vector store or persisted transcript. Log back in to retrieve your basket. Ask for a fresh preview after a reload.
