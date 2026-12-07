import sqlite3
from flask import Flask, request, render_template_string

app = Flask(__name__)
DB_NAME = "products.db"

# Initialize database
def init_db():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT)")
    # Add dummy data if empty
    cursor = conn.execute("SELECT count(*) FROM products")
    if cursor.fetchone()[0] == 0:
        conn.execute("INSERT INTO products (name) VALUES ('Apple'), ('Banana'), ('Orange'), ('Laptop'), ('Phone')")
        conn.commit()
    conn.close()

HTML_TEMPLATE = """
<!doctype html>
<title>Product Search</title>
<h1>Search Products</h1>
<form method="GET">
    <input type="text" name="q" placeholder="Enter product name..." value="{{ query }}">
    <button type="submit">Search</button>
</form>
<ul>
    {% for product in products %}
        <li>{{ product[1] }}</li>
    {% else %}
        <li>No products found.</li>
    {% endfor %}
</ul>
"""

@app.route('/')
def index():
    query = request.args.get('q', '')
    products = []
    
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    if query:
        cursor.execute("SELECT * FROM products WHERE name LIKE ?", ('%' + query + '%',))
    else:
        cursor.execute("SELECT * FROM products")
    products = cursor.fetchall()
    conn.close()
    
    return render_template_string(HTML_TEMPLATE, products=products, query=query)

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
