
import shutil
import uuid
from pathlib import Path
from typing import Optional, List

from fastapi import FastAPI, Depends, HTTPException, Query, UploadFile, File, Form
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.database import engine, Base, get_db
from app import models, schemas, auth

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Addis Ababa House Rental Management API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).parent
TEMPLATES_DIR = BASE_DIR / "templates"
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.get("/", response_class=HTMLResponse)
def serve_home():
    return (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8")


# ---------- Auth ----------
@app.post("/api/auth/register", response_model=schemas.TokenOut, status_code=201)
def register(payload: schemas.UserRegister, db: Session = Depends(get_db)):
    if payload.role not in {"landlord", "tenant"}:
        raise HTTPException(status_code=400, detail="Role must be 'landlord' or 'tenant'")

    if db.query(models.User).filter(models.User.phone == payload.phone).first():
        raise HTTPException(status_code=400, detail="Phone number already registered")

    user = models.User(
        full_name=payload.full_name,
        phone=payload.phone,
        password_hash=auth.hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = auth.create_access_token({"sub": str(user.id), "role": user.role})
    return {"access_token": token, "user": user}


@app.post("/api/auth/login", response_model=schemas.TokenOut)
def login(payload: schemas.UserLogin, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.phone == payload.phone).first()
    if not user or not auth.verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid phone number or password")

    token = auth.create_access_token({"sub": str(user.id), "role": user.role})
    return {"access_token": token, "user": user}


# ---------- Properties ----------
@app.get("/api/properties", response_model=List[schemas.PropertyOut])
def list_properties(
    sub_city: Optional[str] = Query(None),
    property_type: Optional[str] = Query(None),
    max_rent: Optional[float] = Query(None),
    db: Session = Depends(get_db),
):
    query = db.query(models.Property)
    if sub_city:
        query = query.filter(models.Property.sub_city == sub_city)
    if property_type:
        query = query.filter(models.Property.property_type == property_type)
    if max_rent is not None:
        query = query.filter(models.Property.monthly_rent_etb <= max_rent)
    return query.order_by(models.Property.created_at.desc()).all()


@app.post("/api/properties", response_model=schemas.PropertyOut, status_code=201)
def create_property(
    title: str = Form(...),
    sub_city: str = Form(...),
    area: str = Form(...),
    property_type: str = Form(...),
    monthly_rent_etb: float = Form(...),
    bedrooms: int = Form(1),
    landlord_name: str = Form(...),
    landlord_phone: str = Form(...),
    description: Optional[str] = Form(None),
    image: Optional[UploadFile] = File(None),
    current_user: models.User = Depends(auth.require_role("landlord")),
    db: Session = Depends(get_db),
):
    image_url = None
    if image and image.filename:
        ext = Path(image.filename).suffix.lower()
        if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
            raise HTTPException(status_code=400, detail="Only JPG, PNG, or WEBP images allowed")
        filename = f"{uuid.uuid4().hex}{ext}"
        file_path = UPLOAD_DIR / filename
        with file_path.open("wb") as buffer:
            shutil.copyfileobj(image.file, buffer)
        image_url = f"/static/uploads/{filename}"

    prop = models.Property(
        owner_id=current_user.id,
        title=title,
        sub_city=sub_city,
        area=area,
        property_type=property_type,
        monthly_rent_etb=monthly_rent_etb,
        bedrooms=bedrooms,
        landlord_name=landlord_name,
        landlord_phone=landlord_phone,
        description=description,
        image_url=image_url,
    )
    db.add(prop)
    db.commit()
    db.refresh(prop)
    return prop


# ---------- Requests ----------
@app.get("/api/requests", response_model=List[schemas.RequestOut])
def list_requests(
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(models.RentalRequest).join(models.Property)
    if current_user.role == "landlord":
        query = query.filter(models.Property.owner_id == current_user.id)
    else:
        query = query.filter(models.RentalRequest.tenant_id == current_user.id)

    rows = query.order_by(models.RentalRequest.created_at.desc()).all()
    return [
        schemas.RequestOut(
            id=r.id,
            property_id=r.property_id,
            property_title=r.property.title,
            sub_city=r.property.sub_city,
            tenant_name=r.tenant_name,
            tenant_phone=r.tenant_phone,
            move_in_date=r.move_in_date,
            message=r.message,
            status=r.status,
            created_at=r.created_at,
        )
        for r in rows
    ]


@app.post("/api/requests", response_model=schemas.RequestOut, status_code=201)
def create_request(
    payload: schemas.RequestCreate,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    prop = db.query(models.Property).filter(models.Property.id == payload.property_id).first()
    if not prop:
        raise HTTPException(status_code=404, detail="Property not found")

    req = models.RentalRequest(
        property_id=payload.property_id,
        tenant_id=current_user.id,
        tenant_name=payload.tenant_name,
        tenant_phone=payload.tenant_phone,
        move_in_date=payload.move_in_date,
        message=payload.message,
    )
    db.add(req)
    db.commit()
    db.refresh(req)

    return schemas.RequestOut(
        id=req.id,
        property_id=req.property_id,
        property_title=prop.title,
        sub_city=prop.sub_city,
        tenant_name=req.tenant_name,
        tenant_phone=req.tenant_phone,
        move_in_date=req.move_in_date,
        message=req.message,
        status=req.status,
        created_at=req.created_at,
    )


@app.patch("/api/requests/{request_id}", response_model=schemas.RequestOut)
def update_request_status(
    request_id: int,
    payload: schemas.RequestStatusUpdate,
    current_user: models.User = Depends(auth.require_role("landlord")),
    db: Session = Depends(get_db),
):
    req = db.query(models.RentalRequest).filter(models.RentalRequest.id == request_id).first()
    if not req or req.property.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Request not found")
    if payload.status not in {"Pending", "Approved", "Rejected"}:
        raise HTTPException(status_code=400, detail="Invalid status")

    req.status = payload.status
    db.commit()
    db.refresh(req)

    return schemas.RequestOut(
        id=req.id,
        property_id=req.property_id,
        property_title=req.property.title,
        sub_city=req.property.sub_city,
        tenant_name=req.tenant_name,
        tenant_phone=req.tenant_phone,
        move_in_date=req.move_in_date,
        message=req.message,
        status=req.status,
        created_at=req.created_at,
    )


@app.delete("/api/requests/{request_id}", status_code=204)
def delete_request(
    request_id: int,
    current_user: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    req = db.query(models.RentalRequest).filter(models.RentalRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if current_user.role == "landlord" and req.property.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    if current_user.role == "tenant" and req.tenant_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    db.delete(req)
    db.commit()
