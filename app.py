from datetime import datetime, timedelta, timezone
from decimal import Decimal
from functools import wraps
import io
import os
from urllib.parse import quote

from flask import Flask, abort, flash, redirect, render_template, request, send_file, url_for
from flask_bcrypt import Bcrypt
from flask_login import current_user, login_required, login_user, logout_user
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import desc, func

from config import DevelopmentConfig, ProductionConfig
from forms import (
    CustomerForm,
    LoginForm,
    RegisterForm,
    SalonLocationForm,
    ServiceForm,
    TransactionForm,
)
from models import (
    AuthAuditLog,
    Customer,
    LoginThrottle,
    SalonLocation,
    Service,
    Transaction,
    User,
    db,
    login_manager,
)


bcrypt = Bcrypt()
migrate = Migrate()
csrf = CSRFProtect()

MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 15

RETENTION_DAYS = 30


def _extract_shop_slot(shop_number, max_slots=25):
    digits = "".join(ch for ch in str(shop_number or "") if ch.isdigit())
    if not digits:
        return None
    value = int(digits)
    if 1 <= value <= max_slots:
        return value
    return None


def _build_dashboard_chart_data():
    paid_transactions = (
        Transaction.query.filter_by(status="paid").order_by(Transaction.paid_at.asc()).all()
    )
    service_revenue = {}
    daily_visits = {}
    for tx in paid_transactions:
        service_name = tx.service.name if tx.service else "Unknown"
        service_revenue[service_name] = service_revenue.get(service_name, 0.0) + float(tx.amount)
        visit_key = tx.paid_at.strftime("%Y-%m-%d")
        daily_visits[visit_key] = daily_visits.get(visit_key, 0) + 1

    top_services = sorted(service_revenue.items(), key=lambda item: item[1], reverse=True)[:5]
    recent_days = sorted(daily_visits.items())[-14:]
    return {
        "service_labels": [item[0] for item in top_services],
        "service_values": [round(item[1], 2) for item in top_services],
        "visit_labels": [item[0] for item in recent_days],
        "visit_values": [item[1] for item in recent_days],
    }


def _build_retention_candidates(limit=5):
    latest_visit_rows = (
        db.session.query(
            Customer.id,
            Customer.full_name,
            Customer.email,
            func.max(Transaction.paid_at).label("last_visit"),
        )
        .outerjoin(Transaction, Transaction.customer_id == Customer.id)
        .group_by(Customer.id)
        .all()
    )

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    due_customers = []
    for row in latest_visit_rows:
        last_visit = row.last_visit
        if last_visit and getattr(last_visit, "tzinfo", None) is not None:
            last_visit = last_visit.astimezone(timezone.utc).replace(tzinfo=None)
        days_since = (now - last_visit).days if last_visit else RETENTION_DAYS + 1
        if days_since >= RETENTION_DAYS:
            due_customers.append(
                {
                    "id": row.id,
                    "name": row.full_name,
                    "email": row.email,
                    "days_since": days_since,
                }
            )

    due_customers.sort(key=lambda item: item["days_since"], reverse=True)
    return due_customers[:limit]


def _build_retention_message(customer_name, discount_code):
    subject = f"We miss you at Salon System - {discount_code} inside"
    body = (
        f"Hi {customer_name},\n\n"
        "It has been a while since your last visit. We would love to have you back.\n"
        f"Use discount code {discount_code} for 10% off your next service.\n\n"
        "Reply to this message and we will reserve your preferred time.\n\n"
        "Best regards,\nSalon Team"
    )
    return subject, body


