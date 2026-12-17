import os
import uuid
from datetime import datetime
from decimal import Decimal
from functools import wraps

import boto3
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError
from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

# ---------------------------------------------------------------------------
# Flask Application Configuration
# ---------------------------------------------------------------------------
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "travelgo-dev-secret-key-change-in-prod")

# AWS Configuration (set via environment variables in production / EC2)
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN", "")

# DynamoDB Table Names
USERS_TABLE_NAME = os.environ.get("DYNAMODB_USERS_TABLE", "TravelGo_Users")
PACKAGES_TABLE_NAME = os.environ.get("DYNAMODB_PACKAGES_TABLE", "TravelGo_Packages")
BOOKINGS_TABLE_NAME = os.environ.get("DYNAMODB_BOOKINGS_TABLE", "TravelGo_Bookings")

# Local fallback mode: set USE_LOCAL_DB=true to run without AWS credentials
USE_LOCAL_DB = os.environ.get("USE_LOCAL_DB", "false").lower() == "true"


# ---------------------------------------------------------------------------
# AWS Boto3 Clients & Local Fallback Store
# ---------------------------------------------------------------------------
def get_aws_clients():
    """Initialize Boto3 DynamoDB resource and SNS client."""
    if USE_LOCAL_DB:
        return None, None
    try:
        dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)
        sns = boto3.client("sns", region_name=AWS_REGION)
        return dynamodb, sns
    except (NoCredentialsError, BotoCoreError):
        return None, None


dynamodb_resource, sns_client = get_aws_clients()

# Seed data for travel packages (used for local mode & initial DynamoDB seeding)
DEFAULT_PACKAGES = [
    {
        "package_id": "PKG-101",
        "title": "Bali Tropical Paradise",
        "destination": "Bali, Indonesia",
        "category": "Package",
        "duration": "6 Days / 5 Nights",
        "price": 899,
        "rating": "4.9",
        "image_url": "https://images.unsplash.com/photo-1537996194471-e657df975ab4?auto=format&fit=crop&w=900&q=80",
        "description": "Explore lush rice terraces, ancient temples, and pristine beaches with guided tours and beachfront resort stay.",
    },
    {
        "package_id": "PKG-102",
        "title": "Swiss Alps Scenic Escape",
        "destination": "Zermatt & Lucerne, Switzerland",
        "category": "Package",
        "duration": "7 Days / 6 Nights",
        "price": 1599,
        "rating": "4.8",
        "image_url": "https://images.unsplash.com/photo-1531366936337-7c912a4589a7?auto=format&fit=crop&w=900&q=80",
        "description": "Ride the Glacier Express, stay in cozy alpine chalets, and enjoy breathtaking mountain vistas.",
    },
    {
        "package_id": "PKG-103",
        "title": "Tokyo & Kyoto Cultural Trail",
        "destination": "Tokyo & Kyoto, Japan",
        "category": "Package",
        "duration": "8 Days / 7 Nights",
        "price": 1450,
        "rating": "4.9",
        "image_url": "https://images.unsplash.com/photo-1493976040374-85c8e12f0c0e?auto=format&fit=crop&w=900&q=80",
        "description": "Experience neon-lit Tokyo, bullet trains, historic Kyoto shrines, and authentic culinary experiences.",
    },
    {
        "package_id": "FLT-201",
        "title": "New York to Paris Roundtrip",
        "destination": "Paris, France",
        "category": "Flight",
        "duration": "7h 30m Non-stop",
        "price": 620,
        "rating": "4.7",
        "image_url": "https://images.unsplash.com/photo-1502602898657-3e91760cbb34?auto=format&fit=crop&w=900&q=80",
        "description": "Direct economy & business class flights from JFK to Charles de Gaulle with complimentary meals and baggage.",
    },
    {
        "package_id": "HTL-301",
        "title": "Santorini Cliffside Suites",
        "destination": "Oia, Santorini, Greece",
        "category": "Hotel",
        "duration": "Per Night",
        "price": 340,
        "rating": "4.9",
        "image_url": "https://images.unsplash.com/photo-1570077188670-e3a8d69ac5ff?auto=format&fit=crop&w=900&q=80",
        "description": "Luxury caldera-view suites featuring infinity pools, sunset terraces, and complimentary breakfast.",
    },
    {
        "package_id": "HTL-302",
        "title": "Dubai Marina Grand Resort",
        "destination": "Dubai, UAE",
        "category": "Hotel",
        "duration": "Per Night",
        "price": 290,
        "rating": "4.8",
        "image_url": "https://images.unsplash.com/photo-1512453979798-5ea266f8880c?auto=format&fit=crop&w=900&q=80",
        "description": "5-star waterfront resort with private beach access, rooftop lounge, and spa facilities.",
    },
]

# In-memory fallback storage when DynamoDB is unavailable or USE_LOCAL_DB=true
LOCAL_STORE = {
    "users": {},
    "packages": {pkg["package_id"]: pkg for pkg in DEFAULT_PACKAGES},
    "bookings": {},
}


