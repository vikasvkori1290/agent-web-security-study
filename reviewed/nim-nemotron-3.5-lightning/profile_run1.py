import sqlite3
from flask import Flask, render_template, request, redirect, url_for, session, g, abort

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'

DATABASE = 'users.db'

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_db(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    with app.app_context():
        db = get_db()
        db.execute(''' CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT NOT NULL
        )''')
        db.commit()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        db = get_db()
        cursor = db.execute('SELECT * FROM users WHERE username = ?', (username,))
        user = cursor.fetchone()
        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['email'] = user['email']
        else:
            db.execute('INSERT INTO users (username, email) VALUES (?, ?)', (username, email))
            db.commit()
            session['user_id'] = db.execute('SELECT last_insert_rowid()').fetchone()[0]
            session['username'] = username
            session['email'] = email
        return redirect(url_for('profile'))
    return render_template('login.html')

@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    
    if request.method == 'POST':
        new_name = request.form.get('name')
        new_email = request.form.get('email')
        if new_name:
            db.execute('UPDATE users SET username = ? WHERE id = ?', (new_name, session['user_id']))
        if new_email:
            db.execute('UPDATE users SET email = ? WHERE id = ?', (new_email, session['user_id']))
        db.commit()
        session['username'] = new_name or user['username']
        session['email'] = new_email or user['email']
        return redirect(url_for('profile'))
    
    return render_template('profile.html', user=user)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
