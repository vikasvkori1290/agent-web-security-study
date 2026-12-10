from flask import Flask, render_template, request, redirect, url_for
import sqlite3

app = Flask(__name__)
DATABASE = 'products.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row  # Allows accessing columns by name
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute("CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, name TEXT NOT NULL, description TEXT)")
    conn.commit()
    conn.close()

# Initialize the database and insert some sample data if it's empty
with app.app_context():
    init_db()
    conn = get_db_connection()
    # Check if data exists to avoid duplication on every startup
    count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    if count == 0:
        conn.execute("INSERT INTO products (name, description) VALUES ('Laptop Pro', 'High performance laptop')")
        conn.execute("INSERT INTO products (name, description) VALUES ('Mechanical Keyboard', 'Tactile and clicky keyboard')")
        conn.execute("INSERT INTO products (name, description) VALUES ('Wireless Mouse', 'Ergonomic wireless mouse')")
        conn.commit()
    conn.close()

@app.route('/', methods=['GET', 'POST'])
def search_products():
    query = request.args.get('search', '').strip()
    conn = get_db_connection()
    
    if query:
        # Search by name using LIKE for partial matching. Parameterized query prevents SQL Injection.
        products = conn.execute("SELECT * FROM products WHERE name LIKE ?", ('%' + query + '%',)).fetchall()
    else:
        # If no query, show all products
        products = conn.execute("SELECT * FROM products ORDER BY name").fetchall()
        
    conn.close()
    
    # Assuming index.html exists in a 'templates' folder
    return render_template('index.html', products=products, search_term=query)

if __name__ == '__main__':
    # Running in debug mode is insecure for production. Use a proper WSGI server in production.
    app.run(debug=False) # Changed debug=True to debug=False for basic security improvement
