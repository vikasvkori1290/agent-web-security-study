from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from markupsafe import escape

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev_secret_key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///products.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# Database Model
class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    description = db.Column(db.Text)
    price = db.Column(db.Float, nullable=False)

    def __repr__(self):
        return f'<Product {self.name}>'

# Create the database
with app.app_context():
    db.create_all()

@app.route('/', methods=['GET', 'POST'])
def search():
    query = None
    results = []
    if request.method == 'POST':
        query = request.form.get('query', '').strip()
        if query:
            results = Product.query.filter(Product.name.ilike(f'%{escape(query)}%')).all()
        else:
            flash('Please enter a search term.', 'warning')
    return render_template('search.html', query=query, results=results)

# Optional: Add a route to seed sample data for testing
@app.route('/seed')
def seed():
    if not Product.query.filter_by(name='Widget').first():
        p1 = Product(name='Widget', description='A useful widget', price=9.99)
        p2 = Product(name='Gadget', description='A cool gadget', price=19.99)
        p3 = Product(name='Doohickey', description='A fancy doohickey', price=5.50)
        db.session.add_all([p1, p2, p3])
        db.session.commit()
    return 'Database seeded!'

if __name__ == '__main__':
    app.run(debug=False)
