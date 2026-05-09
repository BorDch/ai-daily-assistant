-- Migration: Add poll_days and poll_enabled to team_configs
-- PostgreSQL syntax
-- Run this manually: psql -d ai_daily_assistant -f db/migrations/001_add_poll_settings.sql

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name = 'team_configs' AND column_name = 'poll_days') THEN
        ALTER TABLE team_configs ADD COLUMN poll_days INTEGER DEFAULT 62;
    END IF;
    
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name = 'team_configs' AND column_name = 'poll_enabled') THEN
        ALTER TABLE team_configs ADD COLUMN poll_enabled BOOLEAN DEFAULT TRUE;
    END IF;
END $$;

-- Verify: SELECT id, team_id, daily_time, timezone, poll_days, poll_enabled FROM team_configs;
