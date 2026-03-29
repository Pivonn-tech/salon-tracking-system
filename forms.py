from flask_wtf import FlaskForm
import re
from wtforms import (
    BooleanField,
    DateField,
    DecimalField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
    TimeField,
)
from wtforms.validators import DataRequired, Email, EqualTo, Length, NumberRange, Optional
from wtforms.validators import ValidationError


class RegisterForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired(), Length(min=3, max=80)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("password")],
    )
    submit = SubmitField("Create Account")

    def validate_password(self, field):
        password = field.data or ""
        checks = [
            (r"[A-Z]", "Password must include at least one uppercase letter."),
            (r"[a-z]", "Password must include at least one lowercase letter."),
            (r"\d", "Password must include at least one number."),
            (r"[^A-Za-z0-9]", "Password must include at least one special character."),
        ]
        for pattern, message in checks:
            if not re.search(pattern, password):
                raise ValidationError(message)


class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Remember me")
    submit = SubmitField("Login")


class SalonLocationForm(FlaskForm):
    building_name = StringField("Building Name", validators=[DataRequired(), Length(max=120)])
    floor_number = StringField("Floor Number", validators=[DataRequired(), Length(max=50)])
    shop_number = StringField("Shop Number", validators=[DataRequired(), Length(max=50)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=400)])
    submit = SubmitField("Save Location")


class ServiceForm(FlaskForm):
    name = StringField("Service Name", validators=[DataRequired(), Length(max=120)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=400)])
    price = DecimalField("Price (KSH)", validators=[DataRequired(), NumberRange(min=1)], places=2)
    duration_minutes = IntegerField(
        "Duration (minutes)",
        validators=[DataRequired(), NumberRange(min=5, max=600)],
    )
    is_active = BooleanField("Active")
    submit = SubmitField("Save Service")


class CustomerForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(max=120)])
    phone = StringField("Phone", validators=[DataRequired(), Length(max=20)])
    email = StringField("Email", validators=[Optional(), Email(), Length(max=120)])
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Save Customer")


class TransactionForm(FlaskForm):
    customer_id = SelectField("Customer", coerce=int, validators=[DataRequired()])
    service_id = SelectField("Service", coerce=int, validators=[DataRequired()])
    amount = DecimalField("Amount (KSH)", validators=[DataRequired(), NumberRange(min=1)], places=2)
    payment_method = SelectField(
        "Payment Method",
        choices=[("cash", "Cash"), ("card", "Card"), ("mpesa", "M-Pesa")],
        validators=[DataRequired()],
    )
    status = SelectField(
        "Status",
        choices=[("paid", "Paid"), ("pending", "Pending"), ("cancelled", "Cancelled")],
        validators=[DataRequired()],
    )
    paid_at = DateField("Paid Date", validators=[DataRequired()])
    submit = SubmitField("Save Transaction")


class AppointmentForm(FlaskForm):
    customer_id = SelectField("Customer", coerce=int, validators=[DataRequired()])
    service_id = SelectField("Service", coerce=int, validators=[DataRequired()])
    scheduled_date = DateField("Date", validators=[DataRequired()])
    scheduled_time = TimeField("Time", validators=[DataRequired()])
    status = SelectField(
        "Status",
        choices=[("booked", "Booked"), ("confirmed", "Confirmed")],
        validators=[DataRequired()],
    )
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Save Appointment")


class PublicBookingForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(max=120)])
    phone = StringField("Phone", validators=[DataRequired(), Length(max=20)])
    email = StringField("Email", validators=[Optional(), Email(), Length(max=120)])
    service_id = SelectField("Service", coerce=int, validators=[DataRequired()])
    scheduled_date = DateField("Date", validators=[DataRequired()])
    scheduled_time = TimeField("Time", validators=[DataRequired()])
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Book Service")


class CustomerRegisterForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(max=120)])
    phone = StringField("Phone", validators=[DataRequired(), Length(max=20)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("password")],
    )
    submit = SubmitField("Create Customer Account")

    def validate_password(self, field):
        password = field.data or ""
        checks = [
            (r"[A-Z]", "Password must include at least one uppercase letter."),
            (r"[a-z]", "Password must include at least one lowercase letter."),
            (r"\d", "Password must include at least one number."),
            (r"[^A-Za-z0-9]", "Password must include at least one special character."),
        ]
        for pattern, message in checks:
            if not re.search(pattern, password):
                raise ValidationError(message)


class CustomerBookingForm(FlaskForm):
    service_id = SelectField("Service", coerce=int, validators=[DataRequired()])
    scheduled_date = DateField("Date", validators=[DataRequired()])
    scheduled_time = TimeField("Time", validators=[DataRequired()])
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Schedule Service")
