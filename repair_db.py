import sqlite3
import os

db_path = 'instance/safety.db'

if os.path.exists(db_path):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    print("Starting Final Elite Database Repair...")
    
    updates = [
        ("user", "profile_pic", "TEXT"),
        ("user", "is_verified", "BOOLEAN DEFAULT 0"),
        ("user", "safety_score", "INTEGER DEFAULT 100"),
        ("incident", "ai_alert", "TEXT")
    ]
    
    for table, column, col_type in updates:
        try:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
            print(f"SUCCESS: Added {column} to {table}")
        except sqlite3.OperationalError:
            print(f"INFO: Column {column} already exists in {table}")

    conn.commit()
    conn.close()
    print("Elite Database Repair Complete!")
else:
    print("Database file not found.")
