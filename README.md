# KNOTS Wedding Budget Planner

A professional wedding budget planning application for administrators. Built with React, FastAPI, and MySQL.

![KNOTS Login](https://images.unsplash.com/photo-1550512171-3d4489659ab4?crop=entropy&cs=srgb&fm=jpg&q=85&w=600)

## Features

- **User Authentication**: Secure JWT-based admin login
- **Category Management**: CRUD operations for main wedding categories
- **Sub-Category Management**: Detailed breakdown of each category
- **Vendor Registry**: Store vendor information with price tiers (Budget, Mid, Premium)
- **Budget Planner**: 
  - Dynamic percentage-based budget allocation
  - Interactive sliders for adjustments
  - Automatic vendor matching based on budget
- **Export & Share**: 
  - Download budget plans as PDF
  - Send plans via email (SMTP integration)

## Tech Stack

- **Frontend**: React 19, Tailwind CSS, Shadcn/UI
- **Backend**: FastAPI (Python)
- **Database**: MySQL
- **PDF Generation**: ReportLab
- **Email**: SMTP (aiosmtplib)

## Project Structure

```
/app
├── backend/
│   ├── server_mysql.py      # FastAPI backend with MySQL
│   ├── requirements.txt     # Python dependencies
│   └── .env                 # Environment variables
├── frontend/
│   ├── src/
│   │   ├── components/      # React components
│   │   ├── pages/           # Page components
│   │   ├── context/         # Auth context
│   │   └── lib/             # API utilities
│   ├── package.json
│   └── .env
└── database/
    └── mysql_schema.sql     # Database schema
```

## Installation

### Prerequisites

- Node.js 18+
- Python 3.11+
- MySQL 8.0+

### Database Setup

1. Create MySQL database:
```sql
CREATE DATABASE knots_wedding CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

2. Run the schema file:
```bash
mysql -u root -p knots_wedding < database/mysql_schema.sql
```

### Backend Setup

1. Navigate to backend directory:
```bash
cd backend
```

2. Create virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Configure environment variables in `.env`:
```env
MYSQL_URL=mysql+aiomysql://root:your_password@localhost:3306/knots_wedding
JWT_SECRET=your-secret-key-here
CORS_ORIGINS=http://localhost:3000

# SMTP Configuration (optional)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=465
SMTP_USER=your-email@gmail.com
SMTP_PASSWORD=your-app-password
SMTP_USE_SSL=true
```

5. Rename and run the server:
```bash
mv server_mysql.py server.py
uvicorn server:app --host 0.0.0.0 --port 8001 --reload
```

### Frontend Setup

1. Navigate to frontend directory:
```bash
cd frontend
```

2. Install dependencies:
```bash
yarn install
```

3. Configure environment variables in `.env`:
```env
REACT_APP_BACKEND_URL=http://localhost:8001
```

4. Start the development server:
```bash
yarn start
```

## Default Login Credentials

- **Email**: admin@knots.com
- **Password**: admin123

## API Endpoints

### Authentication
- `POST /api/auth/login` - Login
- `GET /api/auth/me` - Get current user

### Categories
- `GET /api/categories` - List all categories
- `POST /api/categories` - Create category
- `PUT /api/categories/{id}` - Update category
- `DELETE /api/categories/{id}` - Delete category

### Sub-Categories
- `GET /api/subcategories` - List all sub-categories
- `POST /api/subcategories` - Create sub-category
- `PUT /api/subcategories/{id}` - Update sub-category
- `DELETE /api/subcategories/{id}` - Delete sub-category

### Vendors
- `GET /api/vendors` - List all vendors
- `POST /api/vendors` - Create vendor
- `PUT /api/vendors/{id}` - Update vendor
- `DELETE /api/vendors/{id}` - Delete vendor

### Budget Plans
- `GET /api/budget-plans` - List all budget plans
- `POST /api/budget-plans` - Create budget plan
- `PUT /api/budget-plans/{id}` - Update budget plan
- `DELETE /api/budget-plans/{id}` - Delete budget plan
- `GET /api/budget-plans/{id}/pdf` - Download PDF
- `POST /api/budget-plans/{id}/email` - Send via email

### Vendor Matching
- `POST /api/vendor-match` - Match vendors to budget allocations

## Design

The application uses a "Quiet Luxury" design aesthetic with:
- **Colors**: Cream (#F7F0E8), Burgundy (#69111F), Dark Red (#640817)
- **Fonts**: Playfair Display (headings), Manrope (body)
- **Style**: Minimalist, clean, professional

## License

MIT License

## Author

Built with KNOTS Wedding Budget Planner
