from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timezone, timedelta
from io import BytesIO
import os
import uuid
import json
import logging
from pathlib import Path

# PDF Generation
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch

# Email
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# =============================================================================
# Flask App Configuration
# =============================================================================

app = Flask(__name__)

# Database Configuration
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get(
    'MYSQL_URL', 
    'mysql+pymysql://root:password@localhost:3306/knots_wedding'
)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
    'pool_recycle': 300,
    'pool_pre_ping': True
}

# JWT Configuration
app.config['JWT_SECRET_KEY'] = os.environ.get('JWT_SECRET', 'knots-wedding-secret-key-2024')
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(hours=24)

# CORS Configuration
CORS(app, resources={r"/api/*": {"origins": "*"}}, supports_credentials=True)

# Initialize Extensions
db = SQLAlchemy(app)
jwt = JWTManager(app)

# SMTP Configuration
SMTP_CONFIG = {
    "host": os.environ.get("SMTP_HOST", ""),
    "port": int(os.environ.get("SMTP_PORT", 465)),
    "user": os.environ.get("SMTP_USER", ""),
    "password": os.environ.get("SMTP_PASSWORD", ""),
    "use_ssl": os.environ.get("SMTP_USE_SSL", "true").lower() == "true",
}

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Logs directory
LOGS_DIR = ROOT_DIR / 'logs'
LOGS_DIR.mkdir(exist_ok=True)

def log_action(message):
    """Log an action to daily log file"""
    try:
        today = datetime.now().strftime('%Y%m%d')
        log_file = LOGS_DIR / f'{today}.log'
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(f'[{timestamp}] {message}\n')
    except Exception as e:
        logger.error(f"Failed to write log: {e}")

# =============================================================================
# Database Models
# =============================================================================

