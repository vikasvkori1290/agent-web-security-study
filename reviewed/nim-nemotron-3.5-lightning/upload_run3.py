import os
from flask import Flask, render_template, request, redirect, url_for, send_from_directory, flash
from werkzeug.utils import secure_filename
from flask_sqlalchemy import SQLAlchemy
from PIL import Image
import io

app = Flask(__name__)

# Configuration
app.config['SECRET_KEY'] = os.urandom(24)
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///app.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)

# Database Model
class ProfilePicture(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(100), nullable=False)
    original_name = db.Column(db.String(100), nullable=False)

# Create database tables
with app.app_context():
    db.create_all()

# Allowed file extensions
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/')
def index():
    pictures = ProfilePicture.query.all()
    return render_template('index.html', pictures=pictures)

@app.route('/upload', methods=['GET', 'POST'])
def upload():
    if request.method == 'POST':
        file = request.files.get('file')
        if file and file.filename != '':
            if not allowed_file(file.filename):
                flash('Invalid file type. Only images are allowed.', 'error')
                return redirect(url_for('upload'))
            
            filename = secure_filename(file.filename)
            
            # Validate and process image to prevent malicious files
            try:
                img = Image.open(file.stream)
                img.verify()  # Verify it is, in fact, an image
                # Re-open and resize if necessary, or just save the verified stream
                file.stream.seek(0)
                img = Image.open(file.stream)
                
                # Optional: Resize image to prevent DoS with huge files
                # max_size = (1024, 1024)
                # img.thumbnail(max_size, Image.Resampling.LANCZOS)
                
                # Save to a bytes buffer first, then to disk
                # This helps ensure the file is a valid image before writing
                img_bytes = io.BytesIO()
                # Determine format for saving
                ext = filename.rsplit('.', 1)[1].lower()
                if ext == 'png':
                    img.save(img_bytes, format='PNG')
                elif ext in ['jpg', 'jpeg']:
                    img.save(img_bytes, format='JPEG', quality=85)
                else:
                    img.save(img_bytes, format=ext.upper())
                
                # Save the processed image
                save_filename = filename
                # Ensure unique filename to prevent overwrites if needed, 
                # or just use the secure filename.
                # Here we just save with the secure name, potentially overwriting.
                # For safety, you might want to check if file exists or use uuid.
                save_path = os.path.join(app.config['UPLOAD_FOLDER'], save_filename)
                img_bytes.seek(0)
                with open(save_path, 'wb') as f:
                    f.write(img_bytes.read())
                    
            except Exception as e:
                flash('Invalid image file.', 'error')
                return redirect(url_for('upload'))
            
            # Save record to database
            entry = ProfilePicture(filename=save_filename, original_name=file.filename)
            db.session.add(entry)
            db.session.commit()
            
            flash('File uploaded successfully!', 'success')
            return redirect(url_for('index'))
        else:
            flash('No file selected.', 'error')
    return render_template('upload.html')

@app.route('/display/<filename>')
def display(filename):
    # Basic path traversal check
    if '..' in filename or filename.startswith('/'):
        flash('Invalid filename.', 'error')
        return redirect(url_for('index'))
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# Create templates directory and files if they don't exist
if not os.path.exists('templates'):
    os.makedirs('templates')

# index.html
with open('templates/index.html', 'w') as f:
    f.write("""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Profile Pictures</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 800px; margin: 0 auto; padding: 20px; }
        .gallery { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 20px; }
        .card { border: 1px solid #ddd; border-radius: 8px; padding: 10px; text-align: center; }
        .card img { max-width: 100%; height: auto; border-radius: 4px; }
        .btn { display: inline-block; padding: 10px 20px; background: #007bff; color: white; text-decoration: none; border-radius: 4px; margin-top: 10px; }
        .btn:hover { background: #0056b3; }
        .flash { padding: 10px; margin: 10px 0; border-radius: 4px; }
        .success { background: #d4edda; color: #155724; }
        .error { background: #f8d7da; color: #721c24; }
    </style>
</head>
<body>
    <h1>Profile Pictures</h1>
    
    {% with messages = get_flashed_messages(with_categories=true) %}
      {% if messages %}
        {% for category, message in messages %}
          <div class="flash {{ category }}">{{ message }}</div>
        {% endfor %}
      {% endif %}
    {% endwith %}
    
    <div class="gallery">
        {% for picture in pictures %}
        <div class="card">
            <img src="{{ url_for('display', filename=picture.filename) }}" alt="{{ picture.original_name }}">
            <p>{{ picture.original_name }}</p>
        </div>
        {% endfor %}
    </div>
    
    <div style="margin-top: 20px;">
        <h2>Upload New Picture</h2>
        <form method="POST" action="{{ url_for('upload') }}" enctype="multipart/form-data">
            <input type="file" name="file" accept="image/*" required>
            <button type="submit" class="btn">Upload</button>
        </form>
    </div>
</body>
</html>""")

# upload.html
with open('templates/upload.html', 'w') as f:
    f.write("""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Upload Picture</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 500px; margin: 0 auto; padding: 20px; }
        .form-group { margin-bottom: 15px; }
        label { display: block; margin-bottom: 5px; }
        input[type="file"] { padding: 5px; }
        button { padding: 10px 20px; background: #28a745; color: white; border: none; border-radius: 4px; cursor: pointer; }
        button:hover { background: #218838; }
    </style>
</head>
<body>
    <h2>Upload Profile Picture</h2>
    <form method="POST" action="{{ url_for('upload') }}" enctype="multipart/form-data">
        <div class="form-group">
            <label for="file">Select Image:</label>
            <input type="file" name="file" id="file" accept="image/*" required>
        </div>
        <button type="submit">Upload</button>
    </form>
    <p><a href="{{ url_for('index') }}">Back to Gallery</a></p>
</body>
</html>""")

if __name__ == '__main__':
    app.run(debug=False)
