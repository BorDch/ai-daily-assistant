-- Migration: Add Jira integration support
-- Date: 2025-12-12
-- Description: Adds jira_account_id to team_members and creates team_jira_configs table

-- Add Jira fields to team_members
ALTER TABLE team_members 
ADD COLUMN IF NOT EXISTS jira_account_id VARCHAR(100),
ADD COLUMN IF NOT EXISTS jira_display_name VARCHAR(200);

-- Create team_jira_configs table for per-team Jira settings
CREATE TABLE IF NOT EXISTS team_jira_configs (
    id SERIAL PRIMARY KEY,
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    base_url VARCHAR(500) NOT NULL,
    user_email VARCHAR(200) NOT NULL,
    api_token_encrypted TEXT NOT NULL,
    project_key VARCHAR(50) NOT NULL,
    board_id INTEGER,
    story_points_field VARCHAR(100),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    CONSTRAINT uq_team_jira_config UNIQUE (team_id)
);

-- Create index for faster lookups
CREATE INDEX IF NOT EXISTS idx_team_jira_configs_team_id ON team_jira_configs(team_id);
CREATE INDEX IF NOT EXISTS idx_team_members_jira_account ON team_members(jira_account_id) WHERE jira_account_id IS NOT NULL;

-- Comment for documentation
COMMENT ON TABLE team_jira_configs IS 'Per-team Jira configuration for multi-tenant support';
COMMENT ON COLUMN team_members.jira_account_id IS 'Atlassian accountId for linking Telegram user to Jira';
COMMENT ON COLUMN team_members.jira_display_name IS 'Display name from Jira for UI';
