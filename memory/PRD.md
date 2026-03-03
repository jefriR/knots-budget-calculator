# KNOTS Wedding Budget Planner - PRD

## Original Problem Statement
Build a Wedding Budget Planner application (Admin Only) with:
- Tech Stack: React (Frontend), FastAPI (Backend), MongoDB (Database)
- Design Style: Minimalist, clean, professional with brand colors #F7F0E8 (cream), #69111F (burgundy), #640817 (dark red)
- Core Features: User Management, Category Manager, Vendor Registry, Budget Planner with dynamic allocation, Export/Share (PDF + Email)

## User Personas
- **Wedding Planner Admin**: Primary user who manages categories, vendors, and creates budget plans for clients

## Core Requirements
1. User authentication with JWT (email/password)
2. CRUD operations for Categories and Sub-Categories
3. Vendor Registry with price tiers (Budget, Mid, Premium)
4. Dynamic Budget Planner with percentage-based allocations
5. Vendor matching based on allocated budget
6. PDF export and email sharing

## What's Been Implemented (March 2026)
- [x] User authentication (login/register) with JWT
- [x] Dashboard with stats overview
- [x] Categories CRUD management
- [x] Sub-Categories CRUD with category association
- [x] Vendor Registry CRUD with price tiers
- [x] Budget Planner with dynamic sliders
- [x] Vendor matching algorithm
- [x] PDF generation (ReportLab)
- [x] Email sending with SMTP (PDF attachment)
- [x] User management
- [x] Elegant UI with brand colors

## Architecture
- **Frontend**: React 19 with Tailwind CSS, Shadcn/UI components
- **Backend**: FastAPI with JWT authentication
- **Database**: MongoDB
- **PDF Generation**: ReportLab
- **Email**: SMTP (aiosmtplib)

## Prioritized Backlog
### P0 (Critical) - DONE
- All core features implemented

### P1 (High Priority)
- Add SMTP configuration via UI settings
- Multiple budget plan comparison
- Budget template presets

### P2 (Medium Priority)
- Vendor ratings and reviews
- Client portal (read-only access)
- Budget plan versioning

## Next Tasks
1. Configure SMTP credentials in backend/.env for email functionality
2. Add sample data/seed script for quick demo
3. Add budget plan templates feature
