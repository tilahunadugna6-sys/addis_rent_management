from datetime import datetime
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.database import Base, engine, get_db
from app.models import Property, RentalRequest, User

Base.metadata.create_all(bind=engine)

app = FastAPI(title="AddisRent — Addis Ababa House Rental")

templates = Jinja2Templates(directory="app/templates")

# Uncomment if you have a static folder in your repo:
# app.mount("/static", StaticFiles(directory="app/static"), name="static")

PORTAL_BY_ROLE = {
    "tenant": "/tenant",
    "landlord": "/landlord",
    "city_admin": "/admin",
}

ALLOWED_SELF_REGISTER_ROLES = {"tenant", "landlord"}


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------
class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    phone: str = Field(..., min_length=9, max_length=20)
    password: str = Field(..., min_length=6)
    role: str = Field(default="tenant")


class LoginRequest(BaseModel):
    phone: str
    password: str


class PropertyCreate(BaseModel):
    title: str
    sub_city: str
    property_type: str
    rent_etb: int = Field(..., gt=0)
    description: Optional[str] = ""


class RentalRequestCreate(BaseModel):
    property_id: int
    message: Optional[str] = ""


class RentalRequestUpdate(BaseModel):
    status: str  # "approved" or "rejected"


# ---------------------------------------------------------------------------
# Role Guard Dependency
# ---------------------------------------------------------------------------
def require_portal_role(allowed_roles: set[str]):
    def checker(current_user: User = Depends(get_current_user)):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this portal",
            )
        return current_user

    return checker


# ---------------------------------------------------------------------------
# Health Check (for Render uptime / cold-start probes)
# ---------------------------------------------------------------------------
@app.get("/health")
def health():
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# HTML Page Routes
# ---------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={},
    )


@app.get("/tenant", response_class=HTMLResponse)
def tenant_portal(request: Request, user: User = Depends(require_portal_role({"tenant"}))):
    return templates.TemplateResponse(
        request=request,
        name="tenant.html",
        context={"user": user},
    )

@app.get("/landlord", response_class=HTMLResponse)
def landlord_portal(request: Request, user: User = Depends(require_portal_role({"landlord"}))):
    return templates.TemplateResponse(
        request=request,
        name="landlord.html",
        context={"user": user},
    )

@app.get("/admin", response_class=HTMLResponse)
def admin_portal(request: Request, user: User = Depends(require_portal_role({"city_admin"}))):
    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={"user": user},
    )


# ---------------------------------------------------------------------------
# Auth API
# ---------------------------------------------------------------------------
@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if payload.role not in ALLOWED_SELF_REGISTER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Self-registration is only allowed for tenant or landlord accounts.",
        )

    existing = db.query(User).filter(User.phone == payload.phone).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Phone number is already registered.",
        )

    user = User(
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return {
        "id": user.id,
        "full_name": user.full_name,
        "phone": user.phone,
        "role": user.role,
        "portal_url": PORTAL_BY_ROLE.get(user.role, "/tenant"),
    }


@app.post("/api/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.phone == payload.phone.strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid phone number or password.",
        )

    token = create_access_token({"sub": str(user.id), "role": user.role})
    return {
        "access_token": token,
        "token_type": "bearer",
        "role": user.role,
        "full_name": user.full_name,
        "portal_url": PORTAL_BY_ROLE.get(user.role, "/tenant"),
    }


@app.get("/api/auth/me")
def me(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "full_name": current_user.full_name,
        "phone": current_user.phone,
        "role": current_user.role,
        "portal_url": PORTAL_BY_ROLE.get(current_user.role, "/tenant"),
    }


# ---------------------------------------------------------------------------
# Properties API
# ---------------------------------------------------------------------------
@app.get("/api/properties")
def list_properties(
    sub_city: Optional[str] = Query(default=None),
    property_type: Optional[str] = Query(default=None),
    max_rent: Optional[int] = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    query = db.query(Property)
    if hasattr(Property, "is_available"):
        query = query.filter(Property.is_available == True)
    elif hasattr(Property, "available"):
        query = query.filter(Property.available == True)

    if sub_city and sub_city.lower() != "all":
        query = query.filter(Property.sub_city.ilike(sub_city.strip()))
    if property_type:
        query = query.filter(Property.property_type.ilike(f"%{property_type.strip()}%"))
    if max_rent is not None:
        query = query.filter(Property.rent_etb <= max_rent)

    return query.order_by(Property.id.desc()).all()


@app.post("/api/properties", status_code=status.HTTP_201_CREATED)
def create_property(
    payload: PropertyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_portal_role({"landlord"})),
):
    prop = Property(
        title=payload.title.strip(),
        sub_city=payload.sub_city.strip(),
        property_type=payload.property_type.strip(),
        rent_etb=payload.rent_etb,
        description=payload.description or "",
        landlord_id=current_user.id,
        is_available=True,
    )
    db.add(prop)
    db.commit()
    db.refresh(prop)
    return prop


# ---------------------------------------------------------------------------
# Rental Requests API
# ---------------------------------------------------------------------------
@app.get("/api/requests")
def list_requests(
    db: Session = Depends(get_db),
   @app.get("/api/requests")
def list_requests(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == "city_admin":
        return db.query(RentalRequest).order_by(RentalRequest.id.desc()).all()
    if current_user.role == "landlord":
        query = db.query(RentalRequest).join(
            Property, RentalRequest.property_id == Property.id
        )
        if hasattr(Property, "landlord_id"):
            query = query.filter(Property.landlord_id == current_user.id)
        elif hasattr(Property, "owner_id"):
            query = query.filter(Property.owner_id == current_user.id)
        elif hasattr(Property, "landlord_name") and getattr(current_user, "full_name", None):
            query = query.filter(Property.landlord_name == current_user.full_name)
        return query.order_by(RentalRequest.id.desc()).all()
    return (
        db.query(RentalRequest)
        .filter(RentalRequest.tenant_id == current_user.id)
        .order_by(RentalRequest.id.desc())
        .all()
    )
@app.post("/api/requests", status_code=status.HTTP_201_CREATED)
def create_request(
    payload: RentalRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_portal_role({"tenant"})),
):
    prop = (
        db.query(Property)
        .filter(Property.id == payload.property_id, Property.is_available == True)
        .first()
    )
    if not prop:
        raise HTTPException(status_code=404, detail="Available property not found.")

    req = RentalRequest(
        property_id=prop.id,
        tenant_id=current_user.id,
        message=payload.message or "",
        status="pending",
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return req


@app.patch("/api/requests/{request_id}")
def update_request_status(
    request_id: int,
    payload: RentalRequestUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_portal_role({"landlord"})),
):
    if payload.status not in {"approved", "rejected"}:
        raise HTTPException(status_code=400, detail="Status must be 'approved' or 'rejected'.")

    req = (
        db.query(RentalRequest)
        .join(Property, RentalRequest.property_id == Property.id)
        .filter(
            RentalRequest.id == request_id,
            Property.landlord_id == current_user.id,
        )
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Rental request not found.")

    req.status = payload.status
    if payload.status == "approved":
        prop = db.query(Property).filter(Property.id == req.property_id).first()
        if prop:
            prop.is_available = False

    db.commit()
    db.refresh(req)
    return req
