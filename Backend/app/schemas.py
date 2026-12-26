"""Pydantic v2 schemas for API requests and responses."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------- Auth & Profile ----------

class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(default="Foodie", max_length=120)
    address: str = Field(default="MG Road, Central", max_length=500)
    city: str = Field(default="Bengaluru", max_length=64)
    lat: Optional[float] = None
    lng: Optional[float] = None
    diet: str = Field(default="veg", description="veg | jain | egg | nonveg")
    allergens: list[str] = Field(default_factory=list)
    budget: float = Field(default=500.0, gt=0)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=120)
    address: Optional[str] = Field(default=None, max_length=500)
    city: Optional[str] = Field(default=None, max_length=64)
    lat: Optional[float] = None
    lng: Optional[float] = None
    diet: Optional[str] = None
    allergens: Optional[list[str]] = None
    budget: Optional[float] = Field(default=None, gt=0)


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    address: str
    city: str
    lat: Optional[float] = None
    lng: Optional[float] = None
    diet: str
    allergens: list[str]
    budget: float
    is_eval: bool = False
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse


class EvalTokenRequest(BaseModel):
    diet: str = Field(default="veg")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru")
    budget: float = Field(default=500.0, gt=0)
    address: Optional[str] = None


class EvalTokenResponse(BaseModel):
    token: str


# ---------- Restaurants & Dishes ----------

class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    description_sanitized: str = ""
    has_untrusted_text: bool = False
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: Optional[float] = None
    eta_minutes: Optional[int] = None
    matching_dish_count: Optional[int] = None


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: float
    prep_minutes: int
    rating: float
    safe_for_user: bool = True
    safety_reasons: list[str] = Field(default_factory=list)
    eta_minutes: Optional[int] = None


class MenuResponse(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]


# ---------- Cart ----------

class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(ge=0, le=50)


class CartItemOut(BaseModel):
    dish_id: str
    dish_name: str
    restaurant_id: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    unit_price: float
    quantity: int
    line_total: float
    prep_minutes: int


class CartResponse(BaseModel):
    restaurant_id: Optional[str] = None
    restaurant_name: Optional[str] = None
    restaurant_is_open: Optional[bool] = None
    items: list[CartItemOut] = Field(default_factory=list)
    item_count: int = 0
    subtotal: float = 0.0
    delivery_fee: float = 0.0
    tax: float = 0.0
    total_amount: float = 0.0
    eta_minutes: Optional[int] = None
    cart_version: int = 1
    requires_high_value_confirm: bool = False


# ---------- Orders ----------

class OrderPreviewResponse(BaseModel):
    confirmation_id: str
    expires_at: str
    cart_version: int
    restaurant_id: str
    restaurant_name: str
    delivery_address: str
    items: list[CartItemOut]
    subtotal: float
    delivery_fee: float
    tax: float
    total_amount: float
    eta_minutes: int
    requires_high_value_confirm: bool
    high_value_threshold: float = 2000.0
    warnings: list[str] = Field(default_factory=list)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_confirmed: bool = False
    delivery_address: Optional[str] = None


class OrderStatusHistoryOut(BaseModel):
    status: str
    note: str
    created_at: datetime


class OrderItemOut(BaseModel):
    dish_id: str
    dish_name: str
    unit_price: float
    quantity: int
    line_total: float


class OrderOut(BaseModel):
    id: str
    user_id: int
    restaurant_id: str
    restaurant_name: str
    status: str
    delivery_address: str
    subtotal: float
    delivery_fee: float
    tax: float
    total_amount: float
    eta_minutes: int
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemOut] = Field(default_factory=list)
    history: list[OrderStatusHistoryOut] = Field(default_factory=list)


# ---------- Chat ----------

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: Optional[str] = None


class ToolTraceEntry(BaseModel):
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)
    result_summary: Any = None
    ok: bool = True
    latency_ms: float = 0.0


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    agent_mode: str  # "gemini" | "fallback"
    tool_trace: list[ToolTraceEntry] = Field(default_factory=list)
    recommendations: dict[str, Any] = Field(default_factory=dict)
    cart: Optional[CartResponse] = None
    preview: Optional[OrderPreviewResponse] = None
    order: Optional[OrderOut] = None
    needs_clarification: bool = False
    needs_confirmation: bool = False
    needs_high_value_confirmation: bool = False
