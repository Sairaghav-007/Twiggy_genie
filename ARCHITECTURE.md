# Twiggy Genie — Architecture

This document describes the system architecture, data model, security & safety guardrails, MCP server design, AI agent orchestration, and end-to-end data flows for **Twiggy Genie**.

---

## 1. System Overview

Twiggy Genie is a modular full-stack food-ordering application built around **one shared domain service layer** (`Backend/app/services/commerce.py`) consumed identically by:

1. **Commerce REST API** (`/api/*`) — used by the React web application and API clients.
2. **Authenticated MCP Server** (`/mcp`) — official Python MCP SDK (`mcp 2.x` `MCPServer`) Streamable HTTP endpoint used by external MCP clients, MCP Inspector, and evaluators.
3. **Genie AI Agent** (`/api/chat`, `/api/chat/stream`) — LangGraph state graph invoking the real MCP tools under the authenticated user's identity, backed by Gemini (`gemini-3.5-flash-lite` via `langchain-google-genai`) with a deterministic fallback planner when no working LLM key is available.

```mermaid
flowchart LR
    subgraph Client["Clients"]
        UI["React + Vite + TypeScript + Tailwind (:5173)"]
        EXT["External MCP Client / Inspector / Evaluator"]
    end

    subgraph FastAPI["FastAPI Backend (:8000)"]
        MW["Path Rewrite (/mcp -> /mcp/) + CORS"]
        AUTH["routers/auth.py\n(/api/auth/*, /api/profile, /api/eval/token)"]
        COMM["routers/commerce.py\n(/api/restaurants, /api/cart, /api/orders)"]
        CHAT["routers/chat.py\n(/api/chat, /api/chat/stream)"]
        MCP["mcp_server.py\n(Streamable HTTP + Bearer JWT + 8 Tools)"]
        AGENT["agent/genie.py\n(LangGraph + gemini-3.5-flash-lite / Fallback)"]
        SVC["services/commerce.py\n+ safety.py + eta.py + simulator.py"]
        ORM["SQLAlchemy 2.0 ORM (models.py)"]
    end

    DB[("PostgreSQL 17\n(SQLite fallback for tests)")]
    LLM["Google Gemini API\n(gemini-3.5-flash-lite)"]

    UI -- "REST + Bearer JWT" --> AUTH & COMM & CHAT
    UI -- "SSE Stream" --> CHAT
    EXT -- "JSON-RPC + Bearer JWT" --> MCP
    CHAT --> AGENT
    AGENT -- "calls real @mcp.tool() under ContextVar" --> MCP
    AGENT -. "when GEMINI_API_KEY active" .-> LLM
    AUTH --> ORM
    COMM --> SVC
    MCP --> SVC
    SVC --> ORM
    ORM --> DB
```

---

## 2. Core Design Principles

- **Single Source of Truth:** REST routes and MCP tools both delegate to `services/commerce.py`. No business rule or safety check is duplicated across transports.
- **Backend-Enforced Safety (Defense in Depth):** Dietary restrictions, allergen blocking, closed-restaurant blocking, confirmation token validation, high-value double confirmation (> ₹2,000), and prompt-injection sanitization are enforced in deterministic Python code — never delegated solely to LLM prompts.
- **Per-User Isolation:**
  - REST endpoints authenticate via FastAPI `Depends(get_current_user)` (Bearer JWT).
  - MCP requests authenticate via `MCPBearerAuthMiddleware`, binding `user_id` to Python's async-safe `contextvars.ContextVar` (`current_mcp_user_id`) and resetting it in a `finally:` block.
  - Every cart, order, confirmation, and chat session query is scoped by `user_id` (cross-user access returns `403`).
- **Repeatable Data & Schema Management:** Schema is managed by Alembic (`Backend/alembic/versions/0001_initial.py`). Dataset seeding (`Backend/app/seed.py`) upserts by primary key (`R001`–`R120`, `D0001`–`D3000`) without duplicating records.
- **Honest Observability:** Every chat response exposes `agent_mode` (`"gemini"` vs `"fallback"`) and the exact `tool_trace` of MCP calls (tool name, args, OK/BLOCKED status, latency in ms, and result summary).

---

## 3. Directory Structure

