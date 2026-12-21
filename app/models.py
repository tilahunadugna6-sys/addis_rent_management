from datetime import datetime
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(120), nullable=False)
    phone = Column(String(40), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="tenant")  # "landlord" or "tenant"
    created_at = Column(DateTime, default=datetime.utcnow)

    properties = relationship("Property", back_populates="owner", cascade="all, delete-orphan")
    rental_requests = relationship(
        "RentalRequest",
        back_populates="tenant",
        foreign_keys="[RentalRequest.tenant_id]",
        cascade="all, delete-orphan",
    )


class Property(Base):
    __tablename__ = "properties"

    id = Column(Integer, primary_key=True, index=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(160), nullable=False)
    sub_city = Column(String(80), nullable=False)
    area = Column(String(100), nullable=False)
    property_type = Column(String(60), nullable=False)
    monthly_rent_etb = Column(Float, nullable=False)
    bedrooms = Column(Integer, default=1)
    landlord_name = Column(String(120), nullable=False)
    landlord_phone = Column(String(40), nullable=False)
    description = Column(Text, nullable=True)
    image_url = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("User", back_populates="properties")
    rental_requests = relationship("RentalRequest", back_populates="property", cascade="all, delete-orphan")


class RentalRequest(Base):
    __tablename__ = "rental_requests"

    id = Column(Integer, primary_key=True, index=True)
    property_id = Column(Integer, ForeignKey("properties.id"), nullable=False)
    tenant_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    tenant_name = Column(String(120), nullable=False)
    tenant_phone = Column(String(40), nullable=False)
    move_in_date = Column(String(40), nullable=False)
    message = Column(Text, nullable=True)
    status = Column(String(20), default="Pending")  # "Pending", "Approved", "Rejected"
    created_at = Column(DateTime, default=datetime.utcnow)

    property = relationship("Property", back_populates="rental_requests")
    tenant = relationship("User", back_populates="rental_requests", foreign_keys=[tenant_id])
