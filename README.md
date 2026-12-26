# Twiggy Genie

AI-powered food ordering application built with **FastAPI**, **PostgreSQL 17** (with SQLite fallback for tests), **Official Python MCP SDK (Streamable HTTP)**, **LangGraph + Gemini API (`gemini-3.5-flash-lite`)**, and **React + Vite + TypeScript + Tailwind CSS**.

---

## Architecture

See [`ARCHITECTURE.md`](ARCHITECTURE.md) for full architecture diagrams, ER diagram, data flows, MCP security design, and safety guardrails.

1. **Commerce API (`Backend/app/routers/auth.py`, `Backend/app/routers/commerce.py`)**
   - JWT authentication, signup, login, user profiles (diet, allergens, city, budget, address).
   - Evaluator endpoint `POST /api/eval/token` creating a fresh user per request.
   - Restaurant search (city, cuisine, diet, price, rating, distance-based ETA), menu retrieval, cart CRUD, order preview/placement, cancellation, and status lifecycle simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
2. **Authenticated MCP Server (`Backend/app/mcp_server.py`)**
   - Mounted at `/mcp` using the official Python MCP SDK (`mcp 2.x` `MCPServer`, Streamable HTTP).
   - Per-user Bearer JWT middleware (`401 Unauthorized` when missing or invalid).
   - Exposes all 8 required typed tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
3. **Genie AI Agent (`Backend/app/agent/genie.py`) & Chat API (`Backend/app/routers/chat.py`)**
   - LangGraph state graph calling the real MCP tools.
   - Uses **Gemini** (`langchain-google-genai`) when `GEMINI_API_KEY` is set in `.env`.
   - Uses a transparent deterministic LangGraph planner (`agent_mode: "fallback"`) when `GEMINI_API_KEY` is not set, still invoking the exact same real MCP tools.
   - SSE streaming endpoint `POST /api/chat/stream` emitting live tool-call traces and response chunks.
4. **React Frontend (`Frontend/`)**
   - Quick Start (eval-style profile), Login, and Signup.
   - Streaming chat UI with expandable **MCP Tool Trace**, inline restaurant/dish recommendation cards, live cart panel with quantity/tax/delivery breakdown, explicit confirmation modal (with extra ₹2,000 high-value confirmation), and order tracking drawer with simulator advance button.

---

## Dataset

Uses the extracted official Twiggy dataset directly from `dataset/twiggy_genie_v1/`:
- **120 restaurants** (`R001`–`R120`, 111 open / 9 closed, 6 cities)
- **3,000 dishes** (`D0001`–`D3000`)
- **40 sample intents** (`intents.json`)

Idempotent importer:
```bash
Backend\venv\Scripts\python.exe -m app.seed
```

---

## Quick Start

### Option 1: Docker Compose (PostgreSQL + Backend + Frontend)
```bash
cp .env.example .env
# Optional: set GEMINI_API_KEY in .env to enable live Gemini LLM mode
docker compose up --build
```
- Backend API & Swagger docs: `http://localhost:8000/docs`
- MCP Endpoint (Streamable HTTP): `http://localhost:8000/mcp`
- Frontend UI: `http://localhost:5173`

### Option 2: Local Development (Windows PowerShell)
```powershell
# 1. Create .env from template and set DATABASE_URL + GEMINI_API_KEY + JWT_SECRET_KEY
Copy-Item .env.example .env

# 2. Apply migrations, seed dataset, and start Backend + MCP Server
cd Backend
.\venv\Scripts\alembic.exe upgrade head
.\venv\Scripts\python.exe -m app.seed
.\venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload

# 3. Install & start Frontend (in another terminal)
cd Frontend
npm install
npm run dev
```

---

## Database Migrations (Alembic)
```powershell
cd Backend
.\venv\Scripts\alembic.exe upgrade head
```

---

## Connecting to MCP (`/mcp`)

Get a Bearer token from `POST /api/eval/token`:
```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Chennai","budget":500}'
```

Connect using **MCP Inspector**:
```bash
npx @modelcontextprotocol/inspector
```
- Transport: `Streamable HTTP`
- URL: `http://localhost:8000/mcp`
- Header: `Authorization: Bearer <token>`

---