def _send_receipt(transaction):
    # Use reportlab when available; otherwise provide a text receipt fallback.
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas
    except Exception:
        content = (
            "Salon Tracking Receipt\n"
            f"Receipt ID: #{transaction.id}\n"
            f"Date: {transaction.paid_at.strftime('%Y-%m-%d')}\n"
            f"Customer: {transaction.customer.full_name}\n"
            f"Service: {transaction.service.name}\n"
            f"Amount: KSH {float(transaction.amount):,.2f}\n"
            f"Method: {transaction.payment_method.upper()}\n"
            f"Status: {transaction.status.upper()}\n"
        )
        return send_file(
            io.BytesIO(content.encode("utf-8")),
            as_attachment=True,
            download_name=f"receipt-{transaction.id}.txt",
            mimetype="text/plain",
        )

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=letter)
    y = 760
    lines = [
        "Salon Tracking Receipt",
        f"Receipt ID: #{transaction.id}",
        f"Date: {transaction.paid_at.strftime('%Y-%m-%d')}",
        f"Customer: {transaction.customer.full_name}",
        f"Service: {transaction.service.name}",
        f"Amount: KSH {float(transaction.amount):,.2f}",
        f"Method: {transaction.payment_method.upper()}",
        f"Status: {transaction.status.upper()}",
    ]
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(72, y, lines[0])
    y -= 36
    pdf.setFont("Helvetica", 12)
    for line in lines[1:]:
        pdf.drawString(72, y, line)
        y -= 24
    pdf.showPage()
    pdf.save()
    buffer.seek(0)
    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"receipt-{transaction.id}.pdf",
        mimetype="application/pdf",
    )


def create_app():
    app = Flask(__name__)

    env = os.getenv("FLASK_ENV", "development")
    if env == "production":
        app.config.from_object(ProductionConfig)
    else:
        app.config.from_object(DevelopmentConfig)

    db.init_app(app)
    login_manager.init_app(app)
    bcrypt.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    register_template_helpers(app)
    register_routes(app)
    register_errors(app)
    register_cli(app)

    return app


def admin_required(view_fn):
    @wraps(view_fn)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            return login_manager.unauthorized()
        if current_user.role != "admin":
            abort(403)
        return view_fn(*args, **kwargs)

    return wrapped


def role_required(*allowed_roles):
    def decorator(view_fn):
        @wraps(view_fn)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                return login_manager.unauthorized()
            if current_user.role not in allowed_roles:
                abort(403)
            return view_fn(*args, **kwargs)

        return wrapped

    return decorator


def _login_key(email, ip):
    return f"{email}|{ip}"


def _record_auth_event(event, email=None, user_id=None, detail=None):
    log = AuthAuditLog(
        event=event,
        email=email,
        ip_address=request.remote_addr,
        user_id=user_id,
        detail=detail,
    )
    db.session.add(log)


def _get_or_create_throttle(email, ip):
    state = LoginThrottle.query.filter_by(email=email, ip_address=ip).first()
    if state is None:
        state = LoginThrottle(email=email, ip_address=ip, failure_count=0)
        db.session.add(state)
        db.session.flush()
    return state


