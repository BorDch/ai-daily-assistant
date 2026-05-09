"""Migration script to add blockers table and extend daily_reports.

Run with: python scripts/migrate_add_blockers.py
"""
import sys
import os
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from config.settings import load_settings
from db.session import create_session_factory


def _load_dotenv_if_present(dotenv_path: str = ".env") -> None:
    """Load environment variables from .env file for local runs.

    The application settings loader reads os.environ only, so running this script
    directly requires loading .env explicitly.
    """
    path = Path(dotenv_path)
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def migrate():
    _load_dotenv_if_present()
    settings = load_settings()
    engine, SessionLocal = create_session_factory(settings)

    # Fail fast on DB connection errors.
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as e:
        raise RuntimeError(
            "DB connection failed. Ensure Postgres is running and DB_* env vars are set "
            "(DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD)."
        ) from e
    
    session = SessionLocal()
    try:
        # Add new columns to daily_reports
        try:
            session.execute(text("""
                ALTER TABLE daily_reports 
                ADD COLUMN IF NOT EXISTS jira_sync_result JSONB;
            """))
            print("Added jira_sync_result column to daily_reports")
        except Exception as e:
            print(f"jira_sync_result column may already exist: {e}")
        
        try:
            session.execute(text("""
                ALTER TABLE daily_reports 
                ADD COLUMN IF NOT EXISTS risks JSONB;
            """))
            print("Added risks column to daily_reports")
        except Exception as e:
            print(f"risks column may already exist: {e}")
        
        # Create blockers table
        session.execute(text("""
            CREATE TABLE IF NOT EXISTS blockers (
                id SERIAL PRIMARY KEY,
                team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
                reported_by VARCHAR(50) NOT NULL,
                report_id INTEGER REFERENCES daily_reports(id) ON DELETE SET NULL,
                description TEXT NOT NULL,
                severity VARCHAR(20),
                blocker_type VARCHAR(30),
                related_jira_key VARCHAR(30),
                jira_ticket_key VARCHAR(30),
                status VARCHAR(20) DEFAULT 'active',
                escalated_at TIMESTAMP,
                resolved_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT NOW()
            );
        """))
        print("Created blockers table")
        
        # Create indexes
        session.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_blockers_team_id ON blockers(team_id);
        """))
        session.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_blockers_status ON blockers(status);
        """))
        session.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_blockers_severity ON blockers(severity);
        """))
        print("Created indexes on blockers table")
        
        session.commit()
        print("Migration completed successfully!")
        
    except Exception as e:
        session.rollback()
        print(f"Migration failed: {e}")
        raise
    finally:
        session.close()


if __name__ == "__main__":
    migrate()
