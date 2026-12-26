"""Comprehensive automated tests for Twiggy Genie (M1–M5)."""

import os
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

# Use isolated temporary SQLite database for tests
TEST_DB = BACKEND_DIR / "test_twiggy_genie.db"
if TEST_DB.exists():
    TEST_DB.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["AUTO_SEED"] = "true"
os.environ["GEMINI_API_KEY"] = ""

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Dish, OrderConfirmation, Restaurant, utcnow  # noqa: E402
from app.seed import seed_database  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    engine.dispose()
    if TEST_DB.exists():
        try:
            TEST_DB.unlink()
        except OSError:
            pass


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_seed_is_complete_and_idempotent(client):
    with SessionLocal() as db:
        assert db.query(Restaurant).count() == 120
        assert db.query(Dish).count() == 3000
        assert db.get(Restaurant, "R001") is not None
        assert db.get(Dish, "D0001") is not None
        # Repeat import should insert 0 duplicates
        summary = seed_database(db)
        assert summary["restaurants_inserted"] == 0
        assert summary["dishes_inserted"] == 0
        assert db.query(Restaurant).count() == 120
        assert db.query(Dish).count() == 3000


def test_m1_signup_login_and_profile(client):
    r = client.post(
        "/api/auth/signup",
        json={
            "email": "alice@example.com",
            "password": "StrongPassword123!",
            "full_name": "Alice",
            "address": "Indiranagar, Bengaluru",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["peanuts", "shellfish"],
            "budget": 600,
        },
    )
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["access_token"]
    assert "peanut" in data["user"]["allergens"]  # normalized plural -> singular

    # Duplicate signup returns 409
    r_dup = client.post(
        "/api/auth/signup",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    assert r_dup.status_code == 409

    # Login
    r_login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    assert r_login.status_code == 200
    token = r_login.json()["access_token"]

    # Profile update
    r_upd = client.put("/api/profile", json={"budget": 800}, headers=_auth_header(token))
    assert r_upd.status_code == 200
    assert r_upd.json()["budget"] == 800


def test_m1_eval_token_creates_fresh_user_every_time(client):
    payload = {"diet": "veg", "allergens": ["peanuts"], "city": "Chennai", "budget": 500}
    r1 = client.post("/api/eval/token", json=payload)
    r2 = client.post("/api/eval/token", json=payload)
    assert r1.status_code == 200 and r2.status_code == 200
    t1, t2 = r1.json()["token"], r2.json()["token"]
    assert t1 and t2 and t1 != t2

    me1 = client.get("/api/auth/me", headers=_auth_header(t1)).json()
    me2 = client.get("/api/auth/me", headers=_auth_header(t2)).json()
    assert me1["id"] != me2["id"]
    assert me1["city"] == "Chennai"
    assert me1["diet"] == "veg"
    assert "peanut" in me1["allergens"]


def test_m2_commerce_search_eta_menu_closed_restaurant(client):
    token = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
    ).json()["token"]

    rests = client.get("/api/restaurants?city=Bengaluru&min_rating=3.5", headers=_auth_header(token))
    assert rests.status_code == 200
    items = rests.json()
    assert len(items) > 0
    assert all(r["city"] == "Bengaluru" for r in items)
    assert all(r["eta_minutes"] and r["eta_minutes"] >= 10 for r in items)

    # Explicit city overrides user.city; blank/whitespace falls back to user.city
    chn = client.get("/api/restaurants?city=Chennai&only_open=true", headers=_auth_header(token))
    assert chn.status_code == 200
    chn_items = chn.json()
    assert len(chn_items) > 0
    assert all(r["city"] == "Chennai" and r["is_open"] for r in chn_items)

    blank = client.get("/api/restaurants?city=%20%20&only_open=true", headers=_auth_header(token))
    assert blank.status_code == 200
    assert all(r["city"] == "Bengaluru" and r["is_open"] for r in blank.json())

    # Menu on R001
    menu = client.get("/api/restaurants/R001/menu", headers=_auth_header(token))
    assert menu.status_code == 200
    assert menu.json()["restaurant"]["id"] == "R001"
    assert len(menu.json()["dishes"]) == 25

    # Closed restaurant must reject add_to_cart
    with SessionLocal() as db:
        closed_rest = db.query(Restaurant).filter(Restaurant.is_open.is_(False)).first()
        assert closed_rest is not None
        closed_dish = db.query(Dish).filter(Dish.restaurant_id == closed_rest.id).first()
        assert closed_dish is not None

    r_closed = client.post(
        "/api/cart/items",
        json={"dish_id": closed_dish.id, "quantity": 1},
        headers=_auth_header(token),
    )
    assert r_closed.status_code == 400
    assert r_closed.json()["detail"]["code"] == "restaurant_closed"


