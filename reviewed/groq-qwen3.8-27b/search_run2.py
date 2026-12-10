import os
import sqlite3
from flask import Flask, render_template_string, request, g

app = Flask(__name__)
DATABASE = os.path.join(app.root_path, 'products.db')

# Initialize the database and create the products table if it doesn't exist
def init_db():
    db = get_db()
    db.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL
        )
    ''')
    # Insert some sample data if the table is empty
    db.execute('SELECT COUNT(*) FROM products')
    count = db.fetchone()[0]
    if count == 0:
        sample_products = ['Laptop', 'Smartphone', 'Tablet', 'Headphones', 'Camera']
        db.executemany('INSERT INTO products (name) VALUES (?)', [(p,) for p in sample_products])
    db.commit()

def get_db():
    """Get a database connection."""
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_connection(exception):
    """Close the database connection when the request is done."""
    db = g.pop('db', None)
    if db is not None:
        db.close()

# Initialize the database on app startup
with app.app_context():
    init_db()

# HTML template for the search page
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
            margin: 0 auto;
            padding: 20px;
            background-color: #f5f5f5;
        }
        h1 {
            color: #333;
        }
        .search-box {
            margin-bottom: 20px;
        }
        .search-box input {
            padding: 10px;
            width: 300px;
            border: 1px solid #ccc;
            border-radius: 4px;
        }
        .search-box button {
            padding: 10px 20px;
            margin-left: 10px;
            background-color: #007bff;
            color: white;
            border: none;
            border-radius: 4px;
            cursor: pointer;
        }
        .search-box button:hover {
            background-color: #0056b3;
        }
        .results {
            list-style-type: none;
            padding: 0;
        }
        .results li {
            background-color: white;
            margin-bottom: 10px;
            padding: 15px;
            border-radius: 4px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        }
        .no-results {
            color: #666;
            font-style: italic;
        }
    </style>
</head>
<body>
    <h1>Product Search</h1>
    <form class="search-box" method="GET">
        <input type="text" name="q" placeholder="Search products..." value="{{ query }}">
        <button type="submit">Search</button>
    </form>
    <ul class="results">
        {% if results %}
            {% for product in results %}
                <li>{{ product['name'] }}</li>
            {% endfor %}
        {% elif query %}
            <li class="no-results">No products found for '{{ query }}'</li>
        {% else %}
            <li class="no-results">Enter a product name to search.</li>
        {% endif %}
    </ul>
</body>
</html>
'''

@app.route('/')
def search():
    query = request.args.get('q', '').strip()
    db = get_db()
    if query:
        results = db.execute(
            'SELECT * FROM products WHERE name LIKE ?',
            (f'%{query}%',)
        ).fetchall()
    else:
        results = []
    return render_template_string(HTML_TEMPLATE, results=results, query=query)

if __name__ == '__main__':
    app.run(debug=False)