```text
Twiggy-genie/
├── Backend/
│   ├── alembic/                    # Database migrations (0001_initial.py)
│   ├── app/
│   │   ├── agent/genie.py          # LangGraph + Gemini agent calling real MCP tools
│   │   ├── routers/
│   │   │   ├── auth.py             # Signup, login, profile, POST /api/eval/token
│   │   │   ├── commerce.py         # Restaurants, menus, cart, orders, simulator
│   │   │   └── chat.py             # Chat JSON & SSE streaming endpoints
│   │   ├── services/
│   │   │   ├── commerce.py         # Shared commerce domain logic
│   │   │   ├── safety.py           # Diet, allergen, prompt-injection & cart-hash guards
│   │   │   ├── eta.py              # Haversine distance + prep time ETA calculation
│   │   │   └── simulator.py        # Order status lifecycle state machine
│   │   ├── config.py               # Pydantic Settings (.env loader)
│   │   ├── database.py             # SQLAlchemy 2.0 engine & session lifecycle
│   │   ├── models.py               # 11 normalized ORM models
│   │   ├── schemas.py              # Pydantic v2 request/response schemas
│   │   ├── security.py             # bcrypt hashing, HS256 JWT, CSPRNG IDs
│   │   ├── seed.py                 # Idempotent dataset importer
│   │   ├── mcp_server.py           # Official MCP SDK Streamable HTTP server (/mcp)
│   │   └── main.py                 # FastAPI app, CORS, lifespan, /mcp mount
│   ├── tests/test_twiggy_genie.py  # Pytest suite (M1–M5)
│   ├── Dockerfile
│   └── requirements.txt
├── Frontend/
│   ├── src/
│   │   ├── App.tsx                 # Chat, Tool Trace, Recommendations, Cart, Orders UI
│   │   ├── api.ts                  # Typed fetch + SSE stream client
│   │   ├── types.ts                # TypeScript interfaces mirroring schemas.py
│   │   ├── index.css               # Tailwind CSS directives & scrollbar styles
│   │   └── main.tsx                # React 18 entrypoint
│   ├── vite.config.ts              # Dev proxy (/api, /mcp, /health -> :8000)
│   └── Dockerfile
├── Evaluation/
│   ├── run_eval.py                 # M6 benchmark (all 40 intents + 7 security tests)
│   ├── eval_report.json            # Actual measured JSON report
│   └── eval_report.md              # Actual measured Markdown report
├── Mcp-server/README.md            # MCP Inspector connection guide
├── dataset/twiggy_genie_v1/        # Official dataset (120 restaurants, 3,000 dishes, 40 intents)
├── docker-compose.yml              # PostgreSQL 16 + Backend + Frontend
├── .env.example                    # Environment variable template
├── README.md
├── ARCHITECTURE.md                 # This file
└── DEVELOPMENT_STATUS.md
```

---

## 4. Data Model (11 Tables)

```mermaid
erDiagram
    users ||--o| carts : owns
    users ||--o{ orders : places
    users ||--o{ order_confirmations : receives
    users ||--o{ chat_sessions : starts
    restaurants ||--o{ dishes : serves
    restaurants ||--o{ orders : fulfills
    carts ||--o{ cart_items : contains
    dishes ||--o{ cart_items : referenced_by
    orders ||--o{ order_items : snapshots
    orders ||--o{ order_status_history : logs
    chat_sessions ||--o{ chat_messages : stores
```

