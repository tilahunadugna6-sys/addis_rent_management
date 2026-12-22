from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

PORTAL_BY_ROLE = {
    "tenant": "/tenant",
    "landlord": "/landlord",
    "city_admin": "/admin",
}

def require_portal_role(allowed_roles: set[str]):
    def checker(current_user=Depends(get_current_user)):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this portal",
            )
        return current_user
    return checker

@app.post("/api/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = authenticate_user(db, payload.phone, payload.password)
    token = create_access_token({"sub": str(user.id), "role": user.role})
    return {
        "access_token": token,
        "token_type": "bearer",
        "role": user.role,
        "portal_url": PORTAL_BY_ROLE.get(user.role, "/tenant"),
    }

@app.get("/tenant", response_class=HTMLResponse)
def tenant_portal(request: Request, user=Depends(require_portal_role({"tenant"}))):
    return templates.TemplateResponse("tenant.html", {"request": request, "user": user})

@app.get("/landlord", response_class=HTMLResponse)
def landlord_portal(request: Request, user=Depends(require_portal_role({"landlord"}))):
    return templates.TemplateResponse("landlord.html", {"request": request, "user": user})

@app.get("/admin", response_class=HTMLResponse)
def admin_portal(request: Request, user=Depends(require_portal_role({"city_admin", "admin"}))):
    return templates.TemplateResponse("admin.html", {"request": request, "user": user})
