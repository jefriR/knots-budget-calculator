from fastapi import FastAPI, APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy import String, Float, Text, DateTime, ForeignKey, select, delete, update
from sqlalchemy.sql import func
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
import json

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MySQL connection
MYSQL_URL = os.environ.get('MYSQL_URL', 'mysql+aiomysql://root:password@localhost:3306/knots_wedding')
engine = create_async_engine(MYSQL_URL, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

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

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# =============================================================================
# SQLAlchemy Models
# =============================================================================

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), default="admin")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

class Category(Base):
    __tablename__ = "categories"
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    default_percentage: Mapped[float] = mapped_column(Float, default=20.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    
    subcategories: Mapped[List["SubCategory"]] = relationship(back_populates="category", cascade="all, delete-orphan")

class SubCategory(Base):
    __tablename__ = "subcategories"
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category_id: Mapped[str] = mapped_column(String(36), ForeignKey("categories.id"), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    default_percentage: Mapped[float] = mapped_column(Float, default=10.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    
    category: Mapped["Category"] = relationship(back_populates="subcategories")
    vendors: Mapped[List["Vendor"]] = relationship(back_populates="subcategory", cascade="all, delete-orphan")

class Vendor(Base):
    __tablename__ = "vendors"
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    sub_category_id: Mapped[str] = mapped_column(String(36), ForeignKey("subcategories.id"), nullable=False)
    contact: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), default="")
    price_tier: Mapped[str] = mapped_column(String(50), nullable=False)  # Budget, Mid, Premium
    min_price: Mapped[float] = mapped_column(Float, default=0)
    max_price: Mapped[float] = mapped_column(Float, default=0)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    
    subcategory: Mapped["SubCategory"] = relationship(back_populates="vendors")

class BudgetPlan(Base):
    __tablename__ = "budget_plans"
    
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    client_name: Mapped[str] = mapped_column(String(255), nullable=False)
    client_email: Mapped[str] = mapped_column(String(255), default="")
    total_budget: Mapped[float] = mapped_column(Float, nullable=False)
    allocations: Mapped[str] = mapped_column(Text, default="[]")  # JSON string
    vendor_matches: Mapped[str] = mapped_column(Text, default="[]")  # JSON string
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

# =============================================================================
# Pydantic Models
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
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    name: str
    role: str
    created_at: datetime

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
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    description: str
    default_percentage: float
    created_at: datetime

class SubCategoryBase(BaseModel):
    name: str
    category_id: str
    description: Optional[str] = ""
    default_percentage: float = 10.0

class SubCategoryCreate(SubCategoryBase):
    pass

class SubCategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    category_id: str
    category_name: Optional[str] = ""
    description: str
    default_percentage: float
    created_at: datetime

class VendorBase(BaseModel):
    name: str
    sub_category_id: str
    contact: str
    email: Optional[str] = ""
    price_tier: str
    min_price: float = 0
    max_price: float = 0
    notes: Optional[str] = ""

class VendorCreate(VendorBase):
    pass

class VendorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    sub_category_id: str
    sub_category_name: Optional[str] = ""
    contact: str
    email: str
    price_tier: str
    min_price: float
    max_price: float
    notes: str
    created_at: datetime

class BudgetAllocation(BaseModel):
    sub_category_id: str
    percentage: float
    amount: float

class BudgetPlanBase(BaseModel):
    name: str
    client_name: str
    client_email: Optional[str] = ""
    total_budget: float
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
    vendor_price_range: Optional[str] = None

class BudgetPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    client_name: str
    client_email: str
    total_budget: float
    allocations: List[BudgetAllocation]
    vendor_matches: Optional[List[VendorMatch]] = []
    notes: str
    created_at: datetime

class EmailRequest(BaseModel):
    to_email: EmailStr
    budget_plan_id: str

# =============================================================================
# Database Session Dependency
# =============================================================================

async def get_db():
    async with async_session() as session:
        yield session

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

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security), db: AsyncSession = Depends(get_db)):
    try:
        token = credentials.credentials
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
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
async def register(user: UserCreate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == user.email))
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    new_user = User(
        email=user.email,
        name=user.name,
        password=hash_password(user.password),
        role=user.role
    )
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    
    token = create_access_token(new_user.id, new_user.email)
    return TokenResponse(
        access_token=token,
        user=UserResponse.model_validate(new_user)
    )

