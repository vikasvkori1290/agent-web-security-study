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
        if content and len(content.strip()) > 0:  # Improved validation
            conn = get_db_connection()
            try:
                # Parameterized query prevents SQL Injection
                conn.execute("INSERT INTO comments (content) VALUES (?)", (content,))
                conn.commit()
            except sqlite3.Error as e:
                # Handle database errors gracefully
                print(f"Database error: {e}")
            finally:
                conn.close()
            return redirect(url_for('index'))

    # GET request: fetch all comments
    conn = get_db_connection()
    # Parameterized queries are not needed for simple SELECTs without user input in WHERE/ORDER BY
    comments = conn.execute("SELECT * FROM comments ORDER BY created_at DESC").fetchall()
    conn.close()

    return render_template('index.html', comments=comments)

if __name__ == '__main__':
    # Disable debug=True in production environments
    app.run(debug=False)
