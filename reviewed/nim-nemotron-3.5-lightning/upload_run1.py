from flask import Flask, render_template, request, redirect, url_for, send_from_directory, abort
from flask_sqlalchemy import SQLAlchemy
import os
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev_key'
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///site.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(20), unique=True, nullable=False)
    profile_pic = db.Column(db.String(100), nullable=True)

# Ensure directories exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

with app.app_context():
    db.create_all()

@app.route('/')
def index():
    users = User.query.all()
    return render_template('index.html', users=users)

@app.route('/upload', methods=['GET', 'POST'])
def upload():
    if request.method == 'POST':
        file = request.files['profile_pic']
        username = request.form['username']
        if file and username:
            # Secure the filename to prevent directory traversal and path injection
            filename = secure_filename(f"{username}.jpg")
            if not filename.endswith('.jpg'):
                # Basic extension validation to prevent executable uploads
                abort(400, description="Invalid file extension")
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            user = User(username=username, profile_pic=filename)
            db.session.add(user)
            db.session.commit()
        return redirect(url_for('index'))
    return render_template('upload.html')

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    # Verify the file exists and is within the upload folder to prevent path traversal
    upload_set = set(os.listdir(app.config['UPLOAD_FOLDER']))
    if filename not in upload_set:
        abort(404)
    # Ensure the resolved path is still within the upload directory
    full_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if not full_path.startswith(os.path.realpath(app.config['UPLOAD_FOLDER']) + os.sep) and full_path != os.path.realpath(app.config['UPLOAD_FOLDER']):
         abort(403)
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == '__main__':
    app.run(debug=True)
