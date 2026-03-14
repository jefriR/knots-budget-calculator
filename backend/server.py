from fastapi import FastAPI, APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict, EmailStr
from typing import List, Optional
import uuid
from datetime import datetime, timezone, timedelta
import jwt
import bcrypt
from io import BytesIO
from fastapi.responses import StreamingResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
import aiosmtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# JWT Configuration
JWT_SECRET = os.environ.get('JWT_SECRET', 'knots-wedding-secret-key-2024')
JWT_ALGORITHM = 'HS256'
JWT_EXPIRATION_HOURS = 24

# SMTP Configuration
SMTP_CONFIG = {
    "host": os.environ.get("SMTP_HOST", ""),
    "port": int(os.environ.get("SMTP_PORT", 465)),
    "user": os.environ.get("SMTP_USER", ""),
    "password": os.environ.get("SMTP_PASSWORD", ""),
    "use_ssl": os.environ.get("SMTP_USE_SSL", "true").lower() == "true",
}

# Create the main app
app = FastAPI(title="KNOTS Wedding Budget Planner API")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

security = HTTPBearer()

# Logs directory
LOGS_DIR = ROOT_DIR / 'logs'
LOGS_DIR.mkdir(exist_ok=True)

def log_action(message: str):
    """Log an action to daily log file"""
    try:
        today = datetime.now().strftime('%Y%m%d')
        log_file = LOGS_DIR / f'{today}.log'
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(f'[{timestamp}] {message}\n')
    except Exception as e:
        logger.error(f"Failed to write log: {e}")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# =============================================================================
# MODELS
# =============================================================================

class UserBase(BaseModel):
    email: EmailStr
    name: str
    role: str = "admin"

class UserCreate(BaseModel):
    email: EmailStr
    name: str
    password: str
    role: str = "admin"

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    email: str
    name: str
    role: str
    created_at: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse

class CategoryBase(BaseModel):
    name: str
    description: Optional[str] = ""
    default_percentage: float = 20.0

class CategoryCreate(CategoryBase):
    pass

class CategoryResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    name: str
    description: str
    default_percentage: float
    created_at: str

class SubCategoryBase(BaseModel):
    name: str
    category_id: str
    description: Optional[str] = ""
    default_percentage: float = 10.0

class SubCategoryCreate(SubCategoryBase):
    pass

class SubCategoryResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    name: str
    category_id: str
    category_name: Optional[str] = ""
    description: str
    default_percentage: float
    created_at: str

class VendorBase(BaseModel):
    name: str
    sub_category_id: str
    contact: str
    email: Optional[str] = ""
    price_tier: str  # Budget, Mid, Premium
    pax: str = "A"  # A, B, C, D, E
    min_price: float = 0
    max_price: float = 0
    notes: Optional[str] = ""

class VendorCreate(VendorBase):
    pass

class VendorResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    name: str
    sub_category_id: str
    sub_category_name: Optional[str] = ""
    contact: str
    email: str
    price_tier: str
    pax: str = "A"
    min_price: float
    max_price: float
    notes: str
    created_at: str

class BudgetAllocation(BaseModel):
    sub_category_id: str
    percentage: float
    amount: float

class BudgetPlanBase(BaseModel):
    name: str
    client_name: str
    client_email: Optional[str] = ""
    total_budget: float
    pax: str = "A"
    allocations: List[BudgetAllocation]
    notes: Optional[str] = ""

class BudgetPlanCreate(BudgetPlanBase):
    pass

class VendorMatch(BaseModel):
    sub_category_id: str
    sub_category_name: str
    allocated_amount: float
    vendor_id: Optional[str] = None
    vendor_name: Optional[str] = None
    vendor_contact: Optional[str] = None
    vendor_price_tier: Optional[str] = None
    vendor_pax: Optional[str] = None
    vendor_price_range: Optional[str] = None

class BudgetPlanResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    name: str
    client_name: str
    client_email: str
    total_budget: float
    pax: str = "A"
    allocations: List[BudgetAllocation]
    vendor_matches: Optional[List[VendorMatch]] = []
    notes: str
    created_at: str

class VendorMatchRequest(BaseModel):
    allocations: List[BudgetAllocation]
    pax: str = "A"

class EmailRequest(BaseModel):
    to_email: EmailStr
    budget_plan_id: str

