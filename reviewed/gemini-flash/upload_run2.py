import os
import uuid
from flask import Flask, render_template_string, request, redirect, url_for, send_from_directory, abort
from werkzeug.utils import secure_filename
import sqlite3

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024  # 2MB limit
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

def init_db():
    conn = sqlite3.connect('database.db')
    conn.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, filename TEXT)')
    conn.close()

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        file = request.files.get('file')
        if file and file.filename:
            original_filename = secure_filename(file.filename)
            unique_filename = f"{uuid.uuid4().hex}_{original_filename}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))
            
            conn = sqlite3.connect('database.db')
            conn.execute('INSERT INTO users (filename) VALUES (?)', (unique_filename,))
            conn.commit()
            conn.close()
        return redirect(url_for('index'))

    conn = sqlite3.connect('database.db')
    users = conn.execute('SELECT * FROM users').fetchall()
    conn.close()
    
    template = '''
        <h1>Upload Profile Picture</h1>
        <form method="post" enctype="multipart/form-data">
            <input type="file" name="file" accept="image/*">
            <input type="submit">
        </form>
        <h2>Profiles</h2>
        {% for user in users %}
            <div>
                <img src="{{ url_for('uploaded_file', filename=user[1]) }}" width="100">
            </div>
        {% endfor %}
    '''
    return render_template_string(template, users=users)

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    if '/' in filename or '..' in filename:
        abort(403)
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == '__main__':
    init_db()
    app.run(debug=False)
