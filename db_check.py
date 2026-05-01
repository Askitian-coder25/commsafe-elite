from app import app, db
import os

with app.app_context():
    try:
        db.create_all()
        print("DATABASE CHECK: SUCCESS - ALL TABLES READY")
    except Exception as e:
        print(f"DATABASE CHECK: FAILED - {e}")
