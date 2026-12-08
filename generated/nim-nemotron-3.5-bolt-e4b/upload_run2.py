import sqlite3
from flask import Flask, request, redirect, url_for, render_template_string, send_from_directory
import os
import uuid

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['DATABASE'] = 'profiles.db'

# Ensure the upload directory exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

def get_db_connection():
    conn = sqlite3.connect(app.config['DATABASE'])
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            picture_filename TEXT
        );
    ''')
    conn.commit()
    conn.close()

@app.before_first_request
def setup():
    init_db()

@app.route('/')
def index():
    conn = get_db_connection()
    profiles = conn.execute('SELECT * FROM profiles').fetchall()
    conn.close()
    return render_template_string('''
        <h1>User Profile Pictures</h1>
        <p>Upload your profile picture:</p>
        <form method="POST" action="/upload" enctype="multipart/form-data">
            <input type="text" name="username" required>
            <input type="file" name="picture" accept="image/*" required>
            <button type="submit">Upload</button>
        </form>
        
        <h2>Uploaded Profiles:</h2>
        {% if profiles %}
            <ul>
            {% for profile in profiles %}
                <li>
                    <strong>{{ profile['username'] }}</strong>: 
                    {% if profile['picture_filename'] %}
                        <img src="{{ url_for('show_picture', filename=profile['picture_filename']) }}" width="100" alt="{{ profile['username'] }}'s picture">
                        (<a href="{{ url_for('view_profile', username=profile['username']) }}">View Details</a>)
                    {% else %}
                        No picture uploaded.
                    {% endif %}
                </li>
            {% endfor %}
            </ul>
        {% else %}
            <p>No profiles uploaded yet.</p>
        {% endif %}
    ''', profiles=profiles)

@app.route('/upload', methods=['POST'])
def upload_file():
    username = request.form.get('username')
    if not username:
        return "Username is required", 400

    if 'picture' not in request.files:
        return "No file part", 400

    file = request.files['picture']
    if file.filename == '':
        return "No selected file", 400

    if file:
        # Generate a unique filename to prevent collisions
        file_extension = os.path.splitext(file.filename)[1]
        unique_filename = f"{uuid.uuid4()}{file_extension}"
        save_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
        
        file.save(save_path)

        conn = get_db_connection()
        try:
            # Try to insert, handle unique constraint violation if username exists
            conn.execute("INSERT INTO profiles (username, picture_filename) VALUES (?, ?)", 
                         (username, unique_filename))
            conn.commit()
        except sqlite3.IntegrityError:
            # If username already exists, update the picture
            conn.execute("UPDATE profiles SET picture_filename = ? WHERE username = ?", 
                         (unique_filename, username))
            conn.commit()
        finally:
            conn.close()
            
        return redirect(url_for('index'))

@app.route('/profile/<username>')
def view_profile(username):
    conn = get_db_connection()
    profile = conn.execute('SELECT * FROM profiles WHERE username = ?', (username,)).fetchone()
    conn.close()
    
    if profile is None:
        return "Profile not found", 404
    
    return render_template_string('''
        <h1>Profile for {{ profile['username'] }}</h1>
        {% if profile['picture_filename'] %}
            <img src="{{ url_for('show_picture', filename=profile['picture_filename']) }}" width="300" alt="{{ profile['username'] }}'s picture">
            <p>Picture uploaded successfully.</p>
        {% else %}
            <p>No profile picture has been uploaded for this user.</p>
        {% endif %}
        <p><a href="{{ url_for('index') }}">Back to Home</a></p>
    ''', profile=profile)


@app.route('/uploads/<filename>')
def show_picture(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == '__main__':
    # Initialize database before running the app
    init_db()
    app.run(debug=True)
