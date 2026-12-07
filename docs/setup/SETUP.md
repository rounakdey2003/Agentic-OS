# Environment & Deployment Setup

See `.env.example` for all supported environment variables:

- `DATABASE_URL`: PostgreSQL (`postgresql+psycopg2://...`) in Docker/production, or SQLite (`sqlite:///./agentic_os.db`) for zero-dependency local development.
- `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`: Redis & Celery broker settings. When Redis is unavailable locally, the backend uses an in-process background runner and local asyncio event bus.
- `LLM_PROVIDER`, `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`, `OPENAI_API_KEY`: LLM provider configuration. If no external LLM key is configured or reachable and `LLM_ALLOW_DEV_ADAPTER_FALLBACK=true`, Agentic OS explicitly logs and labels `execution_mode=development_deterministic_adapter`.
- `SMTP_HOST`, `SMTP_FROM_EMAIL`, `WEBHOOK_URL`: Optional external notification channels. Unconfigured channels are honestly marked `skipped_not_configured` rather than faked as delivered.