@api_router.post("/auth/login", response_model=TokenResponse)
async def login(credentials: UserLogin, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == credentials.email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(credentials.password, user.password):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    
    token = create_access_token(user.id, user.email)
    return TokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user)
    )

@api_router.get("/auth/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return UserResponse.model_validate(current_user)

# =============================================================================
# USER MANAGEMENT ROUTES
# =============================================================================

@api_router.get("/users", response_model=List[UserResponse])
async def get_users(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User))
    users = result.scalars().all()
    return [UserResponse.model_validate(u) for u in users]

@api_router.post("/users", response_model=UserResponse)
async def create_user(user: UserCreate, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == user.email))
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    new_user = User(
        email=user.email,
        name=user.name,
        password=hash_password(user.password),
        role=user.role
    )
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    return UserResponse.model_validate(new_user)

@api_router.put("/users/{user_id}", response_model=UserResponse)
async def update_user(user_id: str, user: UserBase, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.id == user_id))
    existing = result.scalar_one_or_none()
    if not existing:
        raise HTTPException(status_code=404, detail="User not found")
    
    existing.email = user.email
    existing.name = user.name
    existing.role = user.role
    await db.commit()
    await db.refresh(existing)
    return UserResponse.model_validate(existing)

@api_router.delete("/users/{user_id}")
async def delete_user(user_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    await db.delete(user)
    await db.commit()
    return {"message": "User deleted successfully"}

# =============================================================================
# CATEGORY ROUTES
# =============================================================================

@api_router.get("/categories", response_model=List[CategoryResponse])
async def get_categories(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Category))
    categories = result.scalars().all()
    return [CategoryResponse.model_validate(c) for c in categories]

@api_router.post("/categories", response_model=CategoryResponse)
async def create_category(category: CategoryCreate, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    new_category = Category(
        name=category.name,
        description=category.description or "",
        default_percentage=category.default_percentage
    )
    db.add(new_category)
    await db.commit()
    await db.refresh(new_category)
    return CategoryResponse.model_validate(new_category)

@api_router.put("/categories/{category_id}", response_model=CategoryResponse)
async def update_category(category_id: str, category: CategoryBase, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Category).where(Category.id == category_id))
    existing = result.scalar_one_or_none()
    if not existing:
        raise HTTPException(status_code=404, detail="Category not found")
    
    existing.name = category.name
    existing.description = category.description or ""
    existing.default_percentage = category.default_percentage
    await db.commit()
    await db.refresh(existing)
    return CategoryResponse.model_validate(existing)

@api_router.delete("/categories/{category_id}")
async def delete_category(category_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(SubCategory).where(SubCategory.category_id == category_id))
    subcats = result.scalars().first()
    if subcats:
        raise HTTPException(status_code=400, detail="Cannot delete category with existing sub-categories")
    
    result = await db.execute(select(Category).where(Category.id == category_id))
    category = result.scalar_one_or_none()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")
    
    await db.delete(category)
    await db.commit()
    return {"message": "Category deleted successfully"}

# =============================================================================
# SUB-CATEGORY ROUTES
# =============================================================================

