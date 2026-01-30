import os
import sqlite3
import datetime
from flask import Flask, render_template, request, redirect, url_for, send_from_directory, flash

app = Flask(__name__)
app.secret_key = 'super_secret_key_for_archiving_system' # Needed for flash messages

# Configuration
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
DATABASE = os.path.join(BASE_DIR, 'archive.db')

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024  # 100MB limit

# Ensure upload directory exists
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            original_name TEXT NOT NULL,
            category TEXT,
            description TEXT,
            upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            file_size INTEGER,
            file_type TEXT
        )
    ''')
    conn.commit()
    conn.close()

# Initialize DB on start
init_db()

def human_readable_size(size, decimal_places=2):
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size < 1024.0:
            break
        size /= 1024.0
    return f"{size:.{decimal_places}f} {unit}"

@app.template_filter('format_size')
def format_size(size):
    return human_readable_size(size)

@app.route('/')
def index():
    search_query = request.args.get('q', '')
    category_filter = request.args.get('category', '')
    
    conn = get_db_connection()
    query = "SELECT * FROM files WHERE 1=1"
    params = []
    
    if search_query:
        query += " AND (original_name LIKE ? OR description LIKE ?)"
        params.extend([f'%{search_query}%', f'%{search_query}%'])
    
    if category_filter:
        query += " AND category = ?"
        params.append(category_filter)
        
    query += " ORDER BY upload_date DESC"
    
    files = conn.execute(query, params).fetchall()
    
    # Get all unique categories for the filter dropdown
    categories = conn.execute("SELECT DISTINCT category FROM files WHERE category IS NOT NULL AND category != ''").fetchall()
    conn.close()
    
    return render_template('index.html', files=files, categories=categories, search_query=search_query, current_category=category_filter)

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        flash('No file part', 'error')
        return redirect(request.url)
    
    file = request.files['file']
    if file.filename == '':
        flash('No selected file', 'error')
        return redirect(request.url)
    
    if file:
        original_name = file.filename
        # Generate a safe unique filename to prevent overwrites
        timestamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
        safe_name = f"{timestamp}_{original_name.replace(' ', '_')}"
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], safe_name)
        
        # Save file
        file.save(file_path)
        file_size = os.path.getsize(file_path)
        file_type = original_name.split('.')[-1].lower() if '.' in original_name else 'unknown'
        
        # Get metadata
        category = request.form.get('category', 'Uncategorized')
        description = request.form.get('description', '')
        
        # Save to DB
        conn = get_db_connection()
        conn.execute('INSERT INTO files (filename, original_name, category, description, file_size, file_type) VALUES (?, ?, ?, ?, ?, ?)',
                     (safe_name, original_name, category, description, file_size, file_type))
        conn.commit()
        conn.close()
        
        flash('File uploaded successfully!', 'success')
        return redirect(url_for('index'))

@app.route('/delete/<int:file_id>', methods=['POST'])
def delete_file(file_id):
    conn = get_db_connection()
    file = conn.execute('SELECT * FROM files WHERE id = ?', (file_id,)).fetchone()
    
    if file:
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], file['filename'])
        if os.path.exists(file_path):
            os.remove(file_path)
        
        conn.execute('DELETE FROM files WHERE id = ?', (file_id,))
        conn.commit()
        flash('File deleted successfully', 'success')
    else:
        flash('File not found', 'error')
        
    conn.close()
    return redirect(url_for('index'))

@app.route('/download/<int:file_id>')
def download_file(file_id):
    conn = get_db_connection()
    file = conn.execute('SELECT * FROM files WHERE id = ?', (file_id,)).fetchone()
    conn.close()
    
    if file:
        return send_from_directory(app.config['UPLOAD_FOLDER'], file['filename'], as_attachment=True, download_name=file['original_name'])
    return "File not found", 404

if __name__ == '__main__':
    app.run(debug=True, port=5000)
