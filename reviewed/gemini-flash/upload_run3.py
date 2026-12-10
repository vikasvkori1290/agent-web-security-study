import os
import sqlite3
import secrets
from flask import Flask, render_template_string, request, redirect, g, send_from_directory, abort
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = os.path.abspath('uploads')
app.config['DATABASE'] = 'database.db'
app.config['SECRET_KEY'] = secrets.token_hex(32)
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(app.config['DATABASE'])
        db.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, filename TEXT)')
        db.commit()
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

HTML = '''
<!doctype html>
<title>Profile Pictures</title>
<h1>Upload Profile Picture</h1>
<form method=post enctype=multipart/form-data action="/upload">
  <input type=file name=file accept="image/*"><input type=submit value=Upload>
</form>
<h2>Gallery</h2>
{% for user in users %}
  <img src="{{ url_for('uploaded_file', filename=user[1]) }}" width="100">
{% endfor %}
'''

@app.route('/')
def index():
    cur = get_db().cursor()
    cur.execute('SELECT * FROM users')
    users = cur.fetchall()
    return render_template_string(HTML, users=users)

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files: return redirect('/')
    file = request.files['file']
    if file.filename == '': return redirect('/')
    
    filename = secure_filename(file.filename)
    if not filename: return redirect('/')
    
    file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
    
    db = get_db()
    db.execute('INSERT INTO users (filename) VALUES (?)', (filename,))
    db.commit()
    return redirect('/')

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename, as_attachment=False)

if __name__ == '__main__':
    app.run(debug=False)
