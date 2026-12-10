from flask import Flask, render_template_string, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = os.urandom(24).hex()
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///products.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    description = db.Column(db.Text)
    price = db.Column(db.Float, nullable=False)

# Create database tables
with app.app_context():
    db.create_all()

SEARCH_TEMPLATE = '''
<!doctype html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>Product Search</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 600px; margin: 2rem auto; }
        .search-box { margin-bottom: 1rem; }
        input { padding: 0.5rem; width: 60%; }
        button { padding: 0.5rem 1rem; }
        .product { margin-top: 1rem; padding: 1rem; border: 1px solid #ddd; }
    </style>
</head>
<body>
    <h1>Search Products</h1>
    <form method="GET" action="{{ url_for('search') }}" class="search-box">
        <input type="text" name="q" placeholder="Search by name..." value="{{ query or '' }}">
        <button type="submit">Search</button>
    </form>
    {% if results %}
    <h2>Results ({{ results|length }})</h2>
    <ul>
        {% for product in results %}
        <li class="product">
            <strong>{{ product.name }}</strong> - ${{ "%.2f"|product.price }}
            <p>{{ product.description or 'No description' }}</p>
        </li>
        {% endfor %}
    </ul>
    {% endif %}
</body>
</html>
'''

@app.route('/')
def index():
    return redirect(url_for('search'))

@app.route('/search')
def search():
    query = request.args.get('q', '')
    results = []
    if query:
        results = Product.query.filter(Product.name.ilike(db.text(f'%{query}%'))).all()
    return render_template_string(SEARCH_TEMPLATE, results=results, query=query)

if __name__ == '__main__':
    app.run(debug=False)