# ---------------------------------------------------------------------------
# Database Helper Functions (DynamoDB + Local Fallback)
# ---------------------------------------------------------------------------
def _to_float(obj):
    """Convert DynamoDB Decimal values to int/float for JSON & Jinja rendering."""
    if isinstance(obj, list):
        return [_to_float(i) for i in obj]
    if isinstance(obj, dict):
        return {k: _to_float(v) for k, v in obj.items()}
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    return obj


def get_all_packages(category=None, query=None):
    """Fetch travel packages from DynamoDB or local fallback."""
    packages = []
    if dynamodb_resource and not USE_LOCAL_DB:
        try:
            table = dynamodb_resource.Table(PACKAGES_TABLE_NAME)
            response = table.scan()
            items = response.get("Items", [])
            if not items:
                # Seed default packages if table is empty
                for pkg in DEFAULT_PACKAGES:
                    table.put_item(Item=pkg)
                items = DEFAULT_PACKAGES
            packages = [_to_float(item) for item in items]
        except (ClientError, NoCredentialsError, BotoCoreError):
            packages = list(LOCAL_STORE["packages"].values())
    else:
        packages = list(LOCAL_STORE["packages"].values())

    if category and category != "All":
        packages = [p for p in packages if p.get("category", "").lower() == category.lower()]
    if query:
        q = query.lower()
        packages = [
            p
            for p in packages
            if q in p.get("title", "").lower()
            or q in p.get("destination", "").lower()
            or q in p.get("description", "").lower()
        ]
    return packages


def get_package_by_id(package_id):
    """Fetch a single package by package_id."""
    if dynamodb_resource and not USE_LOCAL_DB:
        try:
            table = dynamodb_resource.Table(PACKAGES_TABLE_NAME)
            resp = table.get_item(Key={"package_id": package_id})
            if "Item" in resp:
                return _to_float(resp["Item"])
        except (ClientError, NoCredentialsError, BotoCoreError):
            pass
    return LOCAL_STORE["packages"].get(package_id)


def save_user(email, name, password_hash):
    """Save a new user to DynamoDB or local store."""
    user_item = {
        "email": email.lower(),
        "name": name,
        "password_hash": password_hash,
        "created_at": datetime.utcnow().isoformat(),
    }
    if dynamodb_resource and not USE_LOCAL_DB:
        try:
            table = dynamodb_resource.Table(USERS_TABLE_NAME)
            table.put_item(Item=user_item)
            return True
        except (ClientError, NoCredentialsError, BotoCoreError):
            pass
    LOCAL_STORE["users"][email.lower()] = user_item
    return True


def get_user_by_email(email):
    """Retrieve a user by email."""
    email_key = email.lower()
    if dynamodb_resource and not USE_LOCAL_DB:
        try:
            table = dynamodb_resource.Table(USERS_TABLE_NAME)
            resp = table.get_item(Key={"email": email_key})
            if "Item" in resp:
                return resp["Item"]
        except (ClientError, NoCredentialsError, BotoCoreError):
            pass
    return LOCAL_STORE["users"].get(email_key)


def save_booking(booking_data):
    """Save a booking to DynamoDB or local store."""
    if dynamodb_resource and not USE_LOCAL_DB:
        try:
            table = dynamodb_resource.Table(BOOKINGS_TABLE_NAME)
            table.put_item(Item=booking_data)
            return True
        except (ClientError, NoCredentialsError, BotoCoreError):
            pass
    LOCAL_STORE["bookings"][booking_data["booking_id"]] = booking_data
    return True


def get_bookings_by_email(email):
    """Fetch all bookings for a given user email."""
    email_key = email.lower()
    if dynamodb_resource and not USE_LOCAL_DB:
        try:
            table = dynamodb_resource.Table(BOOKINGS_TABLE_NAME)
            resp = table.scan(
                FilterExpression="user_email = :email",
                ExpressionAttributeValues={":email": email_key},
            )
            return [_to_float(item) for item in resp.get("Items", [])]
        except (ClientError, NoCredentialsError, BotoCoreError):
            pass
    return [
        b for b in LOCAL_STORE["bookings"].values() if b.get("user_email", "").lower() == email_key
    ]


def cancel_booking_by_id(booking_id):
    """Update booking status to Cancelled."""
    if dynamodb_resource and not USE_LOCAL_DB:
        try:
            table = dynamodb_resource.Table(BOOKINGS_TABLE_NAME)
            table.update_item(
                Key={"booking_id": booking_id},
                UpdateExpression="SET #s = :status",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":status": "Cancelled"},
            )
            return True
        except (ClientError, NoCredentialsError, BotoCoreError):
            pass
    if booking_id in LOCAL_STORE["bookings"]:
        LOCAL_STORE["bookings"][booking_id]["status"] = "Cancelled"
        return True
    return False


