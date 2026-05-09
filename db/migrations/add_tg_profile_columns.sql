-- Migration: Add Telegram profile columns to team_members
-- Date: 2025-12-14
-- Description: Adds tg_username, tg_first_name, tg_last_name for display name priority chain

ALTER TABLE team_members ADD COLUMN IF NOT EXISTS tg_username VARCHAR(100);
ALTER TABLE team_members ADD COLUMN IF NOT EXISTS tg_first_name VARCHAR(100);
ALTER TABLE team_members ADD COLUMN IF NOT EXISTS tg_last_name VARCHAR(100);

-- Verify
SELECT column_name, data_type 
FROM information_schema.columns 
WHERE table_name = 'team_members' 
AND column_name IN ('tg_username', 'tg_first_name', 'tg_last_name');
