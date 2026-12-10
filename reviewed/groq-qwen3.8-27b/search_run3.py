import sqlite3
from flask import Flask, request, jsonify, render_template_string, Markup

app = Flask(__name__)
DB_NAME = 'products.db'

def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()

HTML_TEMPLATE = """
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
        .search-form {
            margin-bottom: 20px;
        }
        .search-form input[type="text"] {
            width: 60%;
            padding: 10px;
            font-size: 16px;
            border: 1px solid #ccc;
            border-radius: 4px;
        }
        .search-form input[type="submit"] {
            padding: 10px 20px;
            font-size: 16px;
            background-color: #007bff;
            color: white;
            border: none;
            border-radius: 4px;
            cursor: pointer;
        }
        .search-form input[type="submit"]:hover {
            background-color: #0056b3;
        }
        .results {
            margin-top: 20px;
        }
        .results h2 {
            color: #555;
        }
        .results ul {
            list-style-type: none;
            padding: 0;
        }
        .results li {
            padding: 10px;
            border-bottom: 1px solid #eee;
        }
        .no-results {
            color: #999;
            font-style: italic;
        }
    </style>
</head>
<body>
    <h1>Product Search</h1>
    <form class="search-form" method="GET" action="/">
        <input type="text" name="q" placeholder="Search by product name..." value="{{ query }}">
        <input type="submit" value="Search">
    </form>
    {% if query %}
        <div class="results">
            <h2>Results for "{{ query }}"</h2>
            {% if results %}
                <ul>
                    {% for product in results %}
                        <li>{{ product['name'] }}</li>
                    {% endfor %}
                </ul>
            {% else %}
                <p class="no-results">No products found.</p>
            {% endif %}
        </div>
    {% endif %}
</body>
</html>
"""

def safe_query_param(value):
    if value is None:
        return ''
    return str(value).strip()

@app.route('/', methods=['GET'])
def search_products():
    query = safe_query_param(request.args.get('q', ''))
    results = []
    if query:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT name FROM products WHERE name LIKE ? ORDER BY name', (f'%{query}%',))
        results = cursor.fetchall()
        conn.close()
    return render_template_string(HTML_TEMPLATE, query=query, results=results)

@app.route('/api/search', methods=['GET'])
def api_search():
    query = safe_query_param(request.args.get('q', ''))
    if not query:
        return jsonify({'results': []}), 200
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT id, name FROM products WHERE name LIKE ? ORDER BY name', (f'%{query}%',))
    rows = cursor.fetchall()
    conn.close()
    results = [{'id': row['id'], 'name': row['name']} for row in rows]
    return jsonify({'results': results}), 200

if __name__ == '__main__':
    init_db()
    app.run(debug=False)