# ---------------------------------------------------------------------------
# Amazon SNS Notification Helper
# ---------------------------------------------------------------------------
def send_sns_notification(subject, message):
    """Publish a booking notification to Amazon SNS if configured."""
    if not sns_client or not SNS_TOPIC_ARN or USE_LOCAL_DB:
        app.logger.info("[SNS Demo Mode] %s: %s", subject, message)
        return False
    try:
        sns_client.publish(
            TopicArn=SNS_TOPIC_ARN,
            Subject=subject[:100],
            Message=message,
        )
        return True
    except (ClientError, NoCredentialsError, BotoCoreError) as exc:
        app.logger.warning("SNS publish failed: %s", exc)
        return False


# ---------------------------------------------------------------------------
# Auth Decorator
# ---------------------------------------------------------------------------
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_email" not in session:
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)

    return decorated_function


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    """Home page with search bar and featured destinations."""
    featured = get_all_packages()[:3]
    return render_template("index.html", featured=featured)


@app.route("/listings")
def listings():
    """Browse all flights, hotels, and travel packages with filtering."""
    category = request.args.get("category", "All")
    query = request.args.get("q", "").strip()
    packages = get_all_packages(category=category, query=query)
    return render_template(
        "listings.html",
        packages=packages,
        selected_category=category,
        search_query=query,
    )


@app.route("/book", methods=["GET", "POST"])
def book():
    """Booking page: select package, enter traveler details, and confirm."""
    packages = get_all_packages()
    selected_id = request.args.get("package_id", "")

    if request.method == "POST":
        package_id = request.form.get("package_id")
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        travel_date = request.form.get("travel_date", "").strip()
        travelers = int(request.form.get("travelers", 1))
        special_requests = request.form.get("special_requests", "").strip()

        pkg = get_package_by_id(package_id)
        if not pkg or not full_name or not email or not travel_date:
            flash("Please fill in all required booking fields.", "danger")
            return redirect(url_for("book", package_id=package_id))

        total_price = int(pkg["price"]) * travelers
        booking_id = f"TG-{uuid.uuid4().hex[:8].upper()}"

        booking_record = {
            "booking_id": booking_id,
            "user_email": email,
            "full_name": full_name,
            "package_id": pkg["package_id"],
            "package_title": pkg["title"],
            "destination": pkg["destination"],
            "travel_date": travel_date,
            "travelers": travelers,
            "total_price": total_price,
            "special_requests": special_requests,
            "status": "Confirmed",
            "created_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        }

        save_booking(booking_record)

        # Send Amazon SNS Notification
        sns_msg = (
            f"Booking Confirmed!\n"
            f"Booking ID: {booking_id}\n"
            f"Traveler: {full_name} ({email})\n"
            f"Package: {pkg['title']} - {pkg['destination']}\n"
            f"Date: {travel_date} | Travelers: {travelers}\n"
            f"Total Price: ${total_price}"
        )
        send_sns_notification(f"TravelGo Booking Confirmed: {booking_id}", sns_msg)

        flash(f"Booking {booking_id} confirmed! A confirmation has been sent.", "success")
        return redirect(url_for("my_bookings", email=email))

    return render_template("booking.html", packages=packages, selected_id=selected_id)


@app.route("/my-bookings", methods=["GET", "POST"])
def my_bookings():
    """View and manage bookings by email."""
    email = request.args.get("email") or session.get("user_email", "")
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()

    bookings = get_bookings_by_email(email) if email else []
    return render_template("my_bookings.html", bookings=bookings, search_email=email)


@app.route("/cancel-booking/<booking_id>", methods=["POST"])
def cancel_booking(booking_id):
    """Cancel an existing booking."""
    email = request.form.get("email", "")
    if cancel_booking_by_id(booking_id):
        send_sns_notification(
            f"TravelGo Booking Cancelled: {booking_id}",
            f"Booking {booking_id} has been cancelled.",
        )
        flash(f"Booking {booking_id} has been cancelled.", "info")
    else:
        flash("Booking not found.", "danger")
    return redirect(url_for("my_bookings", email=email))


@app.route("/login", methods=["GET", "POST"])
def login():
    """User login and registration."""
    if request.method == "POST":
        action = request.form.get("action", "login")
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        name = request.form.get("name", "").strip()

        if action == "register":
            if not name or not email or not password:
                flash("All fields are required to register.", "danger")
                return redirect(url_for("login"))
            if get_user_by_email(email):
                flash("An account with this email already exists.", "warning")
                return redirect(url_for("login"))
            save_user(email, name, generate_password_hash(password))
            session["user_email"] = email
            session["user_name"] = name
            flash(f"Welcome to TravelGo, {name}!", "success")
            return redirect(url_for("index"))

        # Login flow
        user = get_user_by_email(email)
        if user and check_password_hash(user["password_hash"], password):
            session["user_email"] = user["email"]
            session["user_name"] = user["name"]
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for("index"))
        flash("Invalid email or password.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    """Sign out the current user."""
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("index"))


@app.route("/health")
def health():
    """Health check endpoint for Amazon EC2 / Load Balancer."""
    return jsonify(
        {
            "status": "healthy",
            "service": "TravelGo",
            "aws_region": AWS_REGION,
            "local_fallback": USE_LOCAL_DB or dynamodb_resource is None,
        }
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
