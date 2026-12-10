import os
import secrets
from flask import Flask, g, request, render_template_string, url_for

app = Flask(__name__)

# Secure configuration
app.secret_key = os.getenv("FLASK_SECRET_KEY", secrets.token_urlsafe(32))
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=False,  # Set to True when serving over HTTPS
)

# Database setup
DATABASE = os.path.join(app.instance_path, "products.db")
os.makedirs(app.instance_path, exist_ok=True)


def get_db():
    """Open a new database connection if there is none yet for the current application context."""
    if "db" not in g:
        g.db = sqlite3.connect(
            DATABASE,
            detect_types=sqlite3.PARSE_DECLTYPES,
        )
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception):
    """Close the database again at the end of the request."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create the products table and add some sample data."""
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS product (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            price REAL
        )
        """
    )
    # Insert sample data only if table is empty
    cur = db.execute("SELECT COUNT(*) FROM product")
    count = cur.fetchone()[0]
    if count == 0:
        sample_products = [
            ("Apple iPhone 14", "Latest iPhone model", 999.99),
            ("Samsung Galaxy S23", "Flagship Android phone", 899.99),
            ("Google Pixel 8", "Pure Android experience", 799.99),
            ("Sony WH-1000XM4", "Noise‑cancelling headphones", 349.99),
            ("Dell XPS 13", "Ultrabook laptop", 1199.00),
        ]
        db.executemany(
            "INSERT INTO product (name, description, price) VALUES (?, ?, ?)",
            sample_products,
        )
    db.commit()


@app.after_request
def set_security_headers(response):
    """Add common security headers to each response."""
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "no-referrer-when-downgrade"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'"
    return response


@app.route("/", methods=["GET"])
def index():
    query = request.args.get("q", "").strip()
    db = get_db()
    products = []
    if query:
        like_pattern = f"%{query}%"
        products = db.execute(
            "SELECT * FROM product WHERE name LIKE ? ORDER BY name",
            (like_pattern,),
        ).fetchall()
    return render_template_string(
        """
        <!doctype html>
        <html lang="en">
        <head>
            <meta charset="utf-8">
            <title>Product Search</title>
        </head>
        <body>
        <h1>Search Products</h1>
        <form method="get" action="{{ url_for('index') }}">
            <input type="text" name="q" placeholder="Enter product name"
                   value="{{ request.args.get('q', '')|e }}">
            <button type="submit">Search</button>
        </form>

        {% if query %}
            <h2>Results for "{{ query|e }}"</h2>
            {% if products %}
                <ul>
                {% for p in products %}
                    <li>
                        <strong>{{ p.name|e }}</strong> — ${{ "%.2f"|format(p.price) }}<br>
                        {{ p.description|e }}
                    </li>
                {% endfor %}
                </ul>
            {% else %}
                <p>No products found.</p>
            {% endif %}
        {% endif %}
        </body>
        </html>
        """,
        query=query,
        products=products,
    )


if __name__ == "__main__":
    with app.app_context():
        init_db()
    # Debug mode should not be enabled in production
    app.run(debug=False)