def _is_login_locked(email, ip):
    state = LoginThrottle.query.filter_by(email=email, ip_address=ip).first()
    if not state:
        return False, 0
    lock_until = state.lock_until
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if lock_until and lock_until.tzinfo is not None:
        lock_until = lock_until.astimezone(timezone.utc).replace(tzinfo=None)
    if lock_until and lock_until > now:
        remaining = int((lock_until - now).total_seconds() // 60) + 1
        return True, max(remaining, 1)
    if lock_until and lock_until <= now:
        state.lock_until = None
        state.failure_count = 0
        db.session.commit()
    return False, 0


def _record_login_failure(email, ip):
    state = _get_or_create_throttle(email, ip)
    state.failure_count += 1
    if state.failure_count >= MAX_LOGIN_ATTEMPTS:
        state.lock_until = (
            datetime.now(timezone.utc).replace(tzinfo=None)
            + timedelta(minutes=LOCKOUT_MINUTES)
        )
    db.session.commit()


def _clear_login_attempts(email, ip):
    state = LoginThrottle.query.filter_by(email=email, ip_address=ip).first()
    if state:
        db.session.delete(state)
        db.session.commit()


def _flash_form_errors(form):
    for _, errors in form.errors.items():
        for err in errors:
            flash(err, "danger")


def register_template_helpers(app):
    @app.template_filter("money_ksh")
    def money_ksh(value):
        try:
            return f"KSH {float(value):,.2f}"
        except (TypeError, ValueError):
            return "KSH 0.00"


def register_routes(app):
    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/health")
    def health():
        return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))

        form = RegisterForm()
        if form.validate_on_submit():
            existing = User.query.filter(
                (User.email == form.email.data.strip().lower())
                | (User.username == form.username.data.strip())
            ).first()
            if existing:
                flash("A user with that email or username already exists.", "danger")
                return render_template("register.html", form=form)

            password_hash = bcrypt.generate_password_hash(form.password.data).decode("utf-8")
            user = User(
                username=form.username.data.strip(),
                email=form.email.data.strip().lower(),
                password_hash=password_hash,
                role="staff",
            )
            db.session.add(user)
            _record_auth_event(
                event="register",
                email=user.email,
                detail="self-registration created staff user",
            )
            db.session.commit()
            flash("Account created. Please login.", "success")
            return redirect(url_for("login"))

        if request.method == "POST":
            _flash_form_errors(form)

        return render_template("register.html", form=form)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))

        form = LoginForm()
        if form.validate_on_submit():
            email = form.email.data.strip().lower()
            ip = request.remote_addr or "unknown"

            locked, remaining_minutes = _is_login_locked(email, ip)
            if locked:
                _record_auth_event(
                    event="login_locked",
                    email=email,
                    detail=f"locked for {remaining_minutes} minute(s)",
                )
                db.session.commit()
                flash(
                    f"Too many failed logins. Try again in {remaining_minutes} minute(s).",
                    "danger",
                )
                return render_template("login.html", form=form)

            user = User.query.filter_by(email=email).first()
            if user and bcrypt.check_password_hash(user.password_hash, form.password.data):
                _clear_login_attempts(email, ip)
                login_user(user, remember=form.remember.data)
                next_url = request.args.get("next")
                _record_auth_event(event="login_success", email=email, user_id=user.id)
                db.session.commit()
                flash("Welcome back.", "success")
                return redirect(next_url or url_for("dashboard"))
            _record_login_failure(email, ip)
            _record_auth_event(event="login_failed", email=email)
            db.session.commit()
            flash("Invalid email or password.", "danger")

        if request.method == "POST":
            _flash_form_errors(form)

        return render_template("login.html", form=form)

    @app.route("/logout")
    @login_required
    def logout():
        _record_auth_event(event="logout", email=current_user.email, user_id=current_user.id)
        db.session.commit()
        logout_user()
        flash("You have been logged out.", "info")
        return redirect(url_for("login"))

    @app.route("/dashboard")
    @login_required
    @role_required("admin", "staff")
    def dashboard():
        total_customers = Customer.query.count()
        total_services = Service.query.count()
        total_transactions = Transaction.query.count()
        discount_code = "SALON10"
        total_revenue = db.session.scalar(
            db.select(func.coalesce(func.sum(Transaction.amount), Decimal("0.00")))
            .where(Transaction.status == "paid")
        )
        latest_transactions = (
            Transaction.query.order_by(desc(Transaction.created_at)).limit(5).all()
        )
        chart_data = _build_dashboard_chart_data()
        retention_due = _build_retention_candidates(limit=5)

        return render_template(
            "dashboard.html",
            total_customers=total_customers,
            total_services=total_services,
            total_transactions=total_transactions,
            total_revenue=total_revenue,
            latest_transactions=latest_transactions,
            chart_data=chart_data,
            retention_due=retention_due,
            discount_code=discount_code,
        )

    @app.route("/retention/reminder/<int:customer_id>")
    @login_required
    @role_required("admin", "staff")
    def retention_reminder(customer_id):
        customer = db.get_or_404(Customer, customer_id)
        discount_code = "SALON10"
        subject, body = _build_retention_message(customer.full_name, discount_code)
        mailto_link = None
        if customer.email:
            mailto_link = (
                f"mailto:{customer.email}?subject={quote(subject)}&body={quote(body)}"
            )
        return render_template(
            "retention_reminder.html",
            customer=customer,
            discount_code=discount_code,
            message_subject=subject,
            message_body=body,
            mailto_link=mailto_link,
        )

    @app.route("/retention/reminder/<int:customer_id>/send", methods=["POST"])
    @login_required
    @role_required("admin", "staff")
    def retention_send(customer_id):
        customer = db.get_or_404(Customer, customer_id)
        _record_auth_event(
            event="retention_offer",
            email=customer.email,
            user_id=current_user.id,
            detail=f"simulated reminder with code SALON10 for customer {customer.id}",
        )
        db.session.commit()
        flash(
            f"Retention reminder sent to {customer.full_name} (simulation).",
            "success",
        )
        return redirect(url_for("dashboard"))

    @app.route("/location")
    @login_required
    @role_required("admin", "staff")
    def location_view():
        location = SalonLocation.query.first()
        grid_slots = list(range(1, 26))
        highlighted_slot = _extract_shop_slot(location.shop_number if location else None)
        return render_template(
            "location_view.html",
            location=location,
            grid_slots=grid_slots,
            highlighted_slot=highlighted_slot,
        )

    @app.route("/location/manage", methods=["GET", "POST"])
    @role_required("admin")
    def location_manage():
        location = SalonLocation.query.first()
        form = SalonLocationForm(obj=location)

        if form.validate_on_submit():
            if location is None:
                location = SalonLocation()
                db.session.add(location)
            form.populate_obj(location)
            db.session.commit()
            flash("Location details saved.", "success")
            return redirect(url_for("location_view"))

        return render_template("location_manage.html", form=form, location=location)

    @app.route("/services")
    @login_required
    @role_required("admin", "staff")
    def services_list():
        services = Service.query.order_by(Service.name.asc()).all()
        return render_template("services_list.html", services=services)

    @app.route("/services/new", methods=["GET", "POST"])
    @role_required("admin")
    def services_new():
        form = ServiceForm()
        if form.validate_on_submit():
            existing = Service.query.filter_by(name=form.name.data.strip()).first()
            if existing:
                flash("A service with this name already exists.", "danger")
                return render_template("service_form.html", form=form, mode="create")
            service = Service()
            form.populate_obj(service)
            service.name = form.name.data.strip()
            service.price = form.price.data
            db.session.add(service)
            db.session.commit()
            flash("Service created successfully.", "success")
            return redirect(url_for("services_list"))
        return render_template("service_form.html", form=form, mode="create")

    @app.route("/services/<int:service_id>/edit", methods=["GET", "POST"])
    @role_required("admin")
    def services_edit(service_id):
        service = db.get_or_404(Service, service_id)
        form = ServiceForm(obj=service)
        if form.validate_on_submit():
            duplicate = Service.query.filter(
                Service.id != service.id,
                Service.name == form.name.data.strip(),
            ).first()
            if duplicate:
                flash("Another service with this name already exists.", "danger")
                return render_template("service_form.html", form=form, mode="edit", service=service)
            form.populate_obj(service)
            service.name = form.name.data.strip()
            service.price = form.price.data
            db.session.commit()
            flash("Service updated.", "success")
            return redirect(url_for("services_list"))
        return render_template("service_form.html", form=form, mode="edit", service=service)

    @app.route("/services/<int:service_id>/toggle", methods=["POST"])
    @role_required("admin")
    def services_toggle(service_id):
        service = db.get_or_404(Service, service_id)
        service.is_active = not service.is_active
        db.session.commit()
        flash("Service status changed.", "success")
        return redirect(url_for("services_list"))

    @app.route("/customers")
    @login_required
    @role_required("admin", "staff")
    def customers_list():
        customers = Customer.query.order_by(Customer.full_name.asc()).all()
        latest_service_by_customer = {}
        for customer in customers:
            if customer.transactions:
                latest_tx = max(customer.transactions, key=lambda tx: tx.paid_at or tx.created_at)
                latest_service_by_customer[customer.id] = latest_tx.service
        return render_template(
            "customers_list.html",
            customers=customers,
            latest_service_by_customer=latest_service_by_customer,
        )

    @app.route("/customers/new", methods=["GET", "POST"])
    @role_required("admin")
    def customers_new():
        form = CustomerForm()
        if form.validate_on_submit():
            email = form.email.data.strip().lower() if form.email.data else None
            if Customer.query.filter_by(phone=form.phone.data.strip()).first():
                flash("A customer with that phone number already exists.", "danger")
                return render_template("customer_form.html", form=form, mode="create")
            if email and Customer.query.filter_by(email=email).first():
                flash("A customer with that email already exists.", "danger")
                return render_template("customer_form.html", form=form, mode="create")
            customer = Customer(
                full_name=form.full_name.data.strip(),
                phone=form.phone.data.strip(),
                email=email,
                notes=form.notes.data.strip() if form.notes.data else None,
            )
            db.session.add(customer)
            db.session.commit()
            flash("Customer created successfully.", "success")
            return redirect(url_for("customers_list"))

        return render_template("customer_form.html", form=form, mode="create")

    @app.route("/customers/<int:customer_id>/edit", methods=["GET", "POST"])
    @role_required("admin")
    def customers_edit(customer_id):
        customer = db.get_or_404(Customer, customer_id)
        form = CustomerForm(obj=customer)
        if form.validate_on_submit():
            email = form.email.data.strip().lower() if form.email.data else None
            duplicate_phone = Customer.query.filter(
                Customer.id != customer.id,
                Customer.phone == form.phone.data.strip(),
            ).first()
            if duplicate_phone:
                flash("Another customer uses that phone number.", "danger")
                return render_template("customer_form.html", form=form, mode="edit", customer=customer)
            if email:
                duplicate_email = Customer.query.filter(
                    Customer.id != customer.id,
                    Customer.email == email,
                ).first()
                if duplicate_email:
                    flash("Another customer uses that email.", "danger")
                    return render_template("customer_form.html", form=form, mode="edit", customer=customer)
            customer.full_name = form.full_name.data.strip()
            customer.phone = form.phone.data.strip()
            customer.email = email
            customer.notes = form.notes.data.strip() if form.notes.data else None
            db.session.commit()
            flash("Customer updated.", "success")
            return redirect(url_for("customers_list"))
        return render_template("customer_form.html", form=form, mode="edit", customer=customer)

    @app.route("/transactions")
    @login_required
    @role_required("admin", "staff")
    def transactions_list():
        transactions = Transaction.query.order_by(desc(Transaction.paid_at)).all()
        return render_template("transactions_list.html", transactions=transactions)

    @app.route("/transactions/new", methods=["GET", "POST"])
    @role_required("admin")
    def transactions_new():
        if not Customer.query.count() or not Service.query.count():
            flash("Please add at least one customer and one service first.", "warning")
            return redirect(url_for("dashboard"))

        form = TransactionForm()
        form.customer_id.choices = [
            (c.id, f"{c.full_name} ({c.phone})") for c in Customer.query.order_by(Customer.full_name).all()
        ]
        form.service_id.choices = [
            (s.id, f"{s.name} - KSH {float(s.price):,.2f}") for s in Service.query.order_by(Service.name).all()
        ]

        selected_customer = request.args.get("customer_id", type=int)
        selected_service = request.args.get("service_id", type=int)

        if request.method == "GET":
            valid_customer_ids = {cid for cid, _ in form.customer_id.choices}
            valid_service_ids = {sid for sid, _ in form.service_id.choices}

            if selected_customer in valid_customer_ids:
                form.customer_id.data = selected_customer
            if selected_service in valid_service_ids:
                form.service_id.data = selected_service

            service_to_prefill = form.service_id.data
            if service_to_prefill is None and form.service_id.choices:
                service_to_prefill = form.service_id.choices[0][0]
                form.service_id.data = service_to_prefill

            if service_to_prefill is not None:
                first_service = db.session.get(Service, service_to_prefill)
                if first_service:
                    form.amount.data = first_service.price

        if form.validate_on_submit():
            service = db.get_or_404(Service, form.service_id.data)
            transaction = Transaction(
                customer_id=form.customer_id.data,
                service_id=form.service_id.data,
                staff_user_id=current_user.id,
                amount=form.amount.data,
                payment_method=form.payment_method.data,
                status=form.status.data,
                paid_at=datetime.combine(form.paid_at.data, datetime.min.time()),
            )
            if transaction.amount <= 0:
                flash("Amount must be greater than zero.", "danger")
                return render_template("transaction_form.html", form=form)
            if service.price > 0 and transaction.amount <= 0:
                flash("Amount is invalid for selected service.", "danger")
                return render_template("transaction_form.html", form=form)
            db.session.add(transaction)
            db.session.commit()
            flash("Transaction saved.", "success")
            if transaction.status == "pending":
                return redirect(url_for("transaction_checkout", transaction_id=transaction.id))
            return redirect(url_for("transaction_receipt", transaction_id=transaction.id))

        return render_template("transaction_form.html", form=form)

    @app.route("/transactions/<int:transaction_id>/checkout", methods=["GET", "POST"])
    @role_required("admin", "staff")
    def transaction_checkout(transaction_id):
        transaction = db.get_or_404(Transaction, transaction_id)
        if request.method == "POST":
            transaction.payment_method = request.form.get("payment_method", transaction.payment_method)
            transaction.status = "paid"
            transaction.paid_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.session.commit()

            if request.form.get("email_invoice") == "on":
                customer_email = transaction.customer.email or "no email on customer profile"
                flash(f"Invoice email queued for {customer_email} (simulated).", "info")

            flash("Payment processed successfully (simulated checkout).", "success")
            return redirect(url_for("transaction_receipt", transaction_id=transaction.id))

        return render_template("transaction_checkout.html", transaction=transaction)

    @app.route("/transactions/<int:transaction_id>/receipt")
    @role_required("admin", "staff")
    def transaction_receipt(transaction_id):
        transaction = db.get_or_404(Transaction, transaction_id)
        return render_template("transaction_receipt.html", transaction=transaction)

    @app.route("/transactions/<int:transaction_id>/receipt/download")
    @role_required("admin", "staff")
    def transaction_receipt_download(transaction_id):
        transaction = db.get_or_404(Transaction, transaction_id)
        return _send_receipt(transaction)