## Key API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/auth/signup` | Register a new user with diet/allergens/city/budget |
| `POST` | `/api/auth/login` | Login and receive JWT bearer token |
| `GET` | `/api/auth/me` | Current user profile |
| `PUT` | `/api/profile` | Update user profile |
| `POST` | `/api/eval/token` | Create fresh evaluator user & return `{ "token": "..." }` |
| `GET` | `/api/restaurants` | Search restaurants (city, cuisine, diet, price, rating, ETA) |
| `GET` | `/api/restaurants/{id}/menu` | Get menu with safety flags & ETA |
| `GET` / `DELETE` | `/api/cart` | View or clear cart |
| `POST` | `/api/cart/items` | Add dish (enforces diet, allergens, open status) |
| `PUT` / `DELETE` | `/api/cart/items/{dish_id}` | Update quantity or remove item (invalidates confirmations) |
| `POST` | `/api/orders/preview` | Validate cart & issue unpredictable single-use `confirmation_id` |
| `POST` | `/api/orders` | Place order (requires valid `confirmation_id` + high-value flag > ₹2,000) |
| `GET` | `/api/orders` / `/api/orders/{id}` | List or track orders |
| `POST` | `/api/orders/{id}/advance` | Advance order simulator status |
| `POST` | `/api/orders/{id}/cancel` | Cancel order (only `PLACED` / `ACCEPTED`) |
| `POST` | `/api/chat` | Genie AI chat turn (JSON) |
| `POST` | `/api/chat/stream` | Genie AI chat turn (SSE streaming + tool trace) |
| `POST` | `/mcp` | Official MCP Streamable HTTP endpoint (Bearer JWT auth) |

---

## Demo / Test Accounts

`seed.py` seeds only restaurants (`R001`–`R120`) and dishes (`D0001`–`D3000`) — no hardcoded demo passwords are committed. Create fresh isolated Bengaluru or Chennai accounts anytime via **Quick Start** in the UI or `POST /api/eval/token`:

```powershell
# Fresh Bengaluru veg user (blocks peanuts)
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/eval/token `
  -ContentType "application/json" `
  -Body '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'

# Fresh Chennai veg user (blocks peanuts)
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/eval/token `
  -ContentType "application/json" `
  -Body '{"diet":"veg","allergens":["peanuts"],"city":"Chennai","budget":500}'
```

You can also register a persistent email/password account (minimum 6-character password) on the **Signup** tab.

---

## Feature Status

- **8 Verified MCP Tools (`/mcp`, Streamable HTTP + Bearer JWT):** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- **Dual-Mode Genie Agent (`Backend/app/agent/genie.py`):** Runs live **Gemini** (`gemini-3.5-flash-lite`) tool-calling when `GEMINI_API_KEY` is configured and valid, and falls back transparently to a deterministic LangGraph planner (`agent_mode: "fallback"`) invoking the same real MCP tools if the API key is missing, rate-limited, or errors.
- **Safety Guardrails (M5):** Backend-enforced diet & allergen checks, closed-restaurant blocking, single-use expiring confirmation IDs invalidated on cart change, extra confirmation above ₹2,000, and prompt-injection sanitization.

---

## AI Usage Log

Antigravity IDE / AI engineering tools were used transparently during development to:
- Scaffold the FastAPI backend, SQLAlchemy ORM/Alembic schema, MCP server, React/Vite/Tailwind frontend, Docker Compose setup, pytest suite, and M6 evaluation script.
- Debug and fix the `search_restaurants` `city`-filter edge case in `Backend/app/services/commerce.py` (whitespace/empty `city` dropping the filter) and change optional MCP string parameters to plain `str = ""` in `Backend/app/mcp_server.py` for MCP Inspector compatibility.
- Fix the `**kwargs` LangChain tool wrapper schema bug in `Backend/app/agent/genie.py` by adding explicit Pydantic `args_schema` models and flat typed wrappers for all 8 MCP tools.
- Normalize list-based `AIMessage.content` blocks (`[{"type": "text", "text": "..."}]`) into plain text for `gemini-3.5-flash-lite` and add exception warning logging in `_run_gemini_agent()`.
- Fix markdown bullet-list rendering (`* ` / `- ` → `<ul><li>...</li></ul>`) in `Frontend/src/App.tsx`.

---

## Automated Tests & Evaluation Results (Actual Measured)

### Pytest (`Backend/tests/test_twiggy_genie.py`)
```powershell
Backend\venv\Scripts\pytest.exe Backend\tests\test_twiggy_genie.py -v
```
Result: **9 / 9 passed** (`M1`–`M5`, including `/mcp` auth & all 8 tools).

### M6 Evaluation (`Evaluation/run_eval.py`)
Generated files: [`Evaluation/eval_report.json`](Evaluation/eval_report.json) and [`Evaluation/eval_report.md`](Evaluation/eval_report.md).

- **Agent mode:** `fallback` (no `GEMINI_API_KEY` set in environment; deterministic LangGraph planner calling the real MCP tools)
- **Intents passed:** **40 / 40 (100.0%)**
- **Constraint violations:** **0**
- **Average MCP tool calls / intent:** **4.1**
- **Average latency:** **192.91 ms**
- **Estimated LLM API cost:** **$0.0** (fallback mode)
- **Negative security tests:** **7 / 7 passed**

> To run evaluation with live Gemini LLM calls, set `GEMINI_API_KEY` in `.env` and re-run `Backend\venv\Scripts\python.exe Evaluation\run_eval.py`.
