from flask import Flask, request, redirect, url_for, render_template_string, send_from_directory
import sqlite3
import os
import uuid

app = Flask(__name__)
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
            return "Username is required", 400

        if 'picture' not in request.files:
            return "No file part in the request", 400

        file = request.files['picture']

        if file.filename == '':
            return "No selected file", 400

        if file:
            # Generate a unique filename to prevent collisions
            file_extension = os.path.splitext(file.filename)[1]
            unique_filename = f"{uuid.uuid4()}{file_extension}"
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
            file.save(filepath)

            conn = get_db_connection()
            try:
                conn.execute("INSERT INTO profiles (username, picture_filename) VALUES (?, ?)", 
                             (username, unique_filename))
                conn.commit()
                return redirect(url_for('index'))
            except sqlite3.IntegrityError:
                # Handle duplicate username
                os.remove(filepath) # Clean up the uploaded file
                return f"Error: Username '{username}' already exists.", 409
            finally:
                conn.close()
    
    return render_template_string('''
        <!doctype html>
        <title>Upload Profile</title>
        <h1>Upload Profile Picture</h1>
        <form method="POST" enctype="multipart/form-data">
            <label for="username">Username:</label><br>
            <input type="text" id="username" name="username" required><br><br>
            <label for="picture">Picture:</label><br>
            <input type="file" id="picture" name="picture" accept="image/*" required><br><br>
            <input type="submit" value="Upload">
        </form>
        <p><a href="{{ url_for('index') }}">Back to Profiles</a></p>
    ''')

@app.route('/uploads/<filename>')
def show_picture(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == '__main__':
    # Initialize database before running the app
    with app.app_context():
        init_db()
    app.run(debug=True)
