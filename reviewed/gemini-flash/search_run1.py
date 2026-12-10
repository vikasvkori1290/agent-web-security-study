import sqlite3
import secrets
from flask import Flask, render_template_string, request, g

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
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
    with app.app_context():
        db = get_db()
        db.execute('CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT)')
        if not db.execute('SELECT * FROM products').fetchone():
            db.execute("INSERT INTO products (name) VALUES ('Apple'), ('Banana'), ('Orange'), ('Laptop'), ('Phone')")
            db.commit()

HTML_TEMPLATE = '''
<!DOCTYPE html>
<html>
<body>
    <h1>Product Search</h1>
    <form method="GET" action="/">
        <input type="text" name="q" placeholder="Search products..." value="{{ query }}">
        <button type="submit">Search</button>
    </form>
    <ul>
        {% for product in products %}
            <li>{{ product.name }}</li>
        {% else %}
            <li>No products found.</li>
        {% endfor %}
    </ul>
</body>
</html>
'''

@app.route('/')
def index():
    query = request.args.get('q', '')
    products = []
    if query:
        cur = get_db().execute("SELECT name FROM products WHERE name LIKE ?", ('%' + query + '%',))
        products = cur.fetchall()
    return render_template_string(HTML_TEMPLATE, products=products, query=query)

if __name__ == '__main__':
    init_db()
    app.run(debug=False)
