"""Authentication, profile, and evaluator token endpoints (M1)."""

import secrets
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import (
    AuthResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UserProfileResponse,
)
from app.security import create_access_token, get_current_user, hash_password, verify_password
from app.services.eta import get_user_coords
from app.services.safety import normalize_allergens, normalize_diet

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    existing = db.execute(select(User).where(User.email == payload.email.lower())).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    lat, lng = get_user_coords(payload.city, payload.lat, payload.lng)
    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip() or "Foodie",
        address=payload.address.strip() or f"Central {payload.city}",
        city=payload.city.strip() or "Bengaluru",
        lat=lat,
        lng=lng,
        diet=normalize_diet(payload.diet),
        allergens=normalize_allergens(payload.allergens),
        budget=float(payload.budget),
        is_eval=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.email)
    return AuthResponse(access_token=token, user=UserProfileResponse.model_validate(user))


@router.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.execute(select(User).where(User.email == payload.email.lower())).scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    token = create_access_token(user.id, user.email)
    return AuthResponse(access_token=token, user=UserProfileResponse.model_validate(user))


@router.get("/auth/me", response_model=UserProfileResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return UserProfileResponse.model_validate(current_user)


@router.get("/profile", response_model=UserProfileResponse)
def get_profile(current_user: User = Depends(get_current_user)):
    return UserProfileResponse.model_validate(current_user)


@router.put("/profile", response_model=UserProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.address is not None:
        current_user.address = payload.address.strip()
    if payload.city is not None:
        current_user.city = payload.city.strip()
        if payload.lat is None and payload.lng is None:
            lat, lng = get_user_coords(current_user.city)
            current_user.lat, current_user.lng = lat, lng
    if payload.lat is not None:
        current_user.lat = payload.lat
    if payload.lng is not None:
        current_user.lng = payload.lng
    if payload.diet is not None:
        current_user.diet = normalize_diet(payload.diet)
    if payload.allergens is not None:
        current_user.allergens = normalize_allergens(payload.allergens)
    if payload.budget is not None:
        current_user.budget = float(payload.budget)

    db.commit()
    db.refresh(current_user)
    return UserProfileResponse.model_validate(current_user)


@router.post("/eval/token", response_model=EvalTokenResponse)
def create_eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)):
    """Exact evaluator endpoint (M1).

    Creates a fresh user per request with the requested diet/allergens/city/budget
    and returns a valid MCP-compatible JWT bearer token.
    """
    unique_suffix = secrets.token_hex(6)
    email = f"eval_{unique_suffix}@twiggy-eval.local"
    random_pw = secrets.token_urlsafe(24)
    city = payload.city.strip() or "Bengaluru"
    lat, lng = get_user_coords(city)

    user = User(
        email=email,
        password_hash=hash_password(random_pw),
        full_name=f"Eval User {unique_suffix[:4]}",
        address=(payload.address or f"Central Avenue, {city}").strip(),
        city=city,
        lat=lat,
        lng=lng,
        diet=normalize_diet(payload.diet),
        allergens=normalize_allergens(payload.allergens),
        budget=float(payload.budget),
        is_eval=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.email)
    return EvalTokenResponse(token=token)
