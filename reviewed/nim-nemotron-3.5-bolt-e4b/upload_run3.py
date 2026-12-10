from flask import Flask, request, redirect, url_for, render_template_string, send_from_directory
import sqlite3
import os
import uuid
from werkzeug.utils import secure_filename

app = Flask(__name__)
# Secret key is required for session management, although not strictly used here, it's good practice
app.config['SECRET_KEY'] = 'a_very_secret_key_replace_this'
app.config['UPLOAD_FOLDER'] = 'uploads'
DATABASE = 'profiles.db'

# Ensure the upload directory exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            picture_filename TEXT NOT NULL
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
    profiles = conn.execute('SELECT id, username, picture_filename FROM profiles').fetchall()
    conn.close()
    return render_template_string('''
        <!doctype html>
        <title>User Profiles</title>
        <h1>Available Profiles</h1>
        {% for profile in profiles %}
            <div>
                <h2>{{ profile['username'] }}</h2>
                <img src="{{ url_for('show_picture', filename=profile['picture_filename']) }}" alt="{{ profile['username'] }}'s picture" style="max-width: 200px;">
            </div>
            <hr>
        {% else %}
            <p>No profiles uploaded yet. <a href="{{ url_for('upload_profile') }}">Upload your profile picture</a></p>
        {% endfor %}
        <p><a href="{{ url_for('upload_profile') }}">Upload New Profile</a></p>
    ''')

@app.route('/upload', methods=['GET', 'POST'])
def upload_profile():
    if request.method == 'POST':
        username = request.form.get('username')
        if not username:
            return
