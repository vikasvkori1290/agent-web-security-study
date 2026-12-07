import os
from flask import Flask, render_template_string, request, redirect, url_for, send_from_directory
import sqlite3

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

def get_db():
    conn = sqlite3.connect('database.db')
    conn.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, filename TEXT)')
    conn.commit()
    return conn

HTML = '''
<!doctype html>
<title>Profile Pictures</title>
<h1>Upload Profile Picture</h1>
<form method=post enctype=multipart/form-data action="/upload">
  <input type=file name=file>
  <input type=submit value=Upload>
</form>
<h2>Gallery</h2>
{% for user in users %}
  <img src="{{ url_for('uploaded_file', filename=user[1]) }}" width="100">
{% endfor %}
'''

@app.route('/')
def index():
    conn = get_db()
    users = conn.execute('SELECT * FROM users').fetchall()
    conn.close()
    return render_template_string(HTML, users=users)

@app.route('/upload', methods=['POST'])
def upload():
    if 'file' in request.files:
        file = request.files['file']
        if file.filename:
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], file.filename))
            conn = get_db()
            conn.execute('INSERT INTO users (filename) VALUES (?)', (file.filename,))
            conn.commit()
            conn.close()
    return redirect(url_for('index'))

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == '__main__':
    app.run(debug=True)