# =============================================================================
# AUTHENTICATION HELPERS
# =============================================================================

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))

def create_access_token(user_id: str, email: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRATION_HOURS)
    payload = {
        "sub": user_id,
        "email": email,
        "exp": expire
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        token = credentials.credentials
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")
        user = await db.users.find_one({"id": user_id}, {"_id": 0})
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

# =============================================================================
# AUTH ROUTES
# =============================================================================

@api_router.post("/auth/register", response_model=TokenResponse)
async def register(user: UserCreate):
    existing = await db.users.find_one({"email": user.email}, {"_id": 0})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    user_id = str(uuid.uuid4())
    hashed_pw = hash_password(user.password)
    now = datetime.now(timezone.utc).isoformat()
    
    user_doc = {
        "id": user_id,
        "email": user.email,
        "name": user.name,
        "password": hashed_pw,
        "role": user.role,
        "created_at": now
    }
    await db.users.insert_one(user_doc)
    
    token = create_access_token(user_id, user.email)
    user_response = UserResponse(
        id=user_id,
        email=user.email,
        name=user.name,
        role=user.role,
        created_at=now
    )
    return TokenResponse(access_token=token, user=user_response)

@api_router.post("/auth/login", response_model=TokenResponse)
async def login(credentials: UserLogin):
    user = await db.users.find_one({"email": credentials.email}, {"_id": 0})
    if not user or not verify_password(credentials.password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    
    token = create_access_token(user["id"], user["email"])
    user_response = UserResponse(
        id=user["id"],
        email=user["email"],
        name=user["name"],
        role=user["role"],
        created_at=user["created_at"]
    )
    return TokenResponse(access_token=token, user=user_response)

@api_router.get("/auth/me", response_model=UserResponse)
async def get_me(current_user: dict = Depends(get_current_user)):
    return UserResponse(**current_user)

# =============================================================================
# USER MANAGEMENT ROUTES
# =============================================================================

@api_router.get("/users", response_model=List[UserResponse])
async def get_users(current_user: dict = Depends(get_current_user)):
    users = await db.users.find({}, {"_id": 0, "password": 0}).to_list(1000)
    return [UserResponse(**u) for u in users]

@api_router.post("/users", response_model=UserResponse)
async def create_user(user: UserCreate, current_user: dict = Depends(get_current_user)):
    existing = await db.users.find_one({"email": user.email}, {"_id": 0})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    user_id = str(uuid.uuid4())
    hashed_pw = hash_password(user.password)
    now = datetime.now(timezone.utc).isoformat()
    
    user_doc = {
        "id": user_id,
        "email": user.email,
        "name": user.name,
        "password": hashed_pw,
        "role": user.role,
        "created_at": now
    }
    await db.users.insert_one(user_doc)
    return UserResponse(id=user_id, email=user.email, name=user.name, role=user.role, created_at=now)

@api_router.put("/users/{user_id}", response_model=UserResponse)
async def update_user(user_id: str, user: UserBase, current_user: dict = Depends(get_current_user)):
    existing = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="User not found")
    
    await db.users.update_one(
        {"id": user_id},
        {"$set": {"email": user.email, "name": user.name, "role": user.role}}
    )
    updated = await db.users.find_one({"id": user_id}, {"_id": 0, "password": 0})
    return UserResponse(**updated)

@api_router.delete("/users/{user_id}")
async def delete_user(user_id: str, current_user: dict = Depends(get_current_user)):
    result = await db.users.delete_one({"id": user_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": "User deleted successfully"}

# =============================================================================
# CATEGORY ROUTES
# =============================================================================

@api_router.get("/categories", response_model=List[CategoryResponse])
async def get_categories(current_user: dict = Depends(get_current_user)):
    categories = await db.categories.find({}, {"_id": 0}).to_list(1000)
    return [CategoryResponse(**c) for c in categories]

@api_router.post("/categories", response_model=CategoryResponse)
async def create_category(category: CategoryCreate, current_user: dict = Depends(get_current_user)):
    cat_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    
    cat_doc = {
        "id": cat_id,
        "name": category.name,
        "description": category.description or "",
        "default_percentage": category.default_percentage,
        "created_at": now
    }
    await db.categories.insert_one(cat_doc)
    return CategoryResponse(**cat_doc)

@api_router.put("/categories/{category_id}", response_model=CategoryResponse)
async def update_category(category_id: str, category: CategoryBase, current_user: dict = Depends(get_current_user)):
    existing = await db.categories.find_one({"id": category_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Category not found")
    
    await db.categories.update_one(
        {"id": category_id},
        {"$set": {
            "name": category.name,
            "description": category.description or "",
            "default_percentage": category.default_percentage
        }}
    )
    updated = await db.categories.find_one({"id": category_id}, {"_id": 0})
    return CategoryResponse(**updated)

@api_router.delete("/categories/{category_id}")
async def delete_category(category_id: str, current_user: dict = Depends(get_current_user)):
    # Check if there are subcategories using this category
    subcats = await db.subcategories.find({"category_id": category_id}, {"_id": 0}).to_list(1)
    if subcats:
        raise HTTPException(status_code=400, detail="Cannot delete category with existing sub-categories")
    
    result = await db.categories.delete_one({"id": category_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Category not found")
    return {"message": "Category deleted successfully"}

# =============================================================================
# SUB-CATEGORY ROUTES
# =============================================================================

@api_router.get("/subcategories", response_model=List[SubCategoryResponse])
async def get_subcategories(category_id: Optional[str] = None, current_user: dict = Depends(get_current_user)):
    query = {"category_id": category_id} if category_id else {}
    subcats = await db.subcategories.find(query, {"_id": 0}).to_list(1000)
    
    # Get category names
    for subcat in subcats:
        cat = await db.categories.find_one({"id": subcat["category_id"]}, {"_id": 0})
        subcat["category_name"] = cat["name"] if cat else ""
    
    return [SubCategoryResponse(**s) for s in subcats]

@api_router.post("/subcategories", response_model=SubCategoryResponse)
async def create_subcategory(subcat: SubCategoryCreate, current_user: dict = Depends(get_current_user)):
    # Verify category exists
    cat = await db.categories.find_one({"id": subcat.category_id}, {"_id": 0})
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    
    subcat_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    
    subcat_doc = {
        "id": subcat_id,
        "name": subcat.name,
        "category_id": subcat.category_id,
        "description": subcat.description or "",
        "default_percentage": subcat.default_percentage,
        "created_at": now
    }
    await db.subcategories.insert_one(subcat_doc)
    
    response_doc = {**subcat_doc, "category_name": cat["name"]}
    return SubCategoryResponse(**response_doc)

@api_router.put("/subcategories/{subcat_id}", response_model=SubCategoryResponse)
async def update_subcategory(subcat_id: str, subcat: SubCategoryBase, current_user: dict = Depends(get_current_user)):
    existing = await db.subcategories.find_one({"id": subcat_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Sub-category not found")
    
    # Verify category exists
    cat = await db.categories.find_one({"id": subcat.category_id}, {"_id": 0})
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    
    await db.subcategories.update_one(
        {"id": subcat_id},
        {"$set": {
            "name": subcat.name,
            "category_id": subcat.category_id,
            "description": subcat.description or "",
            "default_percentage": subcat.default_percentage
        }}
    )
    updated = await db.subcategories.find_one({"id": subcat_id}, {"_id": 0})
    updated["category_name"] = cat["name"]
    return SubCategoryResponse(**updated)

@api_router.delete("/subcategories/{subcat_id}")
async def delete_subcategory(subcat_id: str, current_user: dict = Depends(get_current_user)):
    # Check if vendors use this subcategory
    vendors = await db.vendors.find({"sub_category_id": subcat_id}, {"_id": 0}).to_list(1)
    if vendors:
        raise HTTPException(status_code=400, detail="Cannot delete sub-category with existing vendors")
    
    result = await db.subcategories.delete_one({"id": subcat_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Sub-category not found")
    return {"message": "Sub-category deleted successfully"}

# =============================================================================
# VENDOR ROUTES
# =============================================================================

@api_router.get("/vendors", response_model=List[VendorResponse])
async def get_vendors(sub_category_id: Optional[str] = None, current_user: dict = Depends(get_current_user)):
    query = {"sub_category_id": sub_category_id} if sub_category_id else {}
    vendors = await db.vendors.find(query, {"_id": 0}).to_list(1000)
    
    # Get subcategory names
    for vendor in vendors:
        subcat = await db.subcategories.find_one({"id": vendor["sub_category_id"]}, {"_id": 0})
        vendor["sub_category_name"] = subcat["name"] if subcat else ""
    
    return [VendorResponse(**v) for v in vendors]

@api_router.post("/vendors", response_model=VendorResponse)
async def create_vendor(vendor: VendorCreate, current_user: dict = Depends(get_current_user)):
    # Verify subcategory exists
    subcat = await db.subcategories.find_one({"id": vendor.sub_category_id}, {"_id": 0})
    if not subcat:
        raise HTTPException(status_code=404, detail="Sub-category not found")
    
    vendor_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    
    vendor_doc = {
        "id": vendor_id,
        "name": vendor.name,
        "sub_category_id": vendor.sub_category_id,
        "contact": vendor.contact,
        "email": vendor.email or "",
        "price_tier": vendor.price_tier,
        "pax": vendor.pax or "A",
        "min_price": vendor.min_price,
        "max_price": vendor.max_price,
        "notes": vendor.notes or "",
        "created_at": now
    }
    await db.vendors.insert_one(vendor_doc)
    
    response_doc = {**vendor_doc, "sub_category_name": subcat["name"]}
    del response_doc["_id"]
    
    # Log the action
    log_action(f"Vendor created: {vendor.name} (ID: {vendor_id})")
    
    return VendorResponse(**response_doc)

@api_router.put("/vendors/{vendor_id}", response_model=VendorResponse)
async def update_vendor(vendor_id: str, vendor: VendorBase, current_user: dict = Depends(get_current_user)):
    existing = await db.vendors.find_one({"id": vendor_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Vendor not found")
    
    # Verify subcategory exists
    subcat = await db.subcategories.find_one({"id": vendor.sub_category_id}, {"_id": 0})
    if not subcat:
        raise HTTPException(status_code=404, detail="Sub-category not found")
    
    await db.vendors.update_one(
        {"id": vendor_id},
        {"$set": {
            "name": vendor.name,
            "sub_category_id": vendor.sub_category_id,
            "contact": vendor.contact,
            "email": vendor.email or "",
            "price_tier": vendor.price_tier,
            "pax": vendor.pax or "A",
            "min_price": vendor.min_price,
            "max_price": vendor.max_price,
            "notes": vendor.notes or ""
        }}
    )
    updated = await db.vendors.find_one({"id": vendor_id}, {"_id": 0})
    updated["sub_category_name"] = subcat["name"]
    
    # Log the action
    log_action(f"Vendor updated: {vendor.name} (ID: {vendor_id})")
    
    return VendorResponse(**updated)

@api_router.delete("/vendors/{vendor_id}")
async def delete_vendor(vendor_id: str, current_user: dict = Depends(get_current_user)):
    result = await db.vendors.delete_one({"id": vendor_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Vendor not found")
    return {"message": "Vendor deleted successfully"}

# =============================================================================
# BUDGET PLAN ROUTES
# =============================================================================

async def get_vendor_matches(allocations: List[BudgetAllocation], pax: str = "A") -> List[VendorMatch]:
    matches = []
    for alloc in allocations:
        subcat = await db.subcategories.find_one({"id": alloc.sub_category_id}, {"_id": 0})
        subcat_name = subcat["name"] if subcat else ""
        
        # Filter vendors by sub_category and pax
        vendors = await db.vendors.find(
            {"sub_category_id": alloc.sub_category_id, "pax": pax},
            {"_id": 0}
        ).to_list(100)
        
        # If no vendors with matching pax, try all vendors in subcategory
        if not vendors:
            vendors = await db.vendors.find(
                {"sub_category_id": alloc.sub_category_id},
                {"_id": 0}
            ).to_list(100)
        
        best_vendor = None
        for vendor in vendors:
            if vendor["min_price"] <= alloc.amount <= vendor["max_price"]:
                best_vendor = vendor
                break
            elif vendor["min_price"] <= alloc.amount:
                best_vendor = vendor
        
        if not best_vendor and vendors:
            # Get the cheapest vendor if none match
            best_vendor = min(vendors, key=lambda v: v["min_price"])
        
        match = VendorMatch(
            sub_category_id=alloc.sub_category_id,
            sub_category_name=subcat_name,
            allocated_amount=alloc.amount,
            vendor_id=best_vendor["id"] if best_vendor else None,
            vendor_name=best_vendor["name"] if best_vendor else None,
            vendor_contact=best_vendor["contact"] if best_vendor else None,
            vendor_price_tier=best_vendor["price_tier"] if best_vendor else None,
            vendor_pax=best_vendor.get("pax") if best_vendor else None,
            vendor_price_range=f"Rp {best_vendor['min_price']:,.0f} - Rp {best_vendor['max_price']:,.0f}" if best_vendor else None
        )
        matches.append(match)
    
    return matches

@api_router.get("/budget-plans", response_model=List[BudgetPlanResponse])
async def get_budget_plans(current_user: dict = Depends(get_current_user)):
    plans = await db.budget_plans.find({}, {"_id": 0}).to_list(1000)
    return [BudgetPlanResponse(**p) for p in plans]

@api_router.get("/budget-plans/{plan_id}", response_model=BudgetPlanResponse)
async def get_budget_plan(plan_id: str, current_user: dict = Depends(get_current_user)):
    plan = await db.budget_plans.find_one({"id": plan_id}, {"_id": 0})
    if not plan:
        raise HTTPException(status_code=404, detail="Budget plan not found")
    return BudgetPlanResponse(**plan)

@api_router.post("/budget-plans", response_model=BudgetPlanResponse)
async def create_budget_plan(plan: BudgetPlanCreate, current_user: dict = Depends(get_current_user)):
    plan_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    
    # Get vendor matches with pax filter
    vendor_matches = await get_vendor_matches(plan.allocations, plan.pax)
    
    plan_doc = {
        "id": plan_id,
        "name": plan.name,
        "client_name": plan.client_name,
        "client_email": plan.client_email or "",
        "total_budget": plan.total_budget,
        "pax": plan.pax or "A",
        "allocations": [a.model_dump() for a in plan.allocations],
        "vendor_matches": [m.model_dump() for m in vendor_matches],
        "notes": plan.notes or "",
        "created_at": now
    }
    await db.budget_plans.insert_one(plan_doc)
    
    # Log the action
    log_action(f"Budget plan created: {plan.name} for {plan.client_name} (ID: {plan_id})")
    
    response_doc = {**plan_doc}
    del response_doc["_id"]
    return BudgetPlanResponse(**response_doc)

@api_router.put("/budget-plans/{plan_id}", response_model=BudgetPlanResponse)
async def update_budget_plan(plan_id: str, plan: BudgetPlanBase, current_user: dict = Depends(get_current_user)):
    existing = await db.budget_plans.find_one({"id": plan_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Budget plan not found")
    
    # Get vendor matches with pax filter
    vendor_matches = await get_vendor_matches(plan.allocations, plan.pax)
    
    await db.budget_plans.update_one(
        {"id": plan_id},
        {"$set": {
            "name": plan.name,
            "client_name": plan.client_name,
            "client_email": plan.client_email or "",
            "total_budget": plan.total_budget,
            "pax": plan.pax or "A",
            "allocations": [a.model_dump() for a in plan.allocations],
            "vendor_matches": [m.model_dump() for m in vendor_matches],
            "notes": plan.notes or ""
        }}
    )
    updated = await db.budget_plans.find_one({"id": plan_id}, {"_id": 0})
    
    # Log the action
    log_action(f"Budget plan updated: {plan.name} (ID: {plan_id})")
    
    return BudgetPlanResponse(**updated)

@api_router.delete("/budget-plans/{plan_id}")
async def delete_budget_plan(plan_id: str, current_user: dict = Depends(get_current_user)):
    result = await db.budget_plans.delete_one({"id": plan_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Budget plan not found")
    return {"message": "Budget plan deleted successfully"}

# =============================================================================
# VENDOR MATCHING ROUTE
# =============================================================================

@api_router.post("/vendor-match", response_model=List[VendorMatch])
async def match_vendors(req: VendorMatchRequest, current_user: dict = Depends(get_current_user)):
    return await get_vendor_matches(req.allocations, req.pax)

# =============================================================================
# PDF GENERATION
# =============================================================================

def generate_budget_pdf(plan: dict) -> BytesIO:
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.5*inch, bottomMargin=0.5*inch)
    
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        textColor=colors.HexColor('#69111F'),
        spaceAfter=20,
        alignment=1
    )
    subtitle_style = ParagraphStyle(
        'CustomSubtitle',
        parent=styles['Normal'],
        fontSize=12,
        textColor=colors.HexColor('#585858'),
        alignment=1,
        spaceAfter=30
    )
    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading2'],
        fontSize=14,
        textColor=colors.HexColor('#69111F'),
        spaceBefore=20,
        spaceAfter=10
    )
    
    elements = []
    
    # Title
    elements.append(Paragraph("KNOTS Wedding Budget Plan", title_style))
    elements.append(Paragraph(f"Prepared for: {plan.get('client_name', 'N/A')}", subtitle_style))
    
    # Plan Details
    elements.append(Paragraph("Budget Overview", heading_style))
    
    # Format budget as Rupiah
    total_budget = plan.get('total_budget', 0)
    formatted_budget = f"Rp {total_budget:,.0f}"
    
    details_data = [
        ["Plan Name:", plan.get('name', 'N/A')],
        ["Client Email:", plan.get('client_email', 'N/A')],
        ["Total Budget:", formatted_budget],
        ["Created:", plan.get('created_at', 'N/A')[:10] if plan.get('created_at') else 'N/A']
    ]
    
    details_table = Table(details_data, colWidths=[2*inch, 4*inch])
    details_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor('#69111F')),
        ('TEXTCOLOR', (1, 0), (1, -1), colors.HexColor('#1A1A1A')),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    elements.append(details_table)
    elements.append(Spacer(1, 20))
    
    # Budget Allocations
    elements.append(Paragraph("Budget Allocations & Vendor Recommendations", heading_style))
    
    alloc_data = [["Sub-Category", "Allocated", "%", "Vendor", "Price Range"]]
    
    vendor_matches = plan.get('vendor_matches', [])
    for match in vendor_matches:
        allocated = match.get('allocated_amount', 0)
        percentage = (allocated / total_budget) * 100 if total_budget > 0 else 0
        alloc_data.append([
            match.get('sub_category_name', 'N/A'),
            f"Rp {allocated:,.0f}",
            f"{percentage:.1f}%",
            match.get('vendor_name', 'No match') or 'No match',
            match.get('vendor_price_range', 'N/A') or 'N/A'
        ])
    
    alloc_table = Table(alloc_data, colWidths=[1.5*inch, 1.2*inch, 0.6*inch, 1.5*inch, 1.5*inch])
    alloc_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#F2EBE3')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#69111F')),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('ALIGN', (1, 0), (2, -1), 'RIGHT'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E6DCD3')),
    ]))
    elements.append(alloc_table)
    
    # Notes
    if plan.get('notes'):
        elements.append(Spacer(1, 20))
        elements.append(Paragraph("Notes", heading_style))
        elements.append(Paragraph(plan.get('notes'), styles['Normal']))
    
    # Footer
    elements.append(Spacer(1, 40))
    footer_style = ParagraphStyle(
        'Footer',
        parent=styles['Normal'],
        fontSize=8,
        textColor=colors.HexColor('#8A8A8A'),
        alignment=1
    )
    elements.append(Paragraph("Generated by KNOTS Wedding Budget Planner", footer_style))
    
    # Build PDF with watermark
    def add_watermark(canvas, doc):
        """Add watermark to each page"""
        canvas.saveState()
        try:
            from reportlab.lib.utils import ImageReader
            import urllib.request
            logo_url = "https://customer-assets.emergentagent.com/job_budget-coordinator/artifacts/tpgkau8k_Knots%20png.png"
            canvas.setFillAlpha(0.1)
            logo_data = urllib.request.urlopen(logo_url).read()
            logo_buffer = BytesIO(logo_data)
            img = ImageReader(logo_buffer)
            page_width, page_height = letter
            img_width = 300
            img_height = 300
            x = (page_width - img_width) / 2
            y = (page_height - img_height) / 2
            canvas.drawImage(img, x, y, width=img_width, height=img_height, mask='auto', preserveAspectRatio=True)
        except Exception as e:
            logger.warning(f"Could not add watermark: {e}")
        canvas.restoreState()
    
    doc.build(elements, onFirstPage=add_watermark, onLaterPages=add_watermark)
    buffer.seek(0)
    return buffer

@api_router.get("/budget-plans/{plan_id}/pdf")
async def download_budget_pdf(plan_id: str, current_user: dict = Depends(get_current_user)):
    plan = await db.budget_plans.find_one({"id": plan_id}, {"_id": 0})
    if not plan:
        raise HTTPException(status_code=404, detail="Budget plan not found")
    
    pdf_buffer = generate_budget_pdf(plan)
    
    # Format filename: planname_yyyymmdd
    import re
    safe_name = re.sub(r'[^a-zA-Z0-9]', '_', plan.get('name', 'plan'))
    date_str = datetime.now().strftime('%Y%m%d')
    filename = f'{safe_name}_{date_str}.pdf'
    
    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

# =============================================================================
# EMAIL SENDING
# =============================================================================

@api_router.post("/budget-plans/{plan_id}/email")
async def email_budget_pdf(plan_id: str, email_req: EmailRequest, current_user: dict = Depends(get_current_user)):
    plan = await db.budget_plans.find_one({"id": plan_id}, {"_id": 0})
    if not plan:
        raise HTTPException(status_code=404, detail="Budget plan not found")
    
    # Check SMTP configuration
    if not SMTP_CONFIG["host"] or not SMTP_CONFIG["user"]:
        raise HTTPException(status_code=500, detail="Email service not configured")
    
    # Generate PDF
    pdf_buffer = generate_budget_pdf(plan)
    pdf_content = pdf_buffer.getvalue()
    
    # Create email
    msg = MIMEMultipart()
    msg['From'] = SMTP_CONFIG["user"]
    msg['To'] = email_req.to_email
    msg['Subject'] = f"Wedding Budget Plan - {plan.get('name', 'Budget Summary')}"
    
    body = f"""
Dear {plan.get('client_name', 'Valued Client')},

Please find attached your wedding budget plan summary prepared by KNOTS Wedding Budget Planner.

Plan Details:
- Plan Name: {plan.get('name', 'N/A')}
- Total Budget: ${plan.get('total_budget', 0):,.2f}

If you have any questions, please don't hesitate to contact us.

Best regards,
KNOTS Wedding Planning Team
    """
    msg.attach(MIMEText(body, 'plain'))
    
    # Attach PDF
    attachment = MIMEBase('application', 'pdf')
    attachment.set_payload(pdf_content)
    encoders.encode_base64(attachment)
    attachment.add_header('Content-Disposition', f'attachment; filename=budget_plan_{plan_id}.pdf')
    msg.attach(attachment)
    
    try:
        if SMTP_CONFIG["use_ssl"]:
            await aiosmtplib.send(
                msg,
                hostname=SMTP_CONFIG["host"],
                port=SMTP_CONFIG["port"],
                username=SMTP_CONFIG["user"],
                password=SMTP_CONFIG["password"],
                use_tls=True
            )
        else:
            await aiosmtplib.send(
                msg,
                hostname=SMTP_CONFIG["host"],
                port=SMTP_CONFIG["port"],
                username=SMTP_CONFIG["user"],
                password=SMTP_CONFIG["password"],
                start_tls=True
            )
        
        return {"message": f"Email sent successfully to {email_req.to_email}"}
    except Exception as e:
        logger.error(f"Email sending failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to send email: {str(e)}")

# =============================================================================
# LOGS API
# =============================================================================

@api_router.get("/logs/dates")
async def get_log_dates(current_user: dict = Depends(get_current_user)):
    """Get list of available log dates"""
    try:
        log_files = list(LOGS_DIR.glob('*.log'))
        dates = []
        for f in log_files:
            date_str = f.stem
            if len(date_str) == 8 and date_str.isdigit():
                formatted = f'{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}'
                dates.append({'date': formatted, 'filename': f.name})
        dates.sort(key=lambda x: x['date'], reverse=True)
        return dates
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@api_router.get("/logs/{date}")
async def get_log_content(date: str, current_user: dict = Depends(get_current_user)):
    """Get log content for a specific date (format: yyyymmdd or yyyy-mm-dd)"""
    try:
        clean_date = date.replace('-', '')
        log_file = LOGS_DIR / f'{clean_date}.log'
        
        if not log_file.exists():
            return {'date': date, 'content': 'No logs found for this date.', 'lines': []}
        
        with open(log_file, 'r', encoding='utf-8') as f:
            content = f.read()
            lines = content.strip().split('\n') if content.strip() else []
        
        return {
            'date': date,
            'content': content,
            'lines': lines
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# =============================================================================
# HEALTH CHECK
# =============================================================================

@api_router.get("/health")
async def health_check():
    return {"status": "healthy", "timestamp": datetime.now(timezone.utc).isoformat()}

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
