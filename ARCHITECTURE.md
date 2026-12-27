# Architecture and trade-offs

~~~mermaid
flowchart TD
    Web[Browser] --> Chat[FastAPI chat stream]
    Chat --> Parser[Local interpreter or Groq extraction]
    Parser --> Controller[Conversation controller]
    Controller --> Client[Python SDK client]
    Client --> MCP[Bearer-authenticated /mcp]
    Inspector[External MCP client] --> MCP
    MCP --> Commerce[Commerce functions]
    REST[REST adapter] --> Commerce
    Commerce --> DB[(SQLite or PostgreSQL)]
    Commerce --> Catalogue[Read-only JSON indices]
    DB --> Events[Status SSE]
    Events --> Web
~~~

### Data model

~~~mermaid
erDiagram
    USERS ||--o{ TOKENS : authenticates
    USERS ||--o{ QUOTES : previews
    USERS ||--o{ ORDERS : owns
    RESTAURANTS ||--|{ DISHES : serves
~~~

users stores a scrypt password verifier, profile, cart map by dish ID, monotonically increasing cart version, effective constraints and pending chat action. tokens stores a digest, owner and expiry. quotes contains a digest of the opaque confirmation, owner, exact serialized basket, stage and expiry. The controller retains the current raw pending handle in the user row so the database file must be protected. orders has a unique quote digest, immutable basket, creation timestamp and optional cancellation timestamp. Catalogue data is indexed in memory from the original JSON at startup. Descriptions are omitted on ingestion.

### Transaction invariants

Every commerce request takes its identity from request context. A SQLite BEGIN IMMEDIATE transaction serializes competing changes, including reads for simplicity. A failed edit rolls back before any invalidation. A successful edit deletes active previews and clears pending consent. A changed profile invalidates consent. Incompatible changes require a second request with the reviewed cart version. The switch and pair operations validate the candidate basket inside the same transaction as the edit. Placement checks current eligibility, stage, expiry, owner and a fresh snapshot, then inserts an order, consumes the preview and empties the basket in one transaction. This prevents duplicate orders even if two tasks race. Network retries after a lost receipt require checking history.

### Search

The service filters each dish before ranking by ETA, rating, price and stable ID. Diet categories are nested from Jain to nonveg. A Jain item must also be marked veg. Exclusions accumulate and budgets tighten on basket edits. All prices are whole rupees because the source has no fractional prices. There are no fees. An allergy check only evaluates declared tags. The system cannot certify ingredients or cross-contact. Haversine travel uses a 6,371 km radius and 20 km/h. ETA is max prep time plus rounded-up travel minutes. is_open is the supplied snapshot. Delivery events derive from stored timestamps at 0, 10, 25, 50 and 80 seconds. Cancellation freezes progress before preparation. Replay uses the same clock calculation after restart.

### Conversation

Chat runs an official HTTP client against loopback on the same port and authenticates using the current session. It serializes turns within one process. A typed proposal can suggest filters but cannot provide an order identifier or approval. Clear edits and approval phrases follow deterministic branches. Preview references help reject stale button clicks. The streamed words are rendered from tool results. User text is displayed as text nodes. Cart buttons are REST clients of the same domain layer. Order SSE tracks the authenticated user only.

### Model and context boundaries

Genie consumes pending actions once and verifies the session digest. Direct social commands, edits, checkout and cancellation use local rules. A separate cache keyed by session digest and cart version stores up to 2,048 recent suggestion contexts for 15 minutes, including dish IDs, merchant, active filters, selected index, rank or substitution savings. A topic reset clears discovery context. Basket and profile constraints stay in storage. Changing the version invalidates references.

Free-form requests pass through a food vocabulary filter. The optional JSON request carries filtered tokens and prior dish names, prices and delivery times. No account, address, description, bearer token or preview handle is included in the model prompt. A strict Pydantic proposal supports discovery, refinement, clarification, referenced positions and ranking. References prompt a customer selection. Restrictions may tighten local limits. Pricing, authorization and eligibility remain with commerce. SSE separates provider status and usage from tool activity, displayed options, preview references and progressive reply text. A valid model result need not change the outcome. The browser polls visible basket versions and open history and uses SSE for the latest tracked order. Speech recognition fills an editable field without submitting.

### Persistence and scaling

Local SQLite remains the default. With DATABASE_URL the same queries use psycopg and a transaction-scoped PostgreSQL advisory lock in place of BEGIN IMMEDIATE. The startup migration marker is required. The [offline importer](migrate.py) checks exact row parity and owner relationships before commit. See [storage procedure](audit/DATABASE_PERSISTENCE.md). This remains a single-worker service. A global lock and a connection per transaction favor simplicity over throughput. Multi-worker use requires durable session context, distributed limits, pooling and concurrency review.
