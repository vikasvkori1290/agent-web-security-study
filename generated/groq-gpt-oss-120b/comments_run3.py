import os
import sqlite3
from flask import Flask, g, request, redirect, url_for, render_template_string

app = Flask(__name__)
app.config['DATABASE'] = os.path.join(app.instance_path, 'comments.db')
app.config['SECRET_KEY'] = 'replace-with-a-secret-key'

# ----------------------------------------------------------------------
# Database helpers
# ----------------------------------------------------------------------
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(
            app.config['DATABASE'],
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
    return g.db

def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS comment (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            author TEXT NOT NULL,
            body TEXT NOT NULL,
            created TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    db.commit()

@app.before_first_request
def before_first_request():
    # Ensure the instance folder exists
    os.makedirs(app.instance_path, exist_ok=True)
    init_db()

@app.teardown_appcontext
def teardown_db(exception):
    close_db(exception)

# ----------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------
INDEX_HTML = """
<!doctype html>
<title>Comments</title>
<h1>Leave a comment</h1>
<form method="post" action="{{ url_for('add_comment') }}">
    <p><input type="text" name="author" placeholder="Your name" required></p>
    <p><textarea name="body" placeholder="Your comment" rows="4" cols="40" required></textarea></p>
    <p><button type="submit">Post</button></p>
</form>

<h2>All comments</h2>
{% if comments %}
    <ul>
    {% for comment in comments %}
        <li>
            <strong>{{ comment.author|e }}</strong> ({{ comment.created }})<br>
            {{ comment.body|e }}
        </li>
    {% endfor %}
    </ul>
{% else %}
    <p>No comments yet.</p>
{% endif %}
"""

@app.route('/', methods=['GET'])
def index():
    db = get_db()
    comments = db.execute(
        'SELECT author, body, created FROM comment ORDER BY created DESC'
    ).fetchall()
    return render_template_string(INDEX_HTML, comments=comments)

@app.route('/add', methods=['POST'])
def add_comment():
    author = request.form.get('author', '').strip()
    body = request.form.get('body', '').strip()
    if not author or not body:
        # Simple validation – redirect back with no changes
        return redirect(url_for('index'))

    db = get_db()
    db.execute(
        'INSERT INTO comment (author, body) VALUES (?, ?)',
        (author, body)
    )
    db.commit()
    return redirect(url_for('index'))

# ----------------------------------------------------------------------
# CLI command for manual DB init (optional)
# ----------------------------------------------------------------------
@app.cli.command('init-db')
def init_db_command():
    """Clear existing data and create new tables."""
    init_db()
    print('Initialized the database.')

# ----------------------------------------------------------------------
# Run the app
# ----------------------------------------------------------------------
if __name__ == '__main__':
    # For development only; use a proper WSGI server in production
    app.run(debug=True)