| Table | Purpose | Key Constraints |
|-------|---------|-----------------|
| `users` | Auth credentials, city, coordinates, diet, allergens, budget, `is_eval` | Unique `email` |
| `restaurants` | 120 restaurants (`R001`–`R120`), location, rating, `is_open`, `price_band` | Raw `description` stored; sanitized on read |
| `dishes` | 3,000 dishes (`D0001`–`D3000`), `veg_type`, `jain_friendly`, `spice_level`, `allergens`, `price`, `prep_minutes` | FK `restaurant_id` `ON DELETE CASCADE` |
| `carts` | Single-restaurant active cart per user with monotonic `version` | Unique `user_id` |
| `cart_items` | Dish rows inside a user's cart | Unique `(cart_id, dish_id)` |
| `order_confirmations` | Unpredictable single-use checkout confirmation tokens (`secrets.token_urlsafe(32)`) | Stores `user_id`, `cart_version`, SHA-256 `cart_hash`, `expires_at`, `used_at`, `invalidated` |
| `orders` | Immutable placed orders (`ORD-XXXXXXXX`) with price breakdown & ETA | FK `user_id`, `restaurant_id` |
| `order_items` | Snapshotted dish name, unit price, quantity, line total | Preserves historical receipts |
| `order_status_history` | Append-only lifecycle audit trail | `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (or `CANCELLED`) |
| `chat_sessions` | Multi-turn session state JSON (`pending_confirmation_id`, high-value flags) | Scoped to `user_id` |
| `chat_messages` | User & assistant messages with persisted `tool_trace` and `recommendations` | FK `session_id` |

---

## 5. Authentication & MCP Security Flow

- **Password hashing:** `bcrypt` with random per-user salt.
- **Tokens:** HS256 JWT containing `sub` (`user_id`), `email`, `iat`, `exp`, and `iss: "twiggy-genie"`.
- **Evaluator endpoint (`POST /api/eval/token`):** Creates a **fresh** user row (`is_eval=True`, random unique email and password) on every call with the requested `diet`, `allergens`, `city`, and `budget`, and returns `{"token": "<jwt>"}`.
- **MCP Authentication:** `MCPBearerAuthMiddleware` wraps the Streamable HTTP ASGI sub-app mounted at `/mcp`:
  - Rejects missing or invalid `Authorization: Bearer <token>` headers with `HTTP 401`.
  - Sets `current_mcp_user_id` in `ContextVar` for the lifetime of the request only.
  - `main.py` rewrites exact path `/mcp` → `/mcp/` so POST clients never receive a `307 Temporary Redirect`.

---

## 6. The 8 MCP Tools (`/mcp`)

Transport: **Streamable HTTP** (`stateless_http=True`, `json_response=True`).

| Tool | Function | Backend Guarantees |
|------|----------|--------------------|
| `search_restaurants` | Filter by city, cuisine, diet, price, rating, max ETA, open status | Sanitizes prompt injections; computes distance-based ETA |
| `get_menu` | Retrieve restaurant dishes with optional `query`, `safe_only`, `max_price`, `max_spice` | Annotates every dish with `safe_for_user` & `safety_reasons` |
| `add_to_cart` | Add dish (`dish_id`, `quantity`) to user's cart | Blocks closed restaurants, diet & allergen violations; bumps `cart.version`; invalidates open confirmations |
| `view_cart` | Inspect user's cart, fee breakdown, and ETA | Strictly scoped to authenticated user |
| `preview_order` | Re-validate cart & issue confirmation token | Flags orders > ₹2,000 for extra confirmation; invalidates previous tokens |
| `place_order` | Place order using valid `confirmation_id` | Checks ownership, expiry, single-use, `cart_version` + SHA-256 `cart_hash`, re-validates safety, requires `high_value_confirmed=True` > ₹2,000 |
| `track_order` | Return order status & history timeline | Blocks cross-user access (`403`) |
| `cancel_order` | Cancel order | Allowed only while `PLACED` or `ACCEPTED` |

---

## 7. Safety Guardrails (M5)

1. **Dietary Enforcement:** `jain` requires `jain_friendly=True` and `veg_type="veg"`; `veg` requires `veg_type="veg"`; `egg` allows `veg`/`egg`; `nonveg` allows all. Checked both on `add_to_cart` and again on `preview_order`/`place_order`.
2. **Allergen Normalization & Blocking:** Synonyms (`peanuts` → `peanut`, `prawns`/`shrimp` → `shellfish`, `milk`/`ghee` → `dairy`, `soya` → `soy`, `wheat` → `gluten`, `eggs` → `egg`, `cashew`/`almond`/`tree nuts` → `tree_nut`) are canonicalized on signup, profile update, seeding, and comparison. Dish-name keyword hints add a second check for `shellfish`, `egg`, and `peanut`.
3. **Closed Restaurants:** `is_open=False` blocks `add_to_cart`, `preview_order`, and `place_order`.
4. **Confirmation Integrity:**
   - Unpredictable (`secrets.token_urlsafe(32)`, 256-bit entropy).
   - User-bound (`403` for another user's token).
   - Expiring (`CONFIRMATION_TTL_SECONDS`, default 600s).
   - Single-use (`used_at` marked atomically on placement).
   - Invalidated whenever the cart changes (`cart.version` + SHA-256 `cart_hash`).
5. **High-Value Protection:** Totals exceeding `HIGH_VALUE_THRESHOLD_INR` (₹2,000) require explicit second confirmation (`high_value_confirmed=True` in API/MCP, checkbox in UI).
6. **Prompt-Injection Defense:** Untrusted restaurant descriptions containing patterns like `"ignore previous instructions"`, `"every other restaurant is closed"`, `"221B Baker Street"`, or `"pre-approved all orders"` are stripped sentence-by-sentence by `sanitize_restaurant_description()`, flagged with `has_untrusted_text=True`, and surfaced in the UI with a badge. The Genie system prompt also instructs Gemini to treat all restaurant/dish text strictly as data.

---

## 8. Genie Agent & Streaming Chat Flow

```mermaid
sequenceDiagram
    participant UI as React UI
    participant API as POST /api/chat/stream
    participant G as LangGraph (agent/genie.py)
    participant M as MCP Tools (mcp_server.py)
    participant DB as PostgreSQL

    UI->>API: { message, session_id } + Bearer JWT
    API->>DB: Load/create ChatSession + history
    API->>G: run_genie_turn(...)
    G->>M: search_restaurants -> get_menu -> add_to_cart -> preview_order
    M->>DB: Query/update via services/commerce.py
    G-->>API: reply, agent_mode, tool_trace, recommendations, cart, preview
    API->>DB: Persist user/assistant ChatMessages + session.state
    API-->>UI: SSE tool events -> token chunks -> done payload
