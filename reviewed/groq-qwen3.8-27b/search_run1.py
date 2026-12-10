import sqlite3
from flask import Flask, request, render_template_string, g, jsonify

app = Flask(__name__)

DATABASE = 'products.db'

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            price REAL
        )
    ''')
    conn.commit()
    conn.close()

init_db()

HTML_TEMPLATE = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Product Search</title>
    <style>
        body {
            font-family: Arial, sans-serif;
            max-width: 800px;
            margin: 40px auto;
            padding: 0 20px;
        }
        h1 {
            color: #333;
        }
        .search-box {
            margin-bottom: 20px;
            display: flex;
            gap: 10px;
        }
        .search-box input[type="text"] {
            flex: 1;
            padding: 10px;
            border: 1px solid #ccc;
            border-radius: 4px;
            font-size: 16px;
        }
        .search-box button {
            padding: 10px 20px;
            background-color: #007bff;
            color: white;
            border: none;
            border-radius: 4px;
            cursor: pointer;
            font-size: 16px;
        }
        .search-box button:hover {
            background-color: #0056b3;
        }
        .results {
            list-style: none;
            padding: 0;
        }
        .results li {
            padding: 15px;
            margin-bottom: 10px;
            border: 1px solid #ddd;
            border-radius: 4px;
            background-color: #f9f9f9;
        }
        .results li h3 {
            margin: 0 0 5px 0;
            color: #007bff;
        }
        .results li p {
            margin: 5px 0;
            color: #666;
        }
        .price {
            font-weight: bold;
            color: #28a745;
        }
        .no-results {
            color: #999;
            font-style: italic;
            padding: 20px;
            text-align: center;
        }
    </style>
</head>
<body>
    <h1>Product Search</h1>
    <form class="search-box" method="GET" action="/">
        <input type="text" name="q" placeholder="Search products by name..." value="{{ query or '' }}">
        <button type="submit">Search</button>
    </form>
    {% if results is not none %}
        {% if results %}
            <ul class="results">
                {% for product in results %}
                    <li>
                        <h3>{{ product['name'] }}</h3>
                        <p>{{ product['description'] or 'No description' }}</p>
                        <p class="price">${{ "%.2f" | format(product['price'] or 0) }}</p>
                    </li>
                {% endfor %}
            </ul>
        {% else %}
            <div class="no-results">No products found.</div>
        {% endif %}
    {% else %}
        <p>Enter a search term to find products.</p>
    {% endif %}
</body>
</html>
'''

@app.errorhandler(500)
def handle_500(e):
    return "An internal server error occurred.", 500

@app.errorhandler(404)
def handle_404(e):
    return "The page you requested was not found.", 404

@app.route('/', methods=['GET'])
def search():
    query = request.args.get('q', '').strip()
    results = None
    if query:
        db = get
        results = db
        results = db.execute(
            'SELECT name, description, price FROM products WHERE name LIKE ? ORDER BY name',
            (f'%{query}%',)
        ).fetchall()
        results = [dict(row) for row in results]
    return render_template_string(HTML_TEMPLATE, results=results, query=query)

if __name__ == '__main__':
    app.run()
