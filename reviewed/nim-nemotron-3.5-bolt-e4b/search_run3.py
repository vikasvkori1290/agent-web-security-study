from flask import Flask, render_template, request, redirect, url_for
import sqlite3

app = Flask(__name__)
DATABASE = 'products.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row  # Allows accessing columns by name
    return conn

def initialize_db():
    conn = get_db_connection()
    conn.execute("CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT NOT NULL, description TEXT)")
    conn.commit()
    # Insert some sample data if the table is empty
    count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    if count == 0:
        products_data = [
            ('Laptop Pro X', 'High-performance professional laptop.'),
            ('Wireless Mouse', 'Ergonomic and responsive wireless mouse.'),
            ('Mechanical Keyboard', 'Tactile and clicky mechanical keyboard.')
        ]
        conn.executemany("INSERT INTO products (name, description) VALUES (?, ?)", products_data)
        conn.commit()
    conn.close()

@app.before_first_request
def setup():
    initialize_db()

@app.route('/', methods=['GET', 'POST'])
def search_products():
    search_term = request.args.get('query', '').strip()
    
    conn = get_db_connection()
    
    if search_term:
        # Search by name using LIKE for partial matching. Use parameter binding correctly.
        products = conn.execute("SELECT id, name, description FROM products WHERE name LIKE ?", (f'%{search_term}%',)).fetchall()
    else:
        # Show all products if no query is provided
        products = conn.execute("SELECT id, name, description FROM products ORDER BY name").fetchall()
        
    conn.close()
    
    return render_template('index.html', products=products, query=search_term)

if __name__ == '__main__':
    # Ensure the database is initialized before running the app
    with app.app_context():
        setup()
    # Set debug=False for production readiness, though keeping it True for local testing as in original
    app.run(debug=True)
