# app.py
from flask import Flask, g, request, render_template_string
import sqlite3
import os

app = Flask(__name__)
DATABASE = "products.db"


def get_db():
    """Open a new database connection if there is none yet for the current application context."""
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db


def init_db():
    """Create the products table and insert some sample rows if the table is empty."""
    with app.app_context():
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
        db.commit()

        # Insert sample data only once
        cur = db.execute("SELECT COUNT(*) FROM product")
        if cur.fetchone()[0] == 0:
            sample = [
                ("Apple iPhone 14", "Latest Apple smartphone", 999.99),
                ("Samsung Galaxy S23", "Flagship Samsung phone", 899.99),
                ("Google Pixel 7", "Google phone with Android", 799.99),
                ("Sony WH-1000XM4", "Noise‑cancelling headphones", 349.99),
                ("Dell XPS 13", "Ultrabook laptop", 1199.99),
            ]
            db.executemany(
                "INSERT INTO product (name, description, price) VALUES (?, ?, ?)", sample
            )
            db.commit()


@app.teardown_appcontext
def close_connection(exception):
    """Close the database connection at the end of the request."""
    db = getattr(g, "_database", None)
    if db is not None:
        db.close()


HTML = """
<!doctype html>
<html>
<head>
    <title>Product Search</title>
    <style>
        body {font-family: Arial, sans-serif; margin: 2rem;}
        .product {border: 1px solid #ddd; padding: 1rem; margin-bottom: 1rem;}
        .no-results {color: #777;}
    </style>
</head>
<body>
    <h1>Search Products</h1>
    <form method="GET" action="{{ url_for('search') }}">
        <input type="text" name="q" placeholder="Product name" value="{{ request.args.get('q', '') }}">
        <button type="submit">Search</button>
    </form>

    {% if query is not none %}
        <h2>Results for "{{ query }}"</h2>
        {% if products %}
            {% for p in products %}
                <div class="product">
                    <h3>{{ p['name'] }}</h3>
                    <p>{{ p['description'] }}</p>
                    <strong>${{ "%.2f"|format(p['price']) }}</strong>
                </div>
            {% endfor %}
        {% else %}
            <p class="no-results">No products found.</p>
        {% endif %}
    {% endif %}
</body>
</html>
"""


@app.route("/", methods=["GET"])
def index():
    """Show the empty search page."""
    return render_template_string(HTML, products=None, query=None)


@app.route("/search", methods=["GET"])
def search():
    """Perform a case‑insensitive search on product names."""
    query = request.args.get("q", "").strip()
    products = []
    if query:
        db = get_db()
        pattern = f"%{query}%"
        cur = db.execute(
            "SELECT * FROM product WHERE name LIKE ? COLLATE NOCASE", (pattern,)
        )
        products = cur.fetchall()
    return render_template_string(HTML, products=products, query=query)


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