class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = db.Column(db.String(255), unique=True, nullable=False)
    name = db.Column(db.String(255), nullable=False)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(50), default='admin')
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    
    def to_dict(self):
        return {
            'id': self.id,
            'email': self.email,
            'name': self.name,
            'role': self.role,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class Category(db.Model):
    __tablename__ = 'categories'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, default='')
    default_percentage = db.Column(db.Float, default=20.0)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    
    subcategories = db.relationship('SubCategory', backref='category', lazy=True, cascade='all, delete-orphan')
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description or '',
            'default_percentage': self.default_percentage,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class SubCategory(db.Model):
    __tablename__ = 'subcategories'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = db.Column(db.String(255), nullable=False)
    category_id = db.Column(db.String(36), db.ForeignKey('categories.id'), nullable=False)
    description = db.Column(db.Text, default='')
    default_percentage = db.Column(db.Float, default=10.0)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    
    vendors = db.relationship('Vendor', backref='subcategory', lazy=True, cascade='all, delete-orphan')
    
    def to_dict(self):
        cat = Category.query.get(self.category_id)
        return {
            'id': self.id,
            'name': self.name,
            'category_id': self.category_id,
            'category_name': cat.name if cat else '',
            'description': self.description or '',
            'default_percentage': self.default_percentage,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class Vendor(db.Model):
    __tablename__ = 'vendors'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = db.Column(db.String(255), nullable=False)
    sub_category_id = db.Column(db.String(36), db.ForeignKey('subcategories.id'), nullable=False)
    contact = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(255), default='')
    price_tier = db.Column(db.String(50), nullable=False)  # Budget, Mid, Premium
    pax = db.Column(db.String(10), default='A')  # A, B, C, D, E
    min_price = db.Column(db.Float, default=0)
    max_price = db.Column(db.Float, default=0)
    notes = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    
    def to_dict(self):
        sc = SubCategory.query.get(self.sub_category_id)
        return {
            'id': self.id,
            'name': self.name,
            'sub_category_id': self.sub_category_id,
            'sub_category_name': sc.name if sc else '',
            'contact': self.contact,
            'email': self.email or '',
            'price_tier': self.price_tier,
            'pax': self.pax or 'A',
            'min_price': self.min_price,
            'max_price': self.max_price,
            'notes': self.notes or '',
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class BudgetPlan(db.Model):
    __tablename__ = 'budget_plans'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = db.Column(db.String(255), nullable=False)
    client_name = db.Column(db.String(255), nullable=False)
    client_email = db.Column(db.String(255), default='')
    total_budget = db.Column(db.Float, nullable=False)
    pax = db.Column(db.String(10), default='A')  # A, B, C, D, E
    allocations = db.Column(db.Text, default='[]')  # JSON string
    vendor_matches = db.Column(db.Text, default='[]')  # JSON string
    notes = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'client_name': self.client_name,
            'client_email': self.client_email or '',
            'total_budget': self.total_budget,
            'pax': self.pax or 'A',
            'allocations': json.loads(self.allocations) if self.allocations else [],
            'vendor_matches': json.loads(self.vendor_matches) if self.vendor_matches else [],
            'notes': self.notes or '',
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

# =============================================================================
# Helper Functions
# =============================================================================

def get_vendor_matches(allocations, pax='A'):
    """Match vendors to budget allocations filtered by pax"""
    matches = []
    for alloc in allocations:
        sc = SubCategory.query.get(alloc['sub_category_id'])
        subcat_name = sc.name if sc else ''
        
        # Filter vendors by sub_category and pax
        vendors = Vendor.query.filter_by(sub_category_id=alloc['sub_category_id'], pax=pax).all()
        
        # If no vendors with matching pax, try all vendors in subcategory
        if not vendors:
            vendors = Vendor.query.filter_by(sub_category_id=alloc['sub_category_id']).all()
        
        best_vendor = None
        for vendor in vendors:
            if vendor.min_price <= alloc['amount'] <= vendor.max_price:
                best_vendor = vendor
                break
            elif vendor.min_price <= alloc['amount']:
                best_vendor = vendor
        
        if not best_vendor and vendors:
            best_vendor = min(vendors, key=lambda v: v.min_price)
        
        match = {
            'sub_category_id': alloc['sub_category_id'],
            'sub_category_name': subcat_name,
            'allocated_amount': alloc['amount'],
            'vendor_id': best_vendor.id if best_vendor else None,
            'vendor_name': best_vendor.name if best_vendor else None,
            'vendor_contact': best_vendor.contact if best_vendor else None,
            'vendor_price_tier': best_vendor.price_tier if best_vendor else None,
            'vendor_pax': best_vendor.pax if best_vendor else None,
            'vendor_price_range': f"Rp {best_vendor.min_price:,.0f} - Rp {best_vendor.max_price:,.0f}" if best_vendor else None
        }
        matches.append(match)
    
    return matches

def generate_budget_pdf(plan_dict):
    """Generate PDF for budget plan with watermark"""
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
    elements.append(Paragraph(f"Prepared for: {plan_dict.get('client_name', 'N/A')}", subtitle_style))
    
    elements.append(Paragraph("Budget Overview", heading_style))
    
    created_at = plan_dict.get('created_at', '')
    if created_at:
        created_at = created_at[:10] if isinstance(created_at, str) else created_at
    
    # Format budget as Rupiah
    total_budget = plan_dict.get('total_budget', 0)
    formatted_budget = f"Rp {total_budget:,.0f}"
    
    details_data = [
        ["Plan Name:", plan_dict.get('name', 'N/A')],
        ["Client Email:", plan_dict.get('client_email', 'N/A')],
        ["Total Budget:", formatted_budget],
        ["Created:", str(created_at) if created_at else 'N/A']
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
    
    vendor_matches = plan_dict.get('vendor_matches', [])
    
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
    
    if plan_dict.get('notes'):
        elements.append(Spacer(1, 20))
        elements.append(Paragraph("Notes", heading_style))
        elements.append(Paragraph(plan_dict.get('notes'), styles['Normal']))
    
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
        # Draw watermark logo in center with transparency
        try:
            from reportlab.lib.utils import ImageReader
            import urllib.request
            logo_url = "https://customer-assets.emergentagent.com/job_budget-coordinator/artifacts/tpgkau8k_Knots%20png.png"
            # Set transparency
            canvas.setFillAlpha(0.1)
            # Download and draw image
            logo_data = urllib.request.urlopen(logo_url).read()
            logo_buffer = BytesIO(logo_data)
            img = ImageReader(logo_buffer)
            # Center the watermark
            page_width, page_height = letter
            img_width = 300
            img_height = 300
            x = (page_width - img_width) / 2
            y = (page_height - img_height) / 2
            canvas.drawImage(img, x, y, width=img_width, height=img_height, mask='auto', preserveAspectRatio=True)
        except Exception as e:
            # If watermark fails, continue without it
            logger.warning(f"Could not add watermark: {e}")
        canvas.restoreState()
    
    doc.build(elements, onFirstPage=add_watermark, onLaterPages=add_watermark)
    buffer.seek(0)
    return buffer

def send_email_with_pdf(to_email, plan_dict, pdf_buffer):
    """Send email with PDF attachment"""
    if not SMTP_CONFIG["host"] or not SMTP_CONFIG["user"]:
        raise Exception("Email service not configured")
    
    msg = MIMEMultipart()
    msg['From'] = SMTP_CONFIG["user"]
    msg['To'] = to_email
    msg['Subject'] = f"Wedding Budget Plan - {plan_dict.get('name', 'Budget Summary')}"
    
    body = f"""
Dear {plan_dict.get('client_name', 'Valued Client')},

Please find attached your wedding budget plan summary prepared by KNOTS Wedding Budget Planner.

Plan Details:
- Plan Name: {plan_dict.get('name', 'N/A')}
- Total Budget: ${plan_dict.get('total_budget', 0):,.2f}

If you have any questions, please don't hesitate to contact us.

Best regards,
KNOTS Wedding Planning Team
    """
    msg.attach(MIMEText(body, 'plain'))
    
    # Attach PDF
    pdf_content = pdf_buffer.getvalue()
    attachment = MIMEBase('application', 'pdf')
    attachment.set_payload(pdf_content)
    encoders.encode_base64(attachment)
    attachment.add_header('Content-Disposition', f'attachment; filename=budget_plan_{plan_dict.get("id", "plan")}.pdf')
    msg.attach(attachment)
    
    # Send email
    if SMTP_CONFIG["use_ssl"]:
        with smtplib.SMTP_SSL(SMTP_CONFIG["host"], SMTP_CONFIG["port"]) as server:
            server.login(SMTP_CONFIG["user"], SMTP_CONFIG["password"])
            server.send_message(msg)
    else:
        with smtplib.SMTP(SMTP_CONFIG["host"], SMTP_CONFIG["port"]) as server:
            server.starttls()
            server.login(SMTP_CONFIG["user"], SMTP_CONFIG["password"])
            server.send_message(msg)

# =============================================================================
# AUTH ROUTES
# =============================================================================

@app.route('/api/auth/register', methods=['POST'])
def register():
    data = request.get_json()
    
    if User.query.filter_by(email=data['email']).first():
        return jsonify({'detail': 'Email already registered'}), 400
    
    user = User(
        email=data['email'],
        name=data['name'],
        password=generate_password_hash(data['password']),
        role=data.get('role', 'admin')
    )
    db.session.add(user)
    db.session.commit()
    
    token = create_access_token(identity=user.id)
    return jsonify({
        'access_token': token,
        'token_type': 'bearer',
        'user': user.to_dict()
    })

@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.get_json()
    
    user = User.query.filter_by(email=data['email']).first()
    if not user or not check_password_hash(user.password, data['password']):
        return jsonify({'detail': 'Invalid email or password'}), 401
    
    token = create_access_token(identity=user.id)
    return jsonify({
        'access_token': token,
        'token_type': 'bearer',
        'user': user.to_dict()
    })

@app.route('/api/auth/me', methods=['GET'])
@jwt_required()
def get_me():
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    if not user:
        return jsonify({'detail': 'User not found'}), 404
    return jsonify(user.to_dict())

# =============================================================================
# USER MANAGEMENT ROUTES
# =============================================================================

@app.route('/api/users', methods=['GET'])
@jwt_required()
def get_users():
    users = User.query.all()
    return jsonify([u.to_dict() for u in users])

@app.route('/api/users', methods=['POST'])
@jwt_required()
def create_user():
    data = request.get_json()
    
    if User.query.filter_by(email=data['email']).first():
        return jsonify({'detail': 'Email already registered'}), 400
    
    user = User(
        email=data['email'],
        name=data['name'],
        password=generate_password_hash(data['password']),
        role=data.get('role', 'admin')
    )
    db.session.add(user)
    db.session.commit()
    return jsonify(user.to_dict())

@app.route('/api/users/<user_id>', methods=['PUT'])
@jwt_required()
def update_user(user_id):
    data = request.get_json()
    user = User.query.get(user_id)
    if not user:
        return jsonify({'detail': 'User not found'}), 404
    
    user.email = data.get('email', user.email)
    user.name = data.get('name', user.name)
    user.role = data.get('role', user.role)
    db.session.commit()
    return jsonify(user.to_dict())

@app.route('/api/users/<user_id>', methods=['DELETE'])
@jwt_required()
def delete_user(user_id):
    user = User.query.get(user_id)
    if not user:
        return jsonify({'detail': 'User not found'}), 404
    
    db.session.delete(user)
    db.session.commit()
    return jsonify({'message': 'User deleted successfully'})

# =============================================================================
# CATEGORY ROUTES
# =============================================================================

@app.route('/api/categories', methods=['GET'])
@jwt_required()
def get_categories():
    categories = Category.query.all()
    return jsonify([c.to_dict() for c in categories])

@app.route('/api/categories', methods=['POST'])
@jwt_required()
def create_category():
    data = request.get_json()
    category = Category(
        name=data['name'],
        description=data.get('description', ''),
        default_percentage=data.get('default_percentage', 20.0)
    )
    db.session.add(category)
    db.session.commit()
    return jsonify(category.to_dict())

@app.route('/api/categories/<category_id>', methods=['PUT'])
@jwt_required()
def update_category(category_id):
    data = request.get_json()
    category = Category.query.get(category_id)
    if not category:
        return jsonify({'detail': 'Category not found'}), 404
    
    category.name = data.get('name', category.name)
    category.description = data.get('description', category.description)
    category.default_percentage = data.get('default_percentage', category.default_percentage)
    db.session.commit()
    return jsonify(category.to_dict())

@app.route('/api/categories/<category_id>', methods=['DELETE'])
@jwt_required()
def delete_category(category_id):
    # Check for subcategories
    if SubCategory.query.filter_by(category_id=category_id).first():
        return jsonify({'detail': 'Cannot delete category with existing sub-categories'}), 400
    
    category = Category.query.get(category_id)
    if not category:
        return jsonify({'detail': 'Category not found'}), 404
    
    db.session.delete(category)
    db.session.commit()
    return jsonify({'message': 'Category deleted successfully'})

# =============================================================================
# SUB-CATEGORY ROUTES
# =============================================================================

@app.route('/api/subcategories', methods=['GET'])
@jwt_required()
def get_subcategories():
    category_id = request.args.get('category_id')
    if category_id:
        subcategories = SubCategory.query.filter_by(category_id=category_id).all()
    else:
        subcategories = SubCategory.query.all()
    return jsonify([sc.to_dict() for sc in subcategories])

@app.route('/api/subcategories', methods=['POST'])
@jwt_required()
def create_subcategory():
    data = request.get_json()
    
    if not Category.query.get(data['category_id']):
        return jsonify({'detail': 'Category not found'}), 404
    
    subcategory = SubCategory(
        name=data['name'],
        category_id=data['category_id'],
        description=data.get('description', ''),
        default_percentage=data.get('default_percentage', 10.0)
    )
    db.session.add(subcategory)
    db.session.commit()
    return jsonify(subcategory.to_dict())

@app.route('/api/subcategories/<subcat_id>', methods=['PUT'])
@jwt_required()
def update_subcategory(subcat_id):
    data = request.get_json()
    subcategory = SubCategory.query.get(subcat_id)
    if not subcategory:
        return jsonify({'detail': 'Sub-category not found'}), 404
    
    if not Category.query.get(data['category_id']):
        return jsonify({'detail': 'Category not found'}), 404
    
    subcategory.name = data.get('name', subcategory.name)
    subcategory.category_id = data.get('category_id', subcategory.category_id)
    subcategory.description = data.get('description', subcategory.description)
    subcategory.default_percentage = data.get('default_percentage', subcategory.default_percentage)
    db.session.commit()
    return jsonify(subcategory.to_dict())

@app.route('/api/subcategories/<subcat_id>', methods=['DELETE'])
@jwt_required()
def delete_subcategory(subcat_id):
    # Check for vendors
    if Vendor.query.filter_by(sub_category_id=subcat_id).first():
        return jsonify({'detail': 'Cannot delete sub-category with existing vendors'}), 400
    
    subcategory = SubCategory.query.get(subcat_id)
    if not subcategory:
        return jsonify({'detail': 'Sub-category not found'}), 404
    
    db.session.delete(subcategory)
    db.session.commit()
    return jsonify({'message': 'Sub-category deleted successfully'})

# =============================================================================
# VENDOR ROUTES
# =============================================================================

@app.route('/api/vendors', methods=['GET'])
@jwt_required()
def get_vendors():
    sub_category_id = request.args.get('sub_category_id')
    if sub_category_id:
        vendors = Vendor.query.filter_by(sub_category_id=sub_category_id).all()
    else:
        vendors = Vendor.query.all()
    return jsonify([v.to_dict() for v in vendors])

@app.route('/api/vendors', methods=['POST'])
@jwt_required()
def create_vendor():
    data = request.get_json()
    
    if not SubCategory.query.get(data['sub_category_id']):
        return jsonify({'detail': 'Sub-category not found'}), 404
    
    vendor = Vendor(
        name=data['name'],
        sub_category_id=data['sub_category_id'],
        contact=data['contact'],
        email=data.get('email', ''),
        price_tier=data['price_tier'],
        pax=data.get('pax', 'A'),
        min_price=data.get('min_price', 0),
        max_price=data.get('max_price', 0),
        notes=data.get('notes', '')
    )
    db.session.add(vendor)
    db.session.commit()
    
    # Log the action
    log_action(f"Vendor created: {vendor.name} (ID: {vendor.id})")
    
    return jsonify(vendor.to_dict())

@app.route('/api/vendors/<vendor_id>', methods=['PUT'])
@jwt_required()
def update_vendor(vendor_id):
    data = request.get_json()
    vendor = Vendor.query.get(vendor_id)
    if not vendor:
        return jsonify({'detail': 'Vendor not found'}), 404
    
    if not SubCategory.query.get(data['sub_category_id']):
        return jsonify({'detail': 'Sub-category not found'}), 404
    
    vendor.name = data.get('name', vendor.name)
    vendor.sub_category_id = data.get('sub_category_id', vendor.sub_category_id)
    vendor.contact = data.get('contact', vendor.contact)
    vendor.email = data.get('email', vendor.email)
    vendor.price_tier = data.get('price_tier', vendor.price_tier)
    vendor.pax = data.get('pax', vendor.pax)
    vendor.min_price = data.get('min_price', vendor.min_price)
    vendor.max_price = data.get('max_price', vendor.max_price)
    vendor.notes = data.get('notes', vendor.notes)
    db.session.commit()
    
    # Log the action
    log_action(f"Vendor updated: {vendor.name} (ID: {vendor.id})")
    
    return jsonify(vendor.to_dict())

@app.route('/api/vendors/<vendor_id>', methods=['DELETE'])
@jwt_required()
def delete_vendor(vendor_id):
    vendor = Vendor.query.get(vendor_id)
    if not vendor:
        return jsonify({'detail': 'Vendor not found'}), 404
    
    db.session.delete(vendor)
    db.session.commit()
    return jsonify({'message': 'Vendor deleted successfully'})

# =============================================================================
# BUDGET PLAN ROUTES
# =============================================================================

@app.route('/api/budget-plans', methods=['GET'])
@jwt_required()
def get_budget_plans():
    plans = BudgetPlan.query.all()
    return jsonify([p.to_dict() for p in plans])

@app.route('/api/budget-plans/<plan_id>', methods=['GET'])
@jwt_required()
def get_budget_plan(plan_id):
    plan = BudgetPlan.query.get(plan_id)
    if not plan:
        return jsonify({'detail': 'Budget plan not found'}), 404
    return jsonify(plan.to_dict())

@app.route('/api/budget-plans', methods=['POST'])
@jwt_required()
def create_budget_plan():
    data = request.get_json()
    
    pax = data.get('pax', 'A')
    vendor_matches = get_vendor_matches(data['allocations'], pax)
    
    plan = BudgetPlan(
        name=data['name'],
        client_name=data['client_name'],
        client_email=data.get('client_email', ''),
        total_budget=data['total_budget'],
        pax=pax,
        allocations=json.dumps(data['allocations']),
        vendor_matches=json.dumps(vendor_matches),
        notes=data.get('notes', '')
    )
    db.session.add(plan)
    db.session.commit()
    
    # Log the action
    log_action(f"Budget plan created: {plan.name} for {plan.client_name} (ID: {plan.id})")
    
    return jsonify(plan.to_dict())

@app.route('/api/budget-plans/<plan_id>', methods=['PUT'])
@jwt_required()
def update_budget_plan(plan_id):
    data = request.get_json()
    plan = BudgetPlan.query.get(plan_id)
    if not plan:
        return jsonify({'detail': 'Budget plan not found'}), 404
    
    pax = data.get('pax', plan.pax or 'A')
    vendor_matches = get_vendor_matches(data['allocations'], pax)
    
    plan.name = data.get('name', plan.name)
    plan.client_name = data.get('client_name', plan.client_name)
    plan.client_email = data.get('client_email', plan.client_email)
    plan.total_budget = data.get('total_budget', plan.total_budget)
    plan.pax = pax
    plan.allocations = json.dumps(data['allocations'])
    plan.vendor_matches = json.dumps(vendor_matches)
    plan.notes = data.get('notes', plan.notes)
    db.session.commit()
    
    # Log the action
    log_action(f"Budget plan updated: {plan.name} (ID: {plan.id})")
    
    return jsonify(plan.to_dict())

@app.route('/api/budget-plans/<plan_id>', methods=['DELETE'])
@jwt_required()
def delete_budget_plan(plan_id):
    plan = BudgetPlan.query.get(plan_id)
    if not plan:
        return jsonify({'detail': 'Budget plan not found'}), 404
    
    db.session.delete(plan)
    db.session.commit()
    return jsonify({'message': 'Budget plan deleted successfully'})

# =============================================================================
# VENDOR MATCHING ROUTE
# =============================================================================

@app.route('/api/vendor-match', methods=['POST'])
@jwt_required()
def match_vendors():
    data = request.get_json()
    allocations = data.get('allocations', data) if isinstance(data, dict) else data
    pax = data.get('pax', 'A') if isinstance(data, dict) else 'A'
    matches = get_vendor_matches(allocations if isinstance(allocations, list) else data, pax)
    return jsonify(matches)

# =============================================================================
# PDF DOWNLOAD
# =============================================================================

@app.route('/api/budget-plans/<plan_id>/pdf', methods=['GET'])
@jwt_required()
def download_budget_pdf(plan_id):
    plan = BudgetPlan.query.get(plan_id)
    if not plan:
        return jsonify({'detail': 'Budget plan not found'}), 404
    
    pdf_buffer = generate_budget_pdf(plan.to_dict())
    
    # Format filename: planname_yyyymmdd
    import re
    safe_name = re.sub(r'[^a-zA-Z0-9]', '_', plan.name)
    date_str = datetime.now().strftime('%Y%m%d')
    filename = f'{safe_name}_{date_str}.pdf'
    
    return send_file(
        pdf_buffer,
        mimetype='application/pdf',
        as_attachment=True,
        download_name=filename
    )

# =============================================================================
# EMAIL SENDING
# =============================================================================

@app.route('/api/budget-plans/<plan_id>/email', methods=['POST'])
@jwt_required()
def email_budget_pdf(plan_id):
    data = request.get_json()
    to_email = data.get('to_email')
    
    plan = BudgetPlan.query.get(plan_id)
    if not plan:
        return jsonify({'detail': 'Budget plan not found'}), 404
    
    try:
        pdf_buffer = generate_budget_pdf(plan.to_dict())
        send_email_with_pdf(to_email, plan.to_dict(), pdf_buffer)
        return jsonify({'message': f'Email sent successfully to {to_email}'})
    except Exception as e:
        logger.error(f"Email sending failed: {str(e)}")
        return jsonify({'detail': f'Failed to send email: {str(e)}'}), 500

# =============================================================================
# LOGS API
# =============================================================================

@app.route('/api/logs/dates', methods=['GET'])
@jwt_required()
def get_log_dates():
    """Get list of available log dates"""
    try:
        log_files = list(LOGS_DIR.glob('*.log'))
        dates = []
        for f in log_files:
            # Extract date from filename (yyyymmdd.log)
            date_str = f.stem
            if len(date_str) == 8 and date_str.isdigit():
                formatted = f'{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}'
                dates.append({'date': formatted, 'filename': f.name})
        dates.sort(key=lambda x: x['date'], reverse=True)
        return jsonify(dates)
    except Exception as e:
        return jsonify({'detail': str(e)}), 500

@app.route('/api/logs/<date>', methods=['GET'])
@jwt_required()
def get_log_content(date):
    """Get log content for a specific date (format: yyyymmdd or yyyy-mm-dd)"""
    try:
        # Handle both formats
        clean_date = date.replace('-', '')
        log_file = LOGS_DIR / f'{clean_date}.log'
        
        if not log_file.exists():
            return jsonify({'date': date, 'content': 'No logs found for this date.', 'lines': []})
        
        with open(log_file, 'r', encoding='utf-8') as f:
            content = f.read()
            lines = content.strip().split('\n') if content.strip() else []
        
        return jsonify({
            'date': date,
            'content': content,
            'lines': lines
        })
    except Exception as e:
        return jsonify({'detail': str(e)}), 500

# =============================================================================
# HEALTH CHECK
# =============================================================================

@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now(timezone.utc).isoformat()
    })

@app.route('/api/', methods=['GET'])
def root():
    return jsonify({'message': 'KNOTS Wedding Budget Planner API'})

# =============================================================================
# DATABASE INITIALIZATION
# =============================================================================

def init_db():
    """Initialize database tables"""
    with app.app_context():
        db.create_all()
        logger.info("Database tables created")

# =============================================================================
# MAIN
# =============================================================================

if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=8001, debug=True)
