# Twiggy Genie MCP Server

The official Python MCP SDK Streamable HTTP server is mounted inside the FastAPI backend at:

```
http://localhost:8000/mcp
```

## Authentication
All `/mcp` requests require a per-user Bearer JWT token obtained from either:
- `POST /api/auth/signup` or `POST /api/auth/login`
- `POST /api/eval/token` (fresh evaluator user per request)

Pass the header:
```
Authorization: Bearer <token>
```

## Exposed Tools (8)
1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

## Connecting with MCP Inspector
```bash
npx @modelcontextprotocol/inspector
```
- Transport Type: `Streamable HTTP`
- URL: `http://localhost:8000/mcp`
- Request Header: `Authorization: Bearer <YOUR_JWT_TOKEN>`
