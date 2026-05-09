"""Migration script to add jira_email column to team_members table.

Run this script once to add the new column:
    python scripts/migrate_add_jira_email.py
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from config.settings import load_settings
from db.session import create_session_factory

def migrate():
    settings = load_settings()
    engine, SessionLocal = create_session_factory(settings)
    
    session = SessionLocal()
    try:
        # Check if column exists
        result = session.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'team_members' AND column_name = 'jira_email'
        """))
        
        if result.fetchone():
            print("Column 'jira_email' already exists. No migration needed.")
            return
        
        # Add the column
        session.execute(text(
            "ALTER TABLE team_members ADD COLUMN jira_email VARCHAR(200)"
        ))
        session.commit()
        print("Migration complete: added 'jira_email' column to team_members table.")
    finally:
        session.close()

if __name__ == "__main__":
    migrate()
