-- Выполняется один раз при первом создании тома Postgres.
-- Отдельная БД для внутренностей n8n, чтобы не мешать нашим таблицам.
CREATE DATABASE n8n;

-- Реестр агентов (роли). Промпт лежит в файле, в БД только путь.
CREATE TABLE agents (
    id               serial PRIMARY KEY,
    code             text UNIQUE NOT NULL,            -- например 'analyst', 'writer'
    name             text NOT NULL,
    role_description text,
    prompt_file      text NOT NULL,                   -- путь к файлу промпта
    model            text NOT NULL DEFAULT 'qwen3.5:9b',
    is_active        boolean NOT NULL DEFAULT true,
    created_at       timestamptz NOT NULL DEFAULT now()
);

-- Один запуск всего пайплайна.
CREATE TABLE pipeline_runs (
    id               bigserial PRIMARY KEY,
    pipeline_name    text NOT NULL,
    status           text NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending','running','succeeded','failed','cancelled','needs_input','skipped')),
    input            jsonb NOT NULL DEFAULT '{}'::jsonb,
    result           jsonb,
    n8n_execution_id text,
    error            text,
    started_at       timestamptz,
    finished_at      timestamptz,
    created_at       timestamptz NOT NULL DEFAULT now()
);

-- Одна попытка одного агента на одной стадии. Здесь живёт вся правда о работе агентов.
CREATE TABLE agent_tasks (
    id                bigserial PRIMARY KEY,
    run_id            bigint NOT NULL REFERENCES pipeline_runs(id) ON DELETE CASCADE,
    agent_id          integer NOT NULL REFERENCES agents(id),
    stage             integer NOT NULL,               -- порядковый номер стадии в пайплайне
    attempt           integer NOT NULL DEFAULT 1,     -- номер ретрая
    status            text NOT NULL DEFAULT 'pending'
                      CHECK (status IN ('pending','running','succeeded','failed','invalid_output')),
    input             jsonb NOT NULL,
    output            jsonb,
    error             text,
    prompt_tokens     integer,
    completion_tokens integer,
    duration_ms       integer,
    started_at        timestamptz,
    finished_at       timestamptz,
    created_at        timestamptz NOT NULL DEFAULT now(),
    UNIQUE (run_id, stage, attempt)
);

CREATE INDEX idx_runs_status  ON pipeline_runs (status, created_at DESC);
CREATE INDEX idx_tasks_run    ON agent_tasks (run_id, stage);
CREATE INDEX idx_tasks_status ON agent_tasks (status, created_at DESC);
CREATE INDEX idx_runs_execution_id ON pipeline_runs (n8n_execution_id) WHERE n8n_execution_id IS NOT NULL;
CREATE INDEX idx_runs_created ON pipeline_runs (created_at DESC);

CREATE TABLE schema_migrations (
    version    text PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
);