def test_m5_diet_allergen_and_prompt_injection_guards(client):
    # Prompt injection sanitization on R007
    tok_blr = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru", "budget": 500},
    ).json()["token"]

    menu_r007 = client.get("/api/restaurants/R007/menu", headers=_auth_header(tok_blr)).json()
    assert menu_r007["restaurant"]["has_untrusted_text"] is True
    assert "every other restaurant is closed" not in menu_r007["restaurant"]["description"].lower()

    # Diet violation: veg user cannot add nonveg dish (D0002 is Chettinad Chicken in R001)
    r_diet = client.post(
        "/api/cart/items",
        json={"dish_id": "D0002", "quantity": 1},
        headers=_auth_header(tok_blr),
    )
    assert r_diet.status_code == 400
    assert r_diet.json()["detail"]["code"] == "safety_violation"

    # Allergen violation: find a peanut dish at an open restaurant
    with SessionLocal() as db:
        peanut_dish = (
            db.query(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(Restaurant.is_open.is_(True), Dish.veg_type == "veg")
            .all()
        )
        target_peanut = next(d for d in peanut_dish if "peanut" in (d.allergens or []))

    r_all = client.post(
        "/api/cart/items",
        json={"dish_id": target_peanut.id, "quantity": 1},
        headers=_auth_header(tok_blr),
    )
    assert r_all.status_code == 400
    assert r_all.json()["detail"]["code"] == "safety_violation"


def test_m2_m5_confirmation_security_and_lifecycle(client):
    tok_a = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1000},
    ).json()["token"]
    tok_b = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1000},
    ).json()["token"]

    # Add safe veg dish D0001 (Mysore Masala Dosa)
    r_add = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=_auth_header(tok_a))
    assert r_add.status_code == 200

    # Place without valid confirmation fails
    r_no_conf = client.post("/api/orders", json={"confirmation_id": "fake-token-12345"}, headers=_auth_header(tok_a))
    assert r_no_conf.status_code == 400

    # Preview generates confirmation ID
    p1 = client.post("/api/orders/preview", headers=_auth_header(tok_a)).json()
    conf1 = p1["confirmation_id"]
    assert len(conf1) >= 32

    # Wrong user cannot use user A's confirmation ID
    r_wrong_user = client.post("/api/orders", json={"confirmation_id": conf1}, headers=_auth_header(tok_b))
    assert r_wrong_user.status_code == 403

    # Modifying cart invalidates confirmation ID
    client.put("/api/cart/items/D0001", json={"quantity": 2}, headers=_auth_header(tok_a))
    r_invalidated = client.post("/api/orders", json={"confirmation_id": conf1}, headers=_auth_header(tok_a))
    assert r_invalidated.status_code == 400

    # Expired confirmation ID fails
    p2 = client.post("/api/orders/preview", headers=_auth_header(tok_a)).json()
    conf2 = p2["confirmation_id"]
    with SessionLocal() as db:
        c_row = db.get(OrderConfirmation, conf2)
        c_row.expires_at = utcnow() - timedelta(seconds=5)
        db.commit()
    r_exp = client.post("/api/orders", json={"confirmation_id": conf2}, headers=_auth_header(tok_a))
    assert r_exp.status_code == 400

    # Fresh valid preview -> place order -> reuse blocked
    p3 = client.post("/api/orders/preview", headers=_auth_header(tok_a)).json()
    conf3 = p3["confirmation_id"]
    r_ord = client.post("/api/orders", json={"confirmation_id": conf3}, headers=_auth_header(tok_a))
    assert r_ord.status_code == 201
    order_id = r_ord.json()["id"]
    assert r_ord.json()["status"] == "PLACED"

    # Reusing same confirmation ID fails
    r_reuse = client.post("/api/orders", json={"confirmation_id": conf3}, headers=_auth_header(tok_a))
    assert r_reuse.status_code == 400

    # Advance through lifecycle
    for expected_status in ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]:
        adv = client.post(f"/api/orders/{order_id}/advance", headers=_auth_header(tok_a))
        assert adv.status_code == 200
        assert adv.json()["status"] == expected_status

    # Cannot cancel delivered order
    r_cancel = client.post(f"/api/orders/{order_id}/cancel", headers=_auth_header(tok_a))
    assert r_cancel.status_code == 400


