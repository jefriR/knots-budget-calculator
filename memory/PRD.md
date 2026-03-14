# KNOTS Wedding Budget Planner - PRD

## Original Problem Statement
App Name: KNOTS Wedding Budget Planner (Admin Only)
Tech Stack: React (Frontend), FastAPI (Backend), MongoDB (Database)
Design Style: Minimalist, clean, professional. Brand colors: `#F7F0E8` (background), `#69111F`, `#640817` (accents).

## Core Features
1. **User Management**: Admin-only login (no create account)
2. **Category Manager**: CRUD for 5 main categories (Groom, Bride, Family, Holy Ceremony, Reception) and Sub-Categories
3. **Vendor Registry**: Vendor Name, Sub-category, Contact, Price Tier (Budget/Mid/Premium), PAX field (A-E guest ranges)
4. **Budget Planner**: Total budget input, dynamic allocation by amount (percentage auto-calculates), PAX-based vendor matching, table view for plan history
5. **Export & Share**: PDF with watermark, filename `planname_yyyymmdd.pdf`, email attachment
6. **Logs Viewer**: View daily activity logs by date

## Architecture
- Frontend: React + Tailwind CSS + Shadcn UI (port 3000)
- Backend: FastAPI + MongoDB (port 8001, uvicorn)
- Database: MongoDB (via motor async driver)
- Auth: JWT (PyJWT)

## What's Been Implemented
- Admin login/logout
- CRUD for categories, subcategories, vendors
- PAX field on vendors and budget plans
- Budget planner with amount-based editing and PAX-filtered vendor matching
- PDF export with watermark logo and `planname_yyyymmdd.pdf` format
- Activity Logs page with date picker and log content viewer
- Dashboard with stats overview
- Rupiah (Rp) currency format throughout

## Credentials
- Email: admin@knots.com / Password: admin123

## Key API Endpoints
- Auth: `/api/auth/login`, `/api/auth/me`
- CRUD: `/api/categories`, `/api/subcategories`, `/api/vendors`, `/api/budget-plans`
- Vendor Match: `/api/vendor-match` (POST with {allocations, pax})
- PDF: `/api/budget-plans/{id}/pdf`
- Logs: `/api/logs/dates`, `/api/logs/{date}`

## Backlog
- P1: Role-Based Authorization (deferred by user)
- P2: Email sending (requires SMTP credentials)
