from flask import Flask, request, redirect, url_for, render_template, send_from_directory, flash
import sqlite3
import os
import uuid

app = Flask(__name__)
app.secret_key = 'a_very_secret_key_for_flashing_messages'  # Required for flash messages

# Configuration
DATABASE = 'profiles.db'
UPLOAD_FOLDER = 'profile_pictures'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Ensure the upload directory exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def get_db_connection():
    """Establishes and returns a connection to the SQLite database."""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row  # Allows accessing columns by name
    return conn

def init_db():
    """Initializes the database table if it doesn't exist."""
    conn = get_db_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT UNIQUE NOT NULL,
            picture_filename TEXT NOT NULL
        );
    ''')
    conn.commit()
    conn.close()

# Initialize the database when the app starts
with app.app_context():
    init_db()

def allowed_file(filename):
    """Checks if the file extension is allowed."""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/')
def index():
    """Displays the upload form and a list of existing profiles."""
    conn = get_db_connection()
    profiles = conn.execute('SELECT id, user_id, picture_filename FROM profiles').fetchall()
    conn.close()
    return render_template('index.html', profiles=profiles)

@app.route('/upload', methods=['POST'])
def upload_file():
    """Handles the file upload."""
    if 'profile_picture' not in request.files:
        flash('No file part in the request.')
        return redirect(url_for('index'))

    file = request.files['profile_picture']
    user_id = request.form.get('user_id')

    if file.filename == '' or not user_id:
        flash('No selected file or User ID provided.')
        return redirect(url_for('index'))

    if file and allowed_file(file.filename):
        # Generate a unique filename to prevent collisions
        file_extension = file.filename.rsplit('.', 1)[1].lower()
        unique_filename = f"{uuid.uuid4()}.{file_extension}"
        save_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)

        try:
            file.save(save_path)

            # Store the record in the database
            conn = get_db_connection()
            # Use INSERT OR REPLACE to update if the user_id already exists
            conn.execute(
                "INSERT OR REPLACE INTO profiles (user_id, picture_filename) VALUES (?, ?)",
                (user_id, unique_filename)
            )
            conn.commit()
            conn.close()
            flash(f'Profile picture uploaded successfully for User ID: {user_id}')

        except sqlite3.Error as e:
            flash(f'Database error occurred: {e}')
            # Clean up the uploaded file if DB insertion fails
            os.remove(save_path)
        except Exception as e:
            flash(f'An unexpected error occurred: {e}')
            # Clean up the uploaded file if saving fails
            if os.path.exists(save_path):
                os.remove(save_path)

    else:
        flash('Invalid file type or no file selected.')

    return redirect(url_for('index'))

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    """Serves the uploaded files."""
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == '__main__':
    # Note: In a real application, you would use a proper WSGI server.
    app.run(debug=True)
