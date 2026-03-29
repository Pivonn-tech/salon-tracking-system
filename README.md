#  Salon Tracking System

A professional, feature-rich salon management platform built with Flask. Manage customers, services, transactions, and location all from one beautiful, intuitive dashboard.

##  Features

**Core Functionality:**
-  **Customer Management** - Build and maintain your customer database with contact info and visit history
-  **Service Management** - Create service catalog with pricing and duration
-  **Transaction Tracking** - Record payments, track revenue, and manage payment methods
-  **Analytics Dashboard** - Real-time metrics on customers, services, transactions, and revenue
-  **Multi-Location Support** - Manage salon locations within buildings

**Security & Access Control:**
-  **Role-Based Access** - Admin and Staff roles with distinct permissions
-  **Authentication** - Secure login with password strength enforcement
-  **Brute-Force Protection** - Automatic lockout after failed login attempts
-  **Audit Logging** - Track all authentication events for compliance
-  **CSRF Protection** - Global CSRF protection on all forms

**Premium Experience:**
-  **Modern UI/UX** - Clean, professional design with intuitive navigation
-  **Responsive Design** - Works seamlessly on desktop and mobile devices
-  **Performance Optimized** - Indexed database queries for fast data retrieval
-  **Professional Color Scheme** - 60-30-10 rule with steel blue, light gray-blue, and coral accents

##  Design & Color Scheme

The system uses a professional, modern color palette following the **60-30-10 design rule**:

- **60% Primary (Steel Blue #1E5A7B)** - Main interface color, headers, buttons
- **30% Secondary (Light Gray-Blue #F0F5F9)** - Backgrounds, cards, light elements
- **10% Accent (Coral #FF7F50)** - Call-to-action buttons, highlights, emphasis

This color combination creates a calm, professional appearance while maintaining visual interest and guiding user focus to important actions.

##  Quick Start

### Prerequisites
- Python 3.8+
- pip

### Setup

1. **Clone and install:**
```bash
cd /workspaces/auth-system
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. **Configure database (optional):**
```bash
# For development (SQLite - default):
export DATABASE_URL=sqlite:///salon.db

# For production (MySQL):
export DATABASE_URL=mysql+pymysql://user:password@localhost/salon_db
```

3. **Initialize and run:**
```bash
python app.py
```

Visit: **`http://127.0.0.1:5000`**

### Default Admin Account (after seed)
- Email: `admin@example.com`
- Password: `Admin@123`

##  Pages & Features

### Public Pages
- **Home** - Beautiful landing page with features showcase and call-to-action
- **Login** - Secure login with remember-me option
- **Register** - Staff registration with strong password requirements

### Dashboard
- **Analytics Cards** - Total customers, services, transactions, and revenue
- **Recent Transactions** - Latest 10 transactions with status indicators
- **Quick Actions** - Fast links to manage customers, services, and locations

### Customer Management
- View all customers with contact information
- Track customer visit history
- Edit customer details
- View customer metrics

### Service Catalog
- Display all services with descriptions
- Show service pricing and duration
- Enable/disable services
- Edit service information

### Transaction History
- Record new payments with multiple payment methods
- Filter by status (paid/pending)
- View customer and service details
- Track revenue trends

### Location Management
- Configure salon location details (building, floor, shop number)
- Manage location information for multi-branch operations

##  Security Features

### Password Requirements
- Minimum 8 characters
- At least one uppercase letter (A-Z)
- At least one lowercase letter (a-z)
- At least one number (0-9)
- At least one special character (!@#$%^&*)

### Login Protection
- **Brute-Force Guard**: Automatic 15-minute lockout after 5 failed attempts
- **Persistent Throttling**: Lock state stored in database for distributed systems
- **Audit Trail**: All login attempts logged with timestamp and IP address

### Access Control
- **Role-Based Routes**: Admin and staff permissions enforced at route level
- **CLI-Only Admin Creation**: Prevent accidental admin account exposure
- **CSRF Protection**: All forms protected with CSRF tokens

##  Database Schema

**Core Tables:**
- `user` - User accounts with roles
- `salon_location` - Salon branch information
- `service` - Service offerings and pricing
- `customer` - Customer records
- `transactions` - Payment history

**Security Tables:**
- `login_throttle` - Persistent rate limiting for brute-force protection
- `auth_audit_log` - Authentication event audit trail

**Indexes:**
- Performance indexes on `paid_at`, `customer_id`, `service_id`
- Composite indexes on `(status, paid_at)` and `(paid_at, service_id)` for reports

##  Tech Stack

- **Frontend:** HTML5, Bootstrap 5.3.3, Custom CSS
- **Backend:** Python 3.8+, Flask 3.0.3
- **Database:** MySQL, SQLite
- **ORM:** SQLAlchemy via Flask-SQLAlchemy
- **Auth:** Flask-Login, Flask-Bcrypt
- **Forms:** Flask-WTF with CSRF Protection
- **Migrations:** Alembic via Flask-Migrate
- **Testing:** pytest

##  Dependency Management

Core dependencies:
- Flask 3.0.3
- Flask-SQLAlchemy 3.1.1
- Flask-Login 0.6.3
- Flask-Bcrypt 1.0.1
- Flask-WTF 1.2.1
- Flask-Migrate 4.0.7
- email-validator 2.2.0
- python-dotenv

Development dependencies:
- pytest 8.2.2

##  Testing

Run all tests:
```bash
pytest -v
```

Run with minimal output:
```bash
pytest -q
```

Run specific test file:
```bash
pytest tests/test_security.py -v
```

Security tests cover:
- CSRF token validation
- Login throttling and lockout
- Role-based access control
- Staff-only self-registration
- Brute-force protection

##  CLI Commands

### User Management
```bash
# Create admin user (interactive)
flask --app app.py create-admin

# Seed database with default data
flask --app app.py seed
```

### Database Migrations
```bash
# View current version
flask --app app.py db current

# Upgrade to latest
flask --app app.py db upgrade

# Create new migration after model changes
flask --app app.py db migrate -m "description"

# Revert last migration
flask --app app.py db downgrade
```

##  Production Deployment

### Using Gunicorn
```bash
gunicorn app:app --bind 0.0.0.0:8000 --workers 4
```

### Using Procfile (Heroku, Railway, etc.)
```bash
git push heroku main
```

### Pre-deployment checklist
```bash
# Run migrations
python -m flask --app app.py db upgrade

# Run tests
pytest -q

# Start server
gunicorn app:app --bind 0.0.0.0:$PORT --workers 4
```

##  Future Enhancements

Planned features from the 40-item natural-next-steps list:
- Pagination and advanced search/filtering
- Detailed financial reports and analytics
- Customer appointment scheduling
- SMS notifications for bookings
- Staff performance metrics
- Backup and disaster recovery
- API endpoints for mobile apps
- Integration with payment gateways
- Employee commission tracking
- Customer loyalty program

##  Database Compatibility

The `transactions` table name (plural) is used to avoid SQL reserved-keyword conflicts across MySQL, PostgreSQL, and SQLite.

If upgrading from an older schema, migrations handle the safe rename:
```bash
python -m flask --app app.py db upgrade
```

##  License

This project is built as a learning and demonstration platform for salon management systems.

##  Support

For issues, questions, or contributions, please check the README or contact the development team.
