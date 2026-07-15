# Eye Disease Detection Database

This folder contains the database schema and setup files for the eye disease detection system.

## Files

- `schema.sql` - Complete database schema with Patient, Retinal_Image, AI_Model, and AI_Grading tables
- `setup.py` - Python script to create the SQLite database and populate initial data
- `eye_disease_db.sqlite` - SQLite database file (created after running setup.py)

## Database Structure

### Tables

1. **Patient** - Stores patient demographic and medical information
2. **Retinal_Image** - Stores retinal image metadata and links to patients
3. **AI_Model** - Stores information about AI models used for grading
4. **AI_Grading** - Stores AI grading results and confidence scores

## Setup Instructions

1. Make sure you have Python installed with sqlite3 (comes built-in)
2. Run the setup script:
   ```bash
   cd database
   python setup.py
   ```

This will create the SQLite database file and populate it with initial AI model entries.

## Usage

The database can be accessed from your Python applications using sqlite3:

```python
import sqlite3

conn = sqlite3.connect('database/eye_disease_db.sqlite')
cursor = conn.cursor()

# Example: Get all AI models
cursor.execute("SELECT * FROM AI_Model")
models = cursor.fetchall()

conn.close()
```

## Integration with Apps

You can integrate this database with your Streamlit apps to:
- Store patient information
- Track image analysis history
- Log AI model predictions
- Maintain audit trails

## Grades Supported

The system supports the following DR grades:
- Normal
- Mild
- Moderate
- Severe
- Proliferative
