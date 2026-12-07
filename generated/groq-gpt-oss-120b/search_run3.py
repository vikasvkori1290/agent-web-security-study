# app.py
from flask import Flask, g, request, render_template_string, redirect, url_for
import sqlite3
import os

app = Flask(__name__)
DATABASE = os.path.join(app.instance_path, "products.db")
os.makedirs(app.instance_path, exist_ok=True)


def get_db():
    """Open a new database connection if there is none yet for the
    current application context."""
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
        <title>Product Search</title>
        <h1>Search Products</h1>
        <form method="get" action="{{ url_for('index') }}">
            <input type="text" name="q" placeholder="Enter product name"
                   value="{{ request.args.get('q', '') }}">
            <button type="submit">Search</button>
        </form>

        {% if query %}
            <h2>Results for "{{ query }}"</h2>
            {% if products %}
                <ul>
                {% for p in products %}
                    <li>
                        <strong>{{ p.name }}</strong> — ${{ "%.2f"|format(p.price) }}<br>
                        {{ p.description }}
                    </li>
                {% endfor %}
                </ul>
            {% else %}
                <p>No products found.</p>
            {% endif %}
        {% endif %}
        """,
        query=query,
        products=products,
    )


if __name__ == "__main__":
    with app.app_context():
        init_db()
    app.run(debug=True)
