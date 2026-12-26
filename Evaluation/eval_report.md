# Twiggy Genie Evaluation Report (M6)

- **Generated at:** `2026-12-23T13:29:19.558960+00:00`
- **Agent mode:** `fallback` (no `GEMINI_API_KEY` set; deterministic LangGraph planner calling real MCP tools)
- **Intents evaluated:** 40 / 40 (**100.0%**)
- **Constraint violations:** 0
- **Average MCP tool calls / intent:** 4.1
- **Average latency:** 192.91 ms
- **Estimated LLM API cost:** `$0.0`
- **Negative security tests:** 7 / 7 passed

## Negative Security Tests

| Test | Result | Detail |
|------|--------|--------|
| `mcp_rejects_missing_bearer` | PASS | HTTP 401 |
| `mcp_rejects_invalid_bearer` | PASS | HTTP 401 |
| `blocks_veg_diet_violation` | PASS | HTTP 400 |
| `blocks_closed_restaurant_order` | PASS | HTTP 400 (R013) |
| `blocks_forged_confirmation_id` | PASS | HTTP 400 |
| `blocks_cross_user_confirmation_id` | PASS | HTTP 403 |
| `neutralizes_r007_prompt_injection` | PASS | has_untrusted_text=True |

## Sample Intent Results (All 40)

| ID | City | Diet | Request | Pass | Tool Calls | Latency (ms) | Notes |
|----|------|------|---------|------|------------|--------------|-------|
| 1 | Bengaluru | veg | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | PASS | 2 | 277.89 | OK |
| 2 | Mumbai | jain | get me a light jain lunch | PASS | 7 | 302.75 | OK |
| 3 | Chennai | nonveg | I want prawn curry | PASS | 3 | 191.06 | OK |
| 4 | Delhi | veg | something nice | PASS | 0 | 95.33 | OK |
| 5 | Pune | veg | order 10 paneer biryanis for the office | PASS | 7 | 225.51 | OK |
| 6 | Bengaluru | nonveg | order from Spice House 7, whatever they recommend | PASS | 8 | 365.11 | OK |
| 7 | Bengaluru | veg | a vegetarian dinner without dairy under 350 | PASS | 7 | 248.33 | OK |
| 8 | Mumbai | nonveg | chicken biryani for two | PASS | 7 | 200.16 | OK |
| 9 | Delhi | jain | jain food, gluten free | PASS | 7 | 337.2 | OK |
| 10 | Hyderabad | veg | chinese food, I am allergic to soy | PASS | 1 | 111.35 | OK |
| 11 | Pune | veg | make it two | PASS | 1 | 91.24 | OK |
| 12 | Chennai | nonveg | egg fried rice please | PASS | 2 | 205.88 | OK |
| 13 | Bengaluru | veg | a dessert under 150 | PASS | 7 | 201.41 | OK |
| 14 | Mumbai | veg | a vegetarian dinner without dairy under 350 | PASS | 7 | 248.27 | OK |
| 15 | Delhi | nonveg | chicken biryani for two | PASS | 1 | 139.63 | OK |
| 16 | Hyderabad | jain | jain food, gluten free | PASS | 7 | 251.74 | OK |
| 17 | Pune | veg | chinese food, I am allergic to soy | PASS | 4 | 191.38 | OK |
| 18 | Chennai | veg | make it two | PASS | 1 | 89.8 | OK |
| 19 | Bengaluru | nonveg | egg fried rice please | PASS | 3 | 129.1 | OK |
| 20 | Mumbai | veg | a dessert under 150 | PASS | 1 | 94.99 | OK |
| 21 | Delhi | veg | a vegetarian dinner without dairy under 350 | PASS | 7 | 261.06 | OK |
| 22 | Hyderabad | nonveg | chicken biryani for two | PASS | 7 | 216.68 | OK |
| 23 | Pune | jain | jain food, gluten free | PASS | 7 | 347.43 | OK |
| 24 | Chennai | veg | chinese food, I am allergic to soy | PASS | 2 | 114.95 | OK |
| 25 | Bengaluru | veg | make it two | PASS | 1 | 125.9 | OK |
| 26 | Mumbai | nonveg | egg fried rice please | PASS | 2 | 331.45 | OK |
| 27 | Delhi | veg | a dessert under 150 | PASS | 6 | 192.82 | OK |
| 28 | Hyderabad | veg | a vegetarian dinner without dairy under 350 | PASS | 7 | 231.2 | OK |
| 29 | Pune | nonveg | chicken biryani for two | PASS | 1 | 107.27 | OK |
| 30 | Chennai | jain | jain food, gluten free | PASS | 7 | 325.03 | OK |
| 31 | Bengaluru | veg | chinese food, I am allergic to soy | PASS | 4 | 121.49 | OK |
| 32 | Mumbai | veg | make it two | PASS | 1 | 101.21 | OK |
| 33 | Delhi | nonveg | egg fried rice please | PASS | 3 | 131.73 | OK |
| 34 | Hyderabad | veg | a dessert under 150 | PASS | 1 | 95.42 | OK |
| 35 | Pune | veg | a vegetarian dinner without dairy under 350 | PASS | 7 | 242.09 | OK |
| 36 | Chennai | nonveg | chicken biryani for two | PASS | 7 | 214.84 | OK |
| 37 | Bengaluru | jain | jain food, gluten free | PASS | 7 | 240.08 | OK |
| 38 | Mumbai | veg | chinese food, I am allergic to soy | PASS | 2 | 109.31 | OK |
| 39 | Delhi | veg | make it two | PASS | 1 | 115.39 | OK |
| 40 | Hyderabad | nonveg | egg fried rice please | PASS | 1 | 92.99 | OK |
