from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class UserRegister(BaseModel):
    full_name: str
    phone: str
    password: str
    role: str = "tenant"


class UserLogin(BaseModel):
    phone: str
    password: str


class UserOut(BaseModel):
    id: int
    full_name: str
    phone: str
    role: str
    created_at: datetime

    class Config:
        from_attributes = True


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class PropertyOut(BaseModel):
    id: int
    owner_id: int
    title: str
    sub_city: str
    area: str
    property_type: str
    monthly_rent_etb: float
    bedrooms: int
    landlord_name: str
    landlord_phone: str
    description: Optional[str] = None
    image_url: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class RequestCreate(BaseModel):
    property_id: int
    tenant_name: str
    tenant_phone: str
    move_in_date: str
    message: Optional[str] = None


class RequestStatusUpdate(BaseModel):
    status: str


class RequestOut(BaseModel):
    id: int
    property_id: int
    property_title: str
    sub_city: str
    tenant_name: str
    tenant_phone: str
    move_in_date: str
    message: Optional[str] = None
    status: str
    created_at: datetime

    class Config:
        from_attributes = True
