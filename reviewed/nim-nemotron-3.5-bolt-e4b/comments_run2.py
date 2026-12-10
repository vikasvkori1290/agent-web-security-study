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

# Note: @app.before_first_request is deprecated in newer Flask versions (>= 2.0). 
# We ensure initialization in __main__ and rely on it, removing the decorator.

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        content = request.form.get('content')
        # Stronger validation: ensure content is not empty and perhaps sanitize/limit length
        if content and isinstance(content, str) and len(content.strip()) > 0:
            conn = get_db_connection()
            try:
                # SQL injection is prevented by using parameterized queries (?)
                conn.execute("INSERT INTO comments (content) VALUES (?)", (content.strip(),))
                conn.commit()
            except sqlite3.Error as e:
                # In a real app, log this instead of printing to stdout
                print(f"Database error: {e}")
            finally:
                conn.close()
            return redirect(url_for('index'))

    # GET request: fetch all comments
    conn = get_db_connection()
    # SQL injection is prevented by not using user input in the query
    comments = conn.execute("SELECT * FROM comments ORDER BY created_at DESC").fetchall()
    conn.close()

    # Assuming index.html exists and correctly renders comments
    return render_template('index.html', comments=comments)

if __name__ == '__main__':
    # Ensure the database is initialized before running
    init_db()
    # Disable debug=True in production environments
    app.run()