@api_router.get("/subcategories", response_model=List[SubCategoryResponse])
async def get_subcategories(category_id: Optional[str] = None, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if category_id:
        result = await db.execute(select(SubCategory).where(SubCategory.category_id == category_id))
    else:
        result = await db.execute(select(SubCategory))
    
    subcats = result.scalars().all()
    responses = []
    for sc in subcats:
        cat_result = await db.execute(select(Category).where(Category.id == sc.category_id))
        cat = cat_result.scalar_one_or_none()
        resp = SubCategoryResponse(
            id=sc.id,
            name=sc.name,
            category_id=sc.category_id,
            category_name=cat.name if cat else "",
            description=sc.description,
            default_percentage=sc.default_percentage,
            created_at=sc.created_at
        )
        responses.append(resp)
    return responses

@api_router.post("/subcategories", response_model=SubCategoryResponse)
async def create_subcategory(subcat: SubCategoryCreate, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    cat_result = await db.execute(select(Category).where(Category.id == subcat.category_id))
    cat = cat_result.scalar_one_or_none()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    
    new_subcat = SubCategory(
        name=subcat.name,
        category_id=subcat.category_id,
        description=subcat.description or "",
        default_percentage=subcat.default_percentage
    )
    db.add(new_subcat)
    await db.commit()
    await db.refresh(new_subcat)
    
    return SubCategoryResponse(
        id=new_subcat.id,
        name=new_subcat.name,
        category_id=new_subcat.category_id,
        category_name=cat.name,
        description=new_subcat.description,
        default_percentage=new_subcat.default_percentage,
        created_at=new_subcat.created_at
    )

@api_router.put("/subcategories/{subcat_id}", response_model=SubCategoryResponse)
async def update_subcategory(subcat_id: str, subcat: SubCategoryBase, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(SubCategory).where(SubCategory.id == subcat_id))
    existing = result.scalar_one_or_none()
    if not existing:
        raise HTTPException(status_code=404, detail="Sub-category not found")
    
    cat_result = await db.execute(select(Category).where(Category.id == subcat.category_id))
    cat = cat_result.scalar_one_or_none()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    
    existing.name = subcat.name
    existing.category_id = subcat.category_id
    existing.description = subcat.description or ""
    existing.default_percentage = subcat.default_percentage
    await db.commit()
    await db.refresh(existing)
    
    return SubCategoryResponse(
        id=existing.id,
        name=existing.name,
        category_id=existing.category_id,
        category_name=cat.name,
        description=existing.description,
        default_percentage=existing.default_percentage,
        created_at=existing.created_at
    )

@api_router.delete("/subcategories/{subcat_id}")
async def delete_subcategory(subcat_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    vendor_result = await db.execute(select(Vendor).where(Vendor.sub_category_id == subcat_id))
    vendors = vendor_result.scalars().first()
    if vendors:
        raise HTTPException(status_code=400, detail="Cannot delete sub-category with existing vendors")
    
    result = await db.execute(select(SubCategory).where(SubCategory.id == subcat_id))
    subcat = result.scalar_one_or_none()
    if not subcat:
        raise HTTPException(status_code=404, detail="Sub-category not found")
    
    await db.delete(subcat)
    await db.commit()
    return {"message": "Sub-category deleted successfully"}

# =============================================================================
# VENDOR ROUTES
# =============================================================================

@api_router.get("/vendors", response_model=List[VendorResponse])
async def get_vendors(sub_category_id: Optional[str] = None, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if sub_category_id:
        result = await db.execute(select(Vendor).where(Vendor.sub_category_id == sub_category_id))
    else:
        result = await db.execute(select(Vendor))
    
    vendors = result.scalars().all()
    responses = []
    for v in vendors:
        sc_result = await db.execute(select(SubCategory).where(SubCategory.id == v.sub_category_id))
        sc = sc_result.scalar_one_or_none()
        resp = VendorResponse(
            id=v.id,
            name=v.name,
            sub_category_id=v.sub_category_id,
            sub_category_name=sc.name if sc else "",
            contact=v.contact,
            email=v.email,
            price_tier=v.price_tier,
            min_price=v.min_price,
            max_price=v.max_price,
            notes=v.notes,
            created_at=v.created_at
        )
        responses.append(resp)
    return responses

@api_router.post("/vendors", response_model=VendorResponse)
async def create_vendor(vendor: VendorCreate, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    sc_result = await db.execute(select(SubCategory).where(SubCategory.id == vendor.sub_category_id))
    sc = sc_result.scalar_one_or_none()
    if not sc:
        raise HTTPException(status_code=404, detail="Sub-category not found")
    
    new_vendor = Vendor(
        name=vendor.name,
        sub_category_id=vendor.sub_category_id,
        contact=vendor.contact,
        email=vendor.email or "",
        price_tier=vendor.price_tier,
        min_price=vendor.min_price,
        max_price=vendor.max_price,
        notes=vendor.notes or ""
    )
    db.add(new_vendor)
    await db.commit()
    await db.refresh(new_vendor)
    
    return VendorResponse(
        id=new_vendor.id,
        name=new_vendor.name,
        sub_category_id=new_vendor.sub_category_id,
        sub_category_name=sc.name,
        contact=new_vendor.contact,
        email=new_vendor.email,
        price_tier=new_vendor.price_tier,
        min_price=new_vendor.min_price,
        max_price=new_vendor.max_price,
        notes=new_vendor.notes,
        created_at=new_vendor.created_at
    )

@api_router.put("/vendors/{vendor_id}", response_model=VendorResponse)
async def update_vendor(vendor_id: str, vendor: VendorBase, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Vendor).where(Vendor.id == vendor_id))
    existing = result.scalar_one_or_none()
    if not existing:
        raise HTTPException(status_code=404, detail="Vendor not found")
    
    sc_result = await db.execute(select(SubCategory).where(SubCategory.id == vendor.sub_category_id))
    sc = sc_result.scalar_one_or_none()
    if not sc:
        raise HTTPException(status_code=404, detail="Sub-category not found")
    
    existing.name = vendor.name
    existing.sub_category_id = vendor.sub_category_id
    existing.contact = vendor.contact
    existing.email = vendor.email or ""
    existing.price_tier = vendor.price_tier
    existing.min_price = vendor.min_price
    existing.max_price = vendor.max_price
    existing.notes = vendor.notes or ""
    await db.commit()
    await db.refresh(existing)
    
    return VendorResponse(
        id=existing.id,
        name=existing.name,
        sub_category_id=existing.sub_category_id,
        sub_category_name=sc.name,
        contact=existing.contact,
        email=existing.email,
        price_tier=existing.price_tier,
        min_price=existing.min_price,
        max_price=existing.max_price,
        notes=existing.notes,
        created_at=existing.created_at
    )

@api_router.delete("/vendors/{vendor_id}")
async def delete_vendor(vendor_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Vendor).where(Vendor.id == vendor_id))
    vendor = result.scalar_one_or_none()
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    
    await db.delete(vendor)
    await db.commit()
    return {"message": "Vendor deleted successfully"}

# =============================================================================
# BUDGET PLAN ROUTES
# =============================================================================

async def get_vendor_matches_db(allocations: List[BudgetAllocation], db: AsyncSession) -> List[VendorMatch]:
    matches = []
    for alloc in allocations:
        sc_result = await db.execute(select(SubCategory).where(SubCategory.id == alloc.sub_category_id))
        sc = sc_result.scalar_one_or_none()
        subcat_name = sc.name if sc else ""
        
        vendor_result = await db.execute(select(Vendor).where(Vendor.sub_category_id == alloc.sub_category_id))
        vendors = vendor_result.scalars().all()
        
        best_vendor = None
        for vendor in vendors:
            if vendor.min_price <= alloc.amount <= vendor.max_price:
                best_vendor = vendor
                break
            elif vendor.min_price <= alloc.amount:
                best_vendor = vendor
        
        if not best_vendor and vendors:
            best_vendor = min(vendors, key=lambda v: v.min_price)
        
        match = VendorMatch(
            sub_category_id=alloc.sub_category_id,
            sub_category_name=subcat_name,
            allocated_amount=alloc.amount,
            vendor_id=best_vendor.id if best_vendor else None,
            vendor_name=best_vendor.name if best_vendor else None,
            vendor_contact=best_vendor.contact if best_vendor else None,
            vendor_price_tier=best_vendor.price_tier if best_vendor else None,
            vendor_price_range=f"${best_vendor.min_price:,.0f} - ${best_vendor.max_price:,.0f}" if best_vendor else None
        )
        matches.append(match)
    
    return matches

@api_router.get("/budget-plans", response_model=List[BudgetPlanResponse])
async def get_budget_plans(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(BudgetPlan))
    plans = result.scalars().all()
    responses = []
    for p in plans:
        allocations = json.loads(p.allocations) if p.allocations else []
        vendor_matches = json.loads(p.vendor_matches) if p.vendor_matches else []
        responses.append(BudgetPlanResponse(
            id=p.id,
            name=p.name,
            client_name=p.client_name,
            client_email=p.client_email,
            total_budget=p.total_budget,
            allocations=[BudgetAllocation(**a) for a in allocations],
            vendor_matches=[VendorMatch(**v) for v in vendor_matches],
            notes=p.notes,
            created_at=p.created_at
        ))
    return responses

@api_router.get("/budget-plans/{plan_id}", response_model=BudgetPlanResponse)
async def get_budget_plan(plan_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(BudgetPlan).where(BudgetPlan.id == plan_id))
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="Budget plan not found")
    
    allocations = json.loads(plan.allocations) if plan.allocations else []
    vendor_matches = json.loads(plan.vendor_matches) if plan.vendor_matches else []
    
    return BudgetPlanResponse(
        id=plan.id,
        name=plan.name,
        client_name=plan.client_name,
        client_email=plan.client_email,
        total_budget=plan.total_budget,
        allocations=[BudgetAllocation(**a) for a in allocations],
        vendor_matches=[VendorMatch(**v) for v in vendor_matches],
        notes=plan.notes,
        created_at=plan.created_at
    )

@api_router.post("/budget-plans", response_model=BudgetPlanResponse)
async def create_budget_plan(plan: BudgetPlanCreate, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    vendor_matches = await get_vendor_matches_db(plan.allocations, db)
    
    new_plan = BudgetPlan(
        name=plan.name,
        client_name=plan.client_name,
        client_email=plan.client_email or "",
        total_budget=plan.total_budget,
        allocations=json.dumps([a.model_dump() for a in plan.allocations]),
        vendor_matches=json.dumps([m.model_dump() for m in vendor_matches]),
        notes=plan.notes or ""
    )
    db.add(new_plan)
    await db.commit()
    await db.refresh(new_plan)
    
    return BudgetPlanResponse(
        id=new_plan.id,
        name=new_plan.name,
        client_name=new_plan.client_name,
        client_email=new_plan.client_email,
        total_budget=new_plan.total_budget,
        allocations=plan.allocations,
        vendor_matches=vendor_matches,
        notes=new_plan.notes,
        created_at=new_plan.created_at
    )

@api_router.put("/budget-plans/{plan_id}", response_model=BudgetPlanResponse)
async def update_budget_plan(plan_id: str, plan: BudgetPlanBase, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(BudgetPlan).where(BudgetPlan.id == plan_id))
    existing = result.scalar_one_or_none()
    if not existing:
        raise HTTPException(status_code=404, detail="Budget plan not found")
    
    vendor_matches = await get_vendor_matches_db(plan.allocations, db)
    
    existing.name = plan.name
    existing.client_name = plan.client_name
    existing.client_email = plan.client_email or ""
    existing.total_budget = plan.total_budget
    existing.allocations = json.dumps([a.model_dump() for a in plan.allocations])
    existing.vendor_matches = json.dumps([m.model_dump() for m in vendor_matches])
    existing.notes = plan.notes or ""
    await db.commit()
    await db.refresh(existing)
    
    return BudgetPlanResponse(
        id=existing.id,
        name=existing.name,
        client_name=existing.client_name,
        client_email=existing.client_email,
        total_budget=existing.total_budget,
        allocations=plan.allocations,
        vendor_matches=vendor_matches,
        notes=existing.notes,
        created_at=existing.created_at
    )

@api_router.delete("/budget-plans/{plan_id}")
async def delete_budget_plan(plan_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(BudgetPlan).where(BudgetPlan.id == plan_id))
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="Budget plan not found")
    
    await db.delete(plan)
    await db.commit()
    return {"message": "Budget plan deleted successfully"}

# =============================================================================
# VENDOR MATCHING ROUTE
# =============================================================================

@api_router.post("/vendor-match", response_model=List[VendorMatch])
async def match_vendors(allocations: List[BudgetAllocation], current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await get_vendor_matches_db(allocations, db)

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
    
    elements.append(Paragraph("KNOTS Wedding Budget Plan", title_style))
    elements.append(Paragraph(f"Prepared for: {plan.get('client_name', 'N/A')}", subtitle_style))
    
    elements.append(Paragraph("Budget Overview", heading_style))
    
    created_at = plan.get('created_at', '')
    if hasattr(created_at, 'isoformat'):
        created_at = created_at.isoformat()[:10]
    elif isinstance(created_at, str):
        created_at = created_at[:10]
    
    details_data = [
        ["Plan Name:", plan.get('name', 'N/A')],
        ["Client Email:", plan.get('client_email', 'N/A')],
        ["Total Budget:", f"${plan.get('total_budget', 0):,.2f}"],
        ["Created:", created_at or 'N/A']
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
    
    elements.append(Paragraph("Budget Allocations & Vendor Recommendations", heading_style))
    
    alloc_data = [["Sub-Category", "Allocated", "%", "Vendor", "Price Range"]]
    
    vendor_matches = plan.get('vendor_matches', [])
    for match in vendor_matches:
        if isinstance(match, dict):
            alloc_data.append([
                match.get('sub_category_name', 'N/A'),
                f"${match.get('allocated_amount', 0):,.2f}",
                f"{(match.get('allocated_amount', 0) / plan.get('total_budget', 1)) * 100:.1f}%",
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
    
    if plan.get('notes'):
        elements.append(Spacer(1, 20))
        elements.append(Paragraph("Notes", heading_style))
        elements.append(Paragraph(plan.get('notes'), styles['Normal']))
    
    elements.append(Spacer(1, 40))
    footer_style = ParagraphStyle(
        'Footer',
        parent=styles['Normal'],
        fontSize=8,
        textColor=colors.HexColor('#8A8A8A'),
        alignment=1
    )
    elements.append(Paragraph("Generated by KNOTS Wedding Budget Planner", footer_style))
    
    doc.build(elements)
    buffer.seek(0)
    return buffer

@api_router.get("/budget-plans/{plan_id}/pdf")
async def download_budget_pdf(plan_id: str, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(BudgetPlan).where(BudgetPlan.id == plan_id))
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="Budget plan not found")
    
    plan_dict = {
        'id': plan.id,
        'name': plan.name,
        'client_name': plan.client_name,
        'client_email': plan.client_email,
        'total_budget': plan.total_budget,
        'vendor_matches': json.loads(plan.vendor_matches) if plan.vendor_matches else [],
        'notes': plan.notes,
        'created_at': plan.created_at
    }
    
    pdf_buffer = generate_budget_pdf(plan_dict)
    
    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=budget_plan_{plan_id}.pdf"}
    )

# =============================================================================
# EMAIL SENDING
# =============================================================================

@api_router.post("/budget-plans/{plan_id}/email")
async def email_budget_pdf(plan_id: str, email_req: EmailRequest, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(BudgetPlan).where(BudgetPlan.id == plan_id))
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="Budget plan not found")
    
    if not SMTP_CONFIG["host"] or not SMTP_CONFIG["user"]:
        raise HTTPException(status_code=500, detail="Email service not configured")
    
    plan_dict = {
        'id': plan.id,
        'name': plan.name,
        'client_name': plan.client_name,
        'client_email': plan.client_email,
        'total_budget': plan.total_budget,
        'vendor_matches': json.loads(plan.vendor_matches) if plan.vendor_matches else [],
        'notes': plan.notes,
        'created_at': plan.created_at
    }
    
    pdf_buffer = generate_budget_pdf(plan_dict)
    pdf_content = pdf_buffer.getvalue()
    
    msg = MIMEMultipart()
    msg['From'] = SMTP_CONFIG["user"]
    msg['To'] = email_req.to_email
    msg['Subject'] = f"Wedding Budget Plan - {plan.name}"
    
    body = f"""
Dear {plan.client_name},

Please find attached your wedding budget plan summary prepared by KNOTS Wedding Budget Planner.

Plan Details:
- Plan Name: {plan.name}
- Total Budget: ${plan.total_budget:,.2f}

If you have any questions, please don't hesitate to contact us.

Best regards,
KNOTS Wedding Planning Team
    """
    msg.attach(MIMEText(body, 'plain'))
    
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

# =============================================================================
# DATABASE INITIALIZATION
# =============================================================================

@app.on_event("startup")
async def startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created")

@app.on_event("shutdown")
async def shutdown():
    await engine.dispose()
