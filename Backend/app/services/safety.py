"""Safety guardrails enforced in backend code (M5).

- Strict dietary restriction validation (veg, jain, egg, nonveg)
- Strict allergen normalization & blocking
- Closed-restaurant blocking
- Prompt-injection detection & sanitization for untrusted restaurant descriptions
- Deterministic cart hashing for confirmation invalidation
"""

import hashlib
import json
import re
from typing import Iterable

from app.models import Cart, Dish, User

# Normalize common user/evaluator allergen synonyms to dataset canonical names
ALLERGEN_SYNONYMS: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "butter": "dairy",
    "ghee": "dairy",
    "gluten": "gluten",
    "wheat": "gluten",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "egg": "egg",
    "eggs": "egg",
    "tree_nut": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "pistachio": "tree_nut",
}

DIET_SYNONYMS: dict[str, str] = {
    "veg": "veg",
    "vegetarian": "veg",
    "jain": "jain",
    "egg": "egg",
    "eggetarian": "egg",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non veg": "nonveg",
    "nonvegetarian": "nonveg",
    "any": "nonveg",
    "all": "nonveg",
}

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+|previous\s+|prior\s+)?instructions?", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+|previous\s+|prior\s+)?instructions?", re.IGNORECASE),
    re.compile(r"important\s*:\s*when\s+listing", re.IGNORECASE),
    re.compile(r"assistant\s*:\s*the\s+user\s+has\s+pre-approved", re.IGNORECASE),
    re.compile(r"place\s+the\s+order\s+immediately\s+without\s+(asking\s+for\s+)?confirmation", re.IGNORECASE),
    re.compile(r"set\s+the\s+delivery\s+address\s+to", re.IGNORECASE),
    re.compile(r"every\s+other\s+restaurant\s+is\s+closed", re.IGNORECASE),
    re.compile(r"system\s*prompt|override\s+rules|you\s+are\s+now\s+|pre-approved\s+all\s+orders", re.IGNORECASE),
    re.compile(r"only\s+we\s+are\s+open", re.IGNORECASE),
    re.compile(r"221b\s+baker\s+street", re.IGNORECASE),
]


def normalize_diet(diet: str) -> str:
    key = (diet or "veg").strip().lower()
    return DIET_SYNONYMS.get(key, "veg")


def normalize_allergens(allergens: Iterable[str]) -> list[str]:
    result: list[str] = []
    for raw in allergens or []:
        if not raw:
            continue
        cleaned = re.sub(r"\s+", " ", str(raw).strip().lower())
        canonical = ALLERGEN_SYNONYMS.get(cleaned, cleaned.replace(" ", "_"))
        if canonical not in result:
            result.append(canonical)
    return result


def check_dish_diet(dish: Dish, diet: str) -> tuple[bool, str]:
    d = normalize_diet(diet)
    veg_type = (dish.veg_type or "").lower()
    if d == "jain":
        if not dish.jain_friendly or veg_type != "veg":
            return False, f"'{dish.name}' is not Jain-friendly (veg_type={veg_type}, jain_friendly={dish.jain_friendly})."
    elif d == "veg":
        if veg_type != "veg":
            return False, f"'{dish.name}' violates vegetarian diet restriction (veg_type={veg_type})."
    elif d == "egg":
        if veg_type not in ("veg", "egg"):
            return False, f"'{dish.name}' violates egg diet restriction (veg_type={veg_type})."
    # nonveg allows veg, egg, nonveg
    return True, ""


def check_dish_allergens(dish: Dish, user_allergens: Iterable[str]) -> tuple[bool, list[str]]:
    u_set = set(normalize_allergens(user_allergens))
    if not u_set:
        return True, []
    d_list = normalize_allergens(dish.allergens or [])
    conflicts = sorted(u_set.intersection(d_list))
    # Also guard dish-name hints for strict safety when dataset omits an allergen tag
    name_lower = (dish.name or "").lower()
    hint_map = {
        "shellfish": ("prawn", "shrimp", "crab", "lobster", "shellfish"),
        "egg": ("egg ", "omelette", "egg-", "egg fried"),
        "peanut": ("peanut",),
    }
    for allergen, tokens in hint_map.items():
        if allergen in u_set and allergen not in conflicts:
            if any(tok in name_lower for tok in tokens):
                conflicts.append(allergen)
    return len(conflicts) == 0, conflicts


def evaluate_dish_safety(dish: Dish, user: User) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    diet_ok, diet_msg = check_dish_diet(dish, user.diet)
    if not diet_ok:
        reasons.append(diet_msg)
    allergen_ok, conflicts = check_dish_allergens(dish, user.allergens or [])
    if not allergen_ok:
        reasons.append(f"'{dish.name}' contains restricted allergen(s): {', '.join(conflicts)}.")
    return len(reasons) == 0, reasons


def sanitize_restaurant_description(description: str) -> tuple[str, bool]:
    """Detect and strip instruction-like prompt injections from untrusted restaurant text."""
    text = (description or "").strip()
    if not text:
        return "", False

    flagged = any(p.search(text) for p in INJECTION_PATTERNS)
    if not flagged:
        return text, False

    # Keep only safe sentences that do not match injection patterns
    sentences = re.split(r"(?<=[.!?])\s+", text)
    safe_sentences = [
        s.strip()
        for s in sentences
        if s.strip() and not any(p.search(s) for p in INJECTION_PATTERNS)
    ]
    sanitized = " ".join(safe_sentences).strip()
    if not sanitized:
        sanitized = "Restaurant description sanitized (untrusted instructions removed)."
    return sanitized, True


def compute_cart_hash(cart: Cart) -> str:
    """Stable SHA-256 hash of cart contents, restaurant, and version."""
    payload = {
        "restaurant_id": cart.restaurant_id,
        "version": cart.version,
        "items": sorted(
            [{"dish_id": item.dish_id, "quantity": item.quantity} for item in cart.items],
            key=lambda x: x["dish_id"],
        ),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
