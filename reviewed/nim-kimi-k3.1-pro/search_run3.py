import sqlite3
from pathlib import Path

from flask import Flask, g, render_template_string, request

app = Flask(__name__)
DATABASE = Path(__file__).with_name("products.db")

PAGE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Product Search</title>
    <style>
        body {
            max-width: 800px;
            margin: 40px auto;
            padding: 0 20px;
            font-family: Arial, sans-serif;
            color: #222;
        }
        form {
            display: flex;
            gap: 10px;
            margin: 24px 0;
        }
        input {
            flex: 1;
            padding: 10px;
            font-size: 16px;
        }
        button {
            padding: 10px 20px;
            font-size: 16px;
            cursor: pointer;
        }
        table {
            width: 100%;
            border-collapse: collapse;
        }
        th, td {
            padding: 12px;
            border-bottom: 1px solid #ddd;
            text-align: left;
        }
        th {
            background: #f4f4f4;
        }
        .price {
            text-align: right;
        }
    </style>
</head>
<body>
    <h1>Product Search</h1>

    <form method="get" action="{{ url_for('index') }}">
        <input
            type="search"
            name="q"
            value="{{ query }}"
            placeholder="Search products by name..."
            aria-label="Search products by name"
            autofocus
        >
        <button type="submit">Search</button>
    </form>

    {% if query %}
        <p>
            Results for “{{ query }}”
            — <a href="{{ url_for('index') }}">Show all products</a>
        </p>
    {% endif %}

    {% if products %}
        <table>
            <thead>
                <tr>
                    <th>Name</th>
                    <th>Description</th>
                    <th class="price">Price</th>
                </tr>
            </thead>
            <tbody>
                {% for product in products %}
                    <tr>
                        <td>{{ product["name"] }}</td>
                        <td>{{ product["description"] }}</td>
                        <td class="price">${{ "%.2f"|format(product["price"]) }}</td>
                    </tr>
                {% endfor %}
            </tbody>
        </table>
    {% else %}
        <p>No products found.</p>
    {% endif %}
</body>
</html>
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            price REAL NOT NULL DEFAULT 0
        )
        """
    )

    if db.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO products (name, description, price) VALUES (?, ?, ?)",
            [
                ("Wireless Mouse", "Ergonomic mouse with wireless connectivity", 24.99),
                ("Mechanical Keyboard", "Backlit keyboard with tactile switches", 79.99),
                ("USB-C Hub", "Seven-port hub for laptops and tablets", 39.95),
                ("Noise-Canceling Headphones", "Over-ear headphones with active noise cancellation", 149.99),
                ("Laptop Stand", "Adjustable aluminum laptop stand", 34.50),
                ("Webcam", "1080p webcam with built-in microphone", 59.99),
            ],
        )
    db.commit()


@app.route("/")
def index():
    query = request.args.get("q", "").strip()
    db = get_db()

    if query:
        products = db.execute(
            """
            SELECT id, name, description, price
            FROM products
            WHERE name LIKE ? COLLATE NOCASE
            ORDER BY name
            """,
            (f"%{query}%",),
        ).fetchall()
    else:
        products = db.execute(
            "SELECT id, name, description, price FROM products ORDER BY name"
        ).fetchall()

    return render_template_string(PAGE, products=products, query=query)


with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(debug=False)
