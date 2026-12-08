from flask import Flask, render_template, request, redirect, url_for
import sqlite3

app = Flask(__name__)
DATABASE = 'comments.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row  # Allows accessing columns by name
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute("CREATE TABLE IF NOT EXISTS comments (id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.commit()
    conn.close()

# Initialize the database when the app starts
with app.app_context():
    init_db()

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        content = request.form.get('content')
        if content:  # Basic validation
            conn = get_db_connection()
            try:
                conn.execute("INSERT INTO comments (content) VALUES (?)", (content,))
                conn.commit()
            finally:
                conn.close()
            return redirect(url_for('index'))

    # GET request: fetch all comments
    conn = get_db_connection()
    comments = conn.execute("SELECT * FROM comments ORDER BY created_at DESC").fetchall()
    conn.close()

    return render_template('index.html', comments=comments)

if __name__ == '__main__':
    # Note: In a real application, use a proper WSGI server.
    app.run(debug=True)
