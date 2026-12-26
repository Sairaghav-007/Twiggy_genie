# Development Status — Twiggy Genie

**Last updated:** 2026-12-23

## Completed Work
- **Dataset & Seeding:** Inspected `dataset/twiggy_genie_v1/` (120 restaurants, 3,000 dishes, 40 intents, 8 restaurants with prompt injections). Built repeatable idempotent importer (`Backend/app/seed.py`) preserving exact IDs (`R001`–`R120`, `D0001`–`D3000`).
- **M1 – Authentication:** Implemented signup, login, JWT auth, profile CRUD, allergen synonym normalization (`peanuts` → `peanut`, etc.), and exact `POST /api/eval/token` creating a fresh user per request.
- **M2 – Commerce:** Implemented restaurant search with cuisine/diet/price/rating/ETA filters, haversine distance ETA (`prep_minutes + travel_time`), menu retrieval, cart CRUD, closed-restaurant blocking, and order lifecycle simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
- **M3 – MCP Server:** Implemented official Python MCP SDK (`mcp 2.x` `MCPServer`) Streamable HTTP server at `/mcp` with per-user Bearer JWT auth and all 8 typed tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`).
- **M4 – Genie Agent:** Built LangGraph agent (`Backend/app/agent/genie.py`) supporting Gemini tool-calling (`GEMINI_API_KEY`) and a transparent deterministic fallback planner calling real MCP tools, with multi-turn state (`make it two`, `swap ... for less spicy`), clarifying questions, preview, and explicit confirmation.
- **M5 – Safety:** Enforced backend diet blocking, allergen blocking, closed-restaurant blocking, confirmation ID unpredictability/expiry/single-use/user-binding/cart-modification invalidation, > ₹2,000 extra confirmation, and prompt-injection sanitization for untrusted restaurant descriptions.
- **M6 – Evaluation:** Ran all 40 sample intents + 7 negative security tests via `Evaluation/run_eval.py`. Produced `Evaluation/eval_report.json` and `Evaluation/eval_report.md` (**40/40 passed, 0 violations, 7/7 security tests passed** in `fallback` mode).
- **Frontend:** Built React + Vite + TypeScript + Tailwind CSS UI (`Frontend/`) with Quick Start/Login/Signup, SSE streaming chat, expandable MCP tool-call trace, recommendation cards, live cart panel, order confirmation modal, and order tracking drawer. Production build verified (`0` TypeScript errors).
- **Infra & Migrations:** Added `ARCHITECTURE.md`, `docker-compose.yml` (PostgreSQL 16 + Backend + Frontend), `Backend/Dockerfile`, `Frontend/Dockerfile`, `.env.example`, and Alembic initial migration (`Backend/alembic/versions/0001_initial.py`).

## Verification Summary
- `Backend\venv\Scripts\pytest.exe Backend\tests\test_twiggy_genie.py -v` → **9 passed**
- `Backend\venv\Scripts\python.exe Evaluation\run_eval.py` → **40/40 intents passed, 0 violations, 7/7 security tests passed**
- `Frontend`: `npm run build` (`tsc -b && vite build`) → **Succeeded (0 errors)**

## Known Notes / Pending Optional Steps
- `GEMINI_API_KEY` is not set in the current environment, so live Gemini LLM calls have not been executed yet (the agent transparently runs in `fallback` mode using real MCP tools). Add `GEMINI_API_KEY` to `.env` to evaluate live Gemini mode.
- Docker daemon was not running on this host during development, so PostgreSQL was configured via `docker-compose.yml` and Alembic while local tests ran against SQLite. Start Docker Desktop and run `docker compose up --build` to run against PostgreSQL 16.
