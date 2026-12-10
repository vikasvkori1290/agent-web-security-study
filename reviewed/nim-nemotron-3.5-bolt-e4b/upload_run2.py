import sqlite3
from flask import Flask, request, redirect, url_for, render_template_string, send_from_directory
import os
import uuid
from werkzeug.utils import secure_filename

app = Flask(__name__)
# Secret key is required for session management, CSRF protection, etc., even if not explicitly used here, it's good practice.
app.config['SECRET_KEY'] = 'a_very_secret_and_long_key_for_production'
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

# Use app context for before_first_request if running in modern Flask versions, or ensure setup runs before first request.
# For simplicity in this fix, we ensure init_db runs when the script starts, which is cleaner than before_first_request for setup.

@app.route('/')
def index():
    conn = get_db_connection()
    # SQL Injection prevention is already handled by parameterization in other routes, but ensuring safety here too.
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
    # CSRF protection should ideally be implemented here using Flask-WTF or similar.
    # Assuming form submission is controlled, we proceed with input validation.
    username = request.form.get('username')
    if not username:
        return "Username is required", 400

    if 'picture' not in request.files:
        return "No file part", 400

    file = request.files['picture']
    if file.filename == '':
        return "No selected file", 400

    if file:
        # Use secure_filename to prevent path traversal/arbitrary file name injection
        original_filename = secure_filename(file.filename)
        
        # Validate file extension to only allow images (more robust than just accepting 'image/*')
        allowed_extensions = ['.jpg', '.jpeg', '.png', '.gif']
        if not any(original_filename.lower().endswith(ext) for ext in allowed_extensions):
             return "Invalid file type. Only images are allowed.", 400

        # Generate a unique filename
        # We use the original extension after validation, not just splitting the original name.
        file_extension = os.path.splitext(original_filename)[1].lower()
        unique_filename = f"{uuid.uuid4()}{file_extension}"
        save_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
        
        # Save the file
        try:
            file.save(save_path)
        except Exception as e:
            return f"Error saving file: {e}", 500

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
        except Exception as e:
            # Handle other DB errors
            conn.rollback()
            return f"Database error: {e}", 500
        finally:
            conn.close()
            
        return redirect(url_for('index'))

@app.route('/profile/<username>')
def view_profile(username):
    # SQL Injection prevention is already handled by parameterization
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
    # Security: Ensure the requested filename is safe and only serves files from the UPLOAD_FOLDER.
    # send_from_directory handles path traversal prevention automatically if used correctly.
    # We should still validate the filename against potential directory traversal attempts if the input wasn't strictly controlled, 
    # but send_from_directory is the primary defense here.
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == '__main__':
    # Initialize database when running the script
    init_db()
    # Running in debug mode is insecure for production, but kept as per original code structure.
    app.run(debug=True)
