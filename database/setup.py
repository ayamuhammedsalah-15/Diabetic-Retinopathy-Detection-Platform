import sqlite3
import os

def create_database():
    """Create SQLite database with the eye disease detection schema"""
    
    # Database file path
    db_path = os.path.join(os.path.dirname(__file__), 'eye_disease_db.sqlite')
    
    # Connect to database (will be created if it doesn't exist)
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # Read and execute the schema
        with open('schema.sql', 'r') as f:
            schema_sql = f.read()
        
        # Execute all SQL statements
        cursor.executescript(schema_sql)
        
        # Commit changes
        conn.commit()
        print(f"Database created successfully at: {db_path}")
        
        # Create some initial AI model entries
        ai_models = [
            (1, 'MobileNetV2 Transfer Learning', '1.0', 'TensorFlow/Keras', 'Eye disease dataset', 93.60, '2026-03-06', 'Transfer Learning with MobileNetV2'),
            (2, 'Random Forest HOG', '1.0', 'Scikit-learn', 'Eye disease dataset', 85.50, '2026-03-06', 'Random Forest with HOG features'),
            (3, 'EfficientNetB3', '1.0', 'TensorFlow/Keras', 'Eye disease dataset', 93.80, '2026-03-06', 'EfficientNetB3 with custom layers')
        ]
        
        cursor.executemany("""
            INSERT INTO AI_Model (Model_ID, Model_Name, Version, Developer, Training_Data_Source, Accuracy, Last_Updated, Algorithm)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, ai_models)
        
        conn.commit()
        print("Initial AI model entries added successfully")
        
    except Exception as e:
        print(f"Error creating database: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    create_database()