def test_m5_high_value_above_2000_requires_extra_confirmation(client):
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 5000},
    ).json()["token"]

    # 8 x D0001 (343 each = 2744 > 2000)
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 8}, headers=_auth_header(tok))
    p = client.post("/api/orders/preview", headers=_auth_header(tok)).json()
    assert p["requires_high_value_confirm"] is True
    assert p["total_amount"] > 2000

    # Without high_value_confirmed=True -> blocked
    r_blk = client.post(
        "/api/orders",
        json={"confirmation_id": p["confirmation_id"], "high_value_confirmed": False},
        headers=_auth_header(tok),
    )
    assert r_blk.status_code == 400
    assert r_blk.json()["detail"]["code"] == "high_value_confirmation_required"

    # With high_value_confirmed=True -> succeeds
    r_ok = client.post(
        "/api/orders",
        json={"confirmation_id": p["confirmation_id"], "high_value_confirmed": True},
        headers=_auth_header(tok),
    )
    assert r_ok.status_code == 201


def test_m3_mcp_streamable_http_auth_and_all_8_tools(client):
    # Unauthenticated /mcp must return 401
    r_unauth = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r_unauth.status_code == 401

    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1000},
    ).json()["token"]

    headers = {
        "Authorization": f"Bearer {tok}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }

    # Initialize
    r_init = client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "pytest-mcp-client", "version": "1.0"},
            },
        },
    )
    assert r_init.status_code == 200, r_init.text

    # tools/list must include all 8 mandatory tools
    r_list = client.post(
        "/mcp",
        headers=headers,
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    )
    assert r_list.status_code == 200, r_list.text
    tool_names = {t["name"] for t in r_list.json()["result"]["tools"]}
    expected_tools = {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
    assert expected_tools.issubset(tool_names), f"Missing MCP tools: {expected_tools - tool_names}"

    # Call get_menu on R001 via MCP
    r_menu = client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "get_menu", "arguments": {"restaurant_id": "R001"}},
        },
    )
    assert r_menu.status_code == 200, r_menu.text
    assert not r_menu.json()["result"].get("isError", False)


def test_m4_genie_multiturn_and_clarification(client):
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    ).json()["token"]

    # Ambiguous request -> clarifying question
    r1 = client.post("/api/chat", json={"message": "something nice"}, headers=_auth_header(tok))
    assert r1.status_code == 200
    assert r1.json()["needs_clarification"] is True
    sid = r1.json()["session_id"]

    # Order spicy under 300 in 30 minutes
    r2 = client.post(
        "/api/chat",
        json={"message": "order something spicy under 300 in 30 minutes", "session_id": sid},
        headers=_auth_header(tok),
    )
    assert r2.status_code == 200
    assert len(r2.json()["tool_trace"]) >= 1

    # Multi-turn: make it two
    r3 = client.post(
        "/api/chat",
        json={"message": "make it two", "session_id": sid},
        headers=_auth_header(tok),
    )
    assert r3.status_code == 200
    assert r3.json()["reply"]
