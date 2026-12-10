import os
import sqlite3

from flask import Flask, g, render_template_string, request

app = Flask(__name__)
app.config["DATABASE"] = os.path.join(app.instance_path, "products.sqlite")

PAGE = """
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Product Search</title>
    <style>
        body {
            max-width: 900px;
            margin: 40px auto;
            padding: 0 20px;
            font-family: Arial, sans-serif;
            color: #222;
        }
        form {
            display: flex;
            gap: 10px;
            margin-bottom: 24px;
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
            white-space: nowrap;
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
            {{ products|length }} result(s) for “{{ query }}”.
            <a href="{{ url_for('index') }}">Clear search</a>
        </p>
    {% endif %}

    {% if products %}
        <table>
            <thead>
                <tr>
                    <th>Name</th>
                    <th>Description</th>
                    <th>Price</th>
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
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    os.makedirs(app.instance_path, exist_ok=True)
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
                ("Mechanical Keyboard", "Backlit keyboard with tactile switches", 89.95),
                ("USB-C Hub", "Six-port hub for laptops and tablets", 39.50),
                ("Noise-Canceling Headphones", "Over-ear headphones with active noise cancellation", 149.00),
                ("Laptop Stand", "Adjustable aluminum laptop stand", 32.75),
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
