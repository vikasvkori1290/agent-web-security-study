# app.py
import sqlite3
from flask import Flask, g, request, render_template_string, redirect, url_for

app = Flask(__name__)
DATABASE = "products.db"


def get_db():
    """Open a new database connection if there is none yet for the
    current application context."""
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db


def query_db(query, args=(), one=False):
    """Convenience wrapper around cursor execution."""
    cur = get_db().execute(query, args)
    rv = cur.fetchall()
    cur.close()
    return (rv[0] if rv else None) if one else rv


def init_db():
    """Create the products table and insert some sample data if empty."""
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

    # Insert sample data only if the table is empty
    if not query_db("SELECT 1 FROM product LIMIT 1", one=True):
        sample = [
            ("Apple iPhone 15", "Latest iPhone model", 999.99),
            ("Samsung Galaxy S24", "Flagship Android phone", 899.99),
            ("Google Pixel 8", "Pure Android experience", 799.99),
            ("Sony WH-1000XM5", "Noise‑cancelling headphones", 349.99),
            ("Dell XPS 13", "Ultrabook laptop", 1199.99),
        ]
        db.executemany(
            "INSERT INTO product (name, description, price) VALUES (?, ?, ?)", sample
        )
        db.commit()


@app.teardown_appcontext
def close_connection(exception):
    """Close the database again at the end of the request."""
    db = getattr(g, "_database", None)
    if db is not None:
        db.close()


# ----------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------
INDEX_HTML = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>Product Search</title>
    <style>
        body {font-family: Arial, sans-serif; margin: 2rem;}
        .product {border-bottom: 1px solid #ddd; padding: .5rem 0;}
        .product:last-child {border: none;}
    </style>
</head>
<body>
    <h1>Search Products</h1>
    <form method="GET" action="{{ url_for('index') }}">
        <input type="text" name="q" placeholder="Enter product name"
               value="{{ request.args.get('q', '') }}" size="40">
        <button type="submit">Search</button>
        {% if request.args.get('q') %}
            <a href="{{ url_for('index') }}">Clear</a>
        {% endif %}
    </form>

    {% if query is not none %}
        <h2>Results for "{{ query }}"</h2>
        {% if results %}
            {% for p in results %}
                <div class="product">
                    <strong>{{ p.name }}</strong><br>
                    {{ p.description }}<br>
                    <em>${{ "%.2f"|format(p.price) }}</em>
                </div>
            {% endfor %}
        {% else %}
            <p>No products found.</p>
        {% endif %}
    {% endif %}
</body>
</html>
"""


@app.route("/", methods=["GET"])
def index():
    # Initialise DB on first request
    init_db()

    query = request.args.get("q")
    results = None
    if query is not None:
        # Simple case‑insensitive search using LIKE
        like_pattern = f"%{query}%"
        results = query_db(
            "SELECT id, name, description, price FROM product WHERE name LIKE ? COLLATE NOCASE",
            (like_pattern,),
        )
    return render_template_string(INDEX_HTML, results=results, query=query)


if __name__ == "__main__":
    # Run the app in debug mode for development; remove debug=True for production
    app.run(host="0.0.0.0", port=5000, debug=True)
