from flask import Flask, render_template, request, redirect, url_for, send_from_directory, flash, abort
from werkzeug.utils import secure_filename
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev_secret_key'
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB limit

# Ensure the upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
ALLOWED_MIMETYPES = {'image/png', 'image/jpeg', 'image/gif'}

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def is_safe_path(basedir, path):
    """Ensure the resolved path is within the basedir."""
    basedir = os.path.realpath(basedir)
    resolved = os.path.realpath(path)
    return os.path.commonpath([resolved, basedir]) == basedir

@app.route('/', methods=['GET', 'POST'])
def upload_file():
    if request.method == 'POST':
        # Check if the post request has the file part
        if 'file' not in request.files:
            flash('No file part')
            return redirect(request.url)
        file = request.files['file']
        # If the user does not select a file, the browser submits an empty part without a filename
        if file.filename == '':
            flash('No selected file')
            return redirect(request.url)
        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            # Double-check MIME type
            if file.mimetype not in ALLOWED_MIMETYPES:
                flash('Invalid file type')
                return redirect(request.url)
            # Verify the file is actually an image using PIL
            try:
                from PIL import Image
                img = Image.open(file)
                img.verify()  # Verify it is, in fact, an image
            except Exception:
                flash('Invalid image file')
                return redirect(request.url)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            flash('File successfully uploaded')
            return redirect(url_for('upload_file'))
    return render_template('upload.html')

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if not is_safe_path(app.config['UPLOAD_FOLDER'], filepath) or not os.path.exists(filepath):
        abort(404)
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/gallery')
def gallery():
    files = os.listdir(app.config['UPLOAD_FOLDER'])
    # Filter to only allowed extensions to prevent XSS via script tags
    allowed_files = [f for f in files if allowed_file(f)]
    return render_template('gallery.html', files=allowed_files)

if __name__ == '__main__':
    app.run(debug=True)