def register_errors(app):
    @app.errorhandler(403)
    def forbidden(_):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(_):
        return render_template("errors/500.html"), 500


def register_cli(app):
    @app.cli.command("create-admin")
    def create_admin_command():
        username = input("Admin username: ").strip()
        email = input("Admin email: ").strip().lower()
        password = input("Admin password: ").strip()

        if not username or not email or not password:
            print("Username, email, and password are required.")
            return

        existing = User.query.filter((User.email == email) | (User.username == username)).first()
        if existing:
            print("A user with that email or username already exists.")
            return

        password_hash = bcrypt.generate_password_hash(password).decode("utf-8")
        admin = User(
            username=username,
            email=email,
            password_hash=password_hash,
            role="admin",
        )
        db.session.add(admin)
        _record_auth_event(event="admin_created_cli", email=email, user_id=None)
        db.session.commit()
        print("Admin user created successfully.")

    @app.cli.command("seed")
    def seed_command():
        admin = User.query.filter_by(email="admin@example.com").first()
        if not admin:
            password_hash = bcrypt.generate_password_hash("Admin@123").decode("utf-8")
            admin = User(
                username="admin",
                email="admin@example.com",
                password_hash=password_hash,
                role="admin",
            )
            db.session.add(admin)

        if Service.query.count() == 0:
            sample_services = [
                Service(name="Hair Cut", description="Standard hair cut", price=Decimal("500.00"), duration_minutes=30),
                Service(name="Hair Braiding", description="Professional braiding", price=Decimal("1500.00"), duration_minutes=90),
                Service(name="Facial", description="Basic facial treatment", price=Decimal("1200.00"), duration_minutes=60),
            ]
            db.session.add_all(sample_services)

        db.session.commit()
        print("Seed data inserted. Admin login: admin@example.com / Admin@123")


app = create_app()


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(host="0.0.0.0", port=5000)
