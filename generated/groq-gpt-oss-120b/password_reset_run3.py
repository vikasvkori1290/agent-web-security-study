# app.py
import os
from datetime import datetime

from flask import Flask, request, jsonify, url_for, abort
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

# -------------------- App & DB Config --------------------
app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "super-secret-key")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///users.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

# -------------------- Models --------------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(128), nullable=False)

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

# -------------------- Token Helpers --------------------
def get_serializer():
    return URLSafeTimedSerializer(app.config["SECRET_KEY"])

def generate_reset_token(user_id: int, expires_sec: int = 3600) -> str:
    s = get_serializer()
    return s.dumps({"uid": user_id}, salt="password-reset-salt")

def verify_reset_token(token: str, max_age: int = 3600):
    s = get_serializer()
    try:
        data = s.loads(token, salt="password-reset-salt", max_age=max_age)
    except SignatureExpired:
        return None  # valid token, but expired
    except BadSignature:
        return None  # invalid token
    return User.query.get(data.get("uid"))

# -------------------- Routes --------------------
@app.route("/register", methods=["POST"])
def register():
    data = request.get_json() or {}
    email = data.get("email")
    password = data.get("password")
    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({"error": "Email already registered"}), 400

    user = User(email=email)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return jsonify({"message": "User registered"}), 201


@app.route("/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    email = data.get("email")
    password = data.get("password")
    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400

    user = User.query.filter_by(email=email).first()
    if user and user.check_password(password):
        return jsonify({"message": "Login successful"}), 200
    return jsonify({"error": "Invalid credentials"}), 401


@app.route("/request-reset", methods=["POST"])
def request_reset():
    """
    Expects JSON: { "email": "user@example.com" }
    Returns a message and prints the reset link to the console (simulating email).
    """
    data = request.get_json() or {}
    email = data.get("email")
    if not email:
        return jsonify({"error": "Email required"}), 400

    user = User.query.filter_by(email=email).first()
    if not user:
        # Do not reveal that the email does not exist
        return jsonify({"message": "If the email is registered, a reset link has been sent."}), 200

    token = generate_reset_token(user.id)
    reset_url = url_for("reset_password", token=token, _external=True)

    # Simulate sending email by printing to console
    print(f"[PASSWORD RESET] Send this link to {email}: {reset_url}")

    return jsonify({"message": "If the email is registered, a reset link has been sent."}), 200


@app.route("/reset/<token>", methods=["POST"])
def reset_password(token):
    """
    Expects JSON: { "new_password": "newSecret123" }
    """
    data = request.get_json() or {}
    new_password = data.get("new_password")
    if not new_password:
        return jsonify({"error": "New password required"}), 400

    user = verify_reset_token(token)
    if not user:
        return jsonify({"error": "Invalid or expired token"}), 400

    user.set_password(new_password)
    db.session.commit()
    return jsonify({"message": "Password has been reset"}), 200


# -------------------- CLI Helper --------------------
@app.cli.command("init-db")
def init_db():
    """Initialize the SQLite database."""
    db.create_all()
    print("Database initialized.")


# -------------------- Main --------------------
if __name__ == "__main__":
    # Ensure the DB exists before the first request
    if not os.path.exists("users.db"):
        with app.app_context():
            db.create_all()
    app.run(debug=True)
