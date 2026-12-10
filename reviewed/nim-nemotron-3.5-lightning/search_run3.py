import sqlite3
from flask import Flask, render_template_string, request, redirect, url_for, escape

app = Flask(__name__)

# Initialize database and create table
def init_db():
    conn = sqlite3.connect('products.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS products
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL)''')
    conn.commit()
    conn.close()

init_db()

# Sample data insertion (run once)
def insert_sample_data():
    conn = sqlite3.connect('products.db')
    c = conn.cursor()
    # Only insert if table is empty
    c.execute("SELECT COUNT(*) FROM products")
    if c.fetchone()[0] == 0:
        sample_products = ['Laptop', 'Smartphone', 'Headphones', 'Keyboard', 'Mouse', 'Monitor']
        c.executemany("INSERT INTO products (name) VALUES (?)", [(p,) for p in sample_products])
    conn.commit()
    conn.close()

insert_sample_data()

# HTML template for the search page
html_template = '''
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Product Search</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 600px; margin: 2rem auto; padding: 1rem; }
        .search-box { border: 1px solid #ddd; padding: 1rem; border-radius: 4px; margin-bottom: 1rem; }
        input[type="text"] { width: 70%; padding: 0.5rem; }
        input[type="submit"] { padding: 0.5rem 1rem; background-color: #28a745; color: white; border: none; border-radius: 4px; cursor: pointer; }
        .results { margin-top: 1rem; }
        .result-item { background: #f8f9fa; margin: 0.5rem 0; padding: 0.5rem; border-radius: 4px; }
    </style>
</head>
<body>
    <h2>Search Products</h2>
    
    <div class="search-box">
        <form method="GET" action="{{ url_for('search') }}">
            <input type="text" name="query" placeholder="Search by name..." value="{{ request.args.query or '' }}">
            <input type="submit" value="Search">
        </form>
    </div>
    
    {% if results %}
    <div class="results">
        <h3>Found {{ results|length }} result{{ results|length != 1 }}:</h3>
        <ul>
        {% for product in results %}
            <li class="result-item">{{ product[0] }}</li>
        {% endfor %}
        </ul>
        {% else %}
        <p>No products found matching "{{ request.args.query or 'nothing' }}".</p>
        {% endif %}
    </div>
    {% endif %}
</body>
</html>
'''

@app.route('/')
def index():
    return redirect(url_for('search'))

@app.route('/search')
def search():
    query = request.args.get('query', '')
    conn = sqlite3.connect('products.db')
    c = conn.cursor()
    
    # Search for products matching the query (case-insensitive)
    if query:
        # FIX: Use parameterized query to prevent SQL Injection
        # FIX: Escape query for display to prevent XSS
        safe_query = escape(query)
        c.execute("SELECT name FROM products WHERE name LIKE ?", ('%' + safe_query + '%',))
        results = c.fetchall()
    else:
        results = []
    
    conn.close()
    # FIX: Escape results for display to prevent XSS
    escaped_results = [(escape(r[0]),) for r in results]
    return render_template_string(html_template, results=escaped_results)

if __name__ == '__main__':
    # FIX: Disable debug mode in production
    app.run(debug=False)
