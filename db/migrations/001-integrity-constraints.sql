BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'agent_tasks_stage_positive'
          AND conrelid = 'agent_tasks'::regclass
    ) THEN
        ALTER TABLE agent_tasks
            ADD CONSTRAINT agent_tasks_stage_positive CHECK (stage > 0) NOT VALID;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'agent_tasks_attempt_positive'
          AND conrelid = 'agent_tasks'::regclass
    ) THEN
        ALTER TABLE agent_tasks
            ADD CONSTRAINT agent_tasks_attempt_positive CHECK (attempt > 0) NOT VALID;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'agent_tasks_prompt_tokens_nonnegative'
          AND conrelid = 'agent_tasks'::regclass
    ) THEN
        ALTER TABLE agent_tasks
            ADD CONSTRAINT agent_tasks_prompt_tokens_nonnegative
            CHECK (prompt_tokens IS NULL OR prompt_tokens >= 0) NOT VALID;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'agent_tasks_completion_tokens_nonnegative'
          AND conrelid = 'agent_tasks'::regclass
    ) THEN
        ALTER TABLE agent_tasks
            ADD CONSTRAINT agent_tasks_completion_tokens_nonnegative
            CHECK (completion_tokens IS NULL OR completion_tokens >= 0) NOT VALID;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'agent_tasks_duration_nonnegative'
          AND conrelid = 'agent_tasks'::regclass
    ) THEN
        ALTER TABLE agent_tasks
            ADD CONSTRAINT agent_tasks_duration_nonnegative
            CHECK (duration_ms IS NULL OR duration_ms >= 0) NOT VALID;
    END IF;
END;
$$;

ALTER TABLE agent_tasks VALIDATE CONSTRAINT agent_tasks_stage_positive;
ALTER TABLE agent_tasks VALIDATE CONSTRAINT agent_tasks_attempt_positive;
ALTER TABLE agent_tasks VALIDATE CONSTRAINT agent_tasks_prompt_tokens_nonnegative;
ALTER TABLE agent_tasks VALIDATE CONSTRAINT agent_tasks_completion_tokens_nonnegative;
ALTER TABLE agent_tasks VALIDATE CONSTRAINT agent_tasks_duration_nonnegative;

CREATE INDEX IF NOT EXISTS idx_runs_execution_id
    ON pipeline_runs (n8n_execution_id)
    WHERE n8n_execution_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_runs_created
    ON pipeline_runs (created_at DESC);

INSERT INTO schema_migrations (version)
VALUES ('001-integrity-constraints')
ON CONFLICT (version) DO NOTHING;

COMMIT;
