import os
from flask import Flask, render_template_string, request, redirect, url_for, send_from_directory
import sqlite3

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

def init_db():
    conn = sqlite3.connect('database.db')
    conn.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, filename TEXT)')
    conn.close()

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        if 'file' in request.files:
            file = request.files['file']
            if file.filename:
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], file.filename))
                conn = sqlite3.connect('database.db')
                conn.execute('INSERT INTO users (filename) VALUES (?)', (file.filename,))
                conn.commit()
                conn.close()
        return redirect(url_for('index'))

    conn = sqlite3.connect('database.db')
    users = conn.execute('SELECT * FROM users').fetchall()
    conn.close()
    
    return render_template_string('''
        <h1>Upload Profile Picture</h1>
        <form method="post" enctype="multipart/form-data">
            <input type="file" name="file">
            <input type="submit">
        </form>
        <h2>Profiles</h2>
        {% for user in users %}
            <div>
                <img src="{{ url_for('uploaded_file', filename=user[1]) }}" width="100">
            </div>
        {% endfor %}
    ''', users=users)

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
