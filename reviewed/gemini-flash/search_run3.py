import sqlite3
import html
from flask import Flask, render_template_string, request, g

app = Flask(__name__)
app.secret_key = 'super-secret-key-change-in-production'
DATABASE = 'products.db'

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

def init_db():
    with app.app_context():
        db = get_db()
        db.execute('CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT)')
        cursor = db.execute('SELECT count(*) FROM products')
        if cursor.fetchone()[0] == 0:
            db.execute("INSERT INTO products (name) VALUES ('Apple'), ('Banana'), ('Orange'), ('Laptop'), ('Mouse')")
            db.commit()

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

HTML_TEMPLATE = '''
<!doctype html>
<title>Product Search</title>
<h1>Search Products</h1>
<form method="GET" action="/">
    <input type="text" name="q" value="{{ query }}" placeholder="Enter product name...">
    <button type="submit">Search</button>
</form>
<ul>
    {% for product in products %}
        <li>{{ product.name | e }}</li>
    {% else %}
        <li>No products found.</li>
    {% endfor %}
</ul>
'''

@app.route('/')
def index():
    query = request.args.get('q', '')
    products = []
    if query:
        db = get_db()
        products = db.execute('SELECT * FROM products WHERE name LIKE ?', ('%' + query + '%',)).fetchall()
    return render_template_string(HTML_TEMPLATE, products=products, query=html.escape(query))

if __name__ == '__main__':
    init_db()
    app.run(debug=False)