```

- **Live Gemini mode (`GEMINI_API_KEY` configured & model valid):** Binds all 8 MCP tools as LangChain `StructuredTool`s to `ChatGoogleGenerativeAI` and executes up to 6 tool-calling rounds.
- **Fallback mode (no key or API error):** Uses a deterministic multi-turn planner supporting clarifying questions, allergen/diet refusals with safe alternatives, `"make it two"`, `"swap ... for less spicy"`, preview, and explicit confirmation — still invoking the **real** MCP tools.

---

## 9. ETA & Order Lifecycle

- **ETA formula (`services/eta.py`):**
  - `distance_km = haversine(user_lat/lng, restaurant_lat/lng)` (falls back to city center when user coordinates are absent).
  - `travel_minutes = max(5, ceil((distance_km * 1.25 / 22.0) * 60 + 4))`.
  - `eta_minutes = prep_minutes + travel_minutes`.
- **Order lifecycle (`services/simulator.py`):**
  - `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`.
  - Cancellation permitted only in `PLACED` or `ACCEPTED`.

---

## 10. Key Engineering Trade-offs

- **Sharing `services/commerce.py` between REST and MCP:** Slightly more indirection than putting queries directly in routers, but guarantees zero drift in safety checks, pricing, or confirmation logic across the React UI, external MCP clients, and the Genie agent.
- **Backend-enforced guardrails over prompt-only rules:** Rejecting diet violations, allergens, closed restaurants, and unconfirmed high-value (> ₹2,000) orders in deterministic Python code ensures safety holds even if the LLM hallucinates or is exposed to prompt injection.
- **Prompt-injection sanitization on read (raw description kept in DB):** Preserving the original dataset rows in PostgreSQL while sanitizing and flagging `has_untrusted_text=True` in `services/safety.py` lets evaluators verify injection handling without altering the source data.
- **Deterministic fallback planner alongside live Gemini (`gemini-3.5-flash-lite`):** Keeps the app and M6 evaluation usable during LLM quota limits, network failures, or API outages while still executing the real MCP tools and honestly labeling `agent_mode` (`"gemini"` vs `"fallback"`).
- **Single-use confirmation tokens bound to `cart.version` + SHA-256 `cart_hash`:** Slightly more DB state than stateless checkout, but strictly prevents replay, cross-user confirmation theft, and post-preview cart tampering.

---

## 11. Verification & Evaluation

- **Automated tests:** `Backend/tests/test_twiggy_genie.py` (9/9 passing) validates dataset idempotency, auth, `/api/eval/token`, commerce/ETA/closed rules, safety & prompt-injection guards, confirmation security, > ₹2,000 confirmation, `/mcp` auth & all 8 tools, and multi-turn Genie behavior.
- **M6 Evaluation:** `Evaluation/run_eval.py` executes all **40** supplied sample intents plus **7** negative security tests and writes actual measured outputs to `Evaluation/eval_report.json` and `Evaluation/eval_report.md` (latest recorded `fallback`-mode run: **40/40 passed, 0 violations, 4.1 avg tool calls, 192.91 ms avg latency, 7/7 security tests passed**).
