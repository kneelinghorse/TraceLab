"""Application configuration and settings management."""

import os
from pathlib import Path
from stat import S_ISREG

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings with environment variable support."""

    # App config
    app_name: str = "TraceLab Research Repository"
    app_version: str = "1.0.0"
    environment: str = "development"
    debug: bool = False
    # Set by Railway in both services. Served publicly by /health so a post-deploy
    # check can tell that this process is running the merged commit; Railway's own
    # SUCCESS status is reported before the new process serves traffic (CI-6).
    railway_git_commit_sha: str | None = None

    # Database
    database_url: str = "postgresql://postgres:postgres@localhost:5432/tracelab"

    # Vector Database (Qdrant)
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_collection_name: str = "research_chunks"
    qdrant_prefer_grpc: bool = False
    qdrant_timeout_seconds: float = 10.0
    # HNSW tuning for 3072d vectors (text-embedding-3-large)
    # T30.4 re-tuned for 3072d (was 1536d in B19.3).
    # Higher dimensions need higher m for graph quality; ef_construct raised for index quality.
    # ef_search=64 retained — Sprint 19 showed 100% recall at current corpus.
    qdrant_hnsw_m: int = 24  # Graph degree (was 16 for 1536d)
    qdrant_hnsw_ef_construct: int = (
        128  # Index construction quality (was 100 for 1536d)
    )
    qdrant_hnsw_ef_default: int = 64  # Query-time ef (100% recall at 7K corpus)

    # OpenAI
    openai_api_key: str | None = None
    openai_embedding_model: str = "text-embedding-3-large"
    openai_embedding_dimension: int = 3072
    openai_chat_model: str = "gpt-5.1"
    openai_escalation_model: str = "gpt-5.2"
    openai_chat_temperature: float = 0.2
    rag_default_max_tokens: int = 1500

    # Librarian provider seam (LIB-1, decision #518). Each value falls back to the
    # OpenAI configuration above, so production runs with no new variables; pointing
    # all three at an OpenAI-compatible provider (e.g. DeepSeek Flash) is a config
    # change, not a code change. The model is a seam, never a constant.
    librarian_model: str | None = None
    librarian_api_key: str | None = None
    librarian_base_url: str | None = None
    # Cosine floor for a chunk to reach the model (RAG-4, decision #541): on
    # production text-embedding-3-large gave answering chunks 0.425-0.664 and
    # unrelated ones 0.399 at most, so 0.7 let only compression's one survivor through.
    rag_context_threshold: float = 0.4
    tiered_routing_threshold: float = 0.85
    tiered_weight_linguistic: float = 0.35
    tiered_weight_integrity: float = 0.35
    tiered_weight_provenance: float = 0.30

    # Semantic cache
    semantic_cache_enabled: bool = True
    semantic_cache_collection_name: str = "semantic_cache"
    semantic_cache_similarity_threshold: float = 0.92
    semantic_cache_ttl_seconds: int = 86400  # 24 hours
    semantic_cache_max_items: int = 20000

    # Hybrid search
    hybrid_search_semantic_weight: float = 0.7
    hybrid_search_keyword_weight: float = 0.3
    hybrid_search_keyword_language: str = "english"
    hybrid_search_result_multiplier: int = 2

    # API
    api_v1_prefix: str = "/api/v1"

    # Host-file registration accepts only pre-placed files under this ingest root.
    onboarding_ingest_root: str = "data/ingest"

    def resolve_onboarding_file(self, file_path: str | None) -> Path:
        """Resolve relative to cwd and reject escapes before reading file metadata."""
        if not file_path or not file_path.strip():
            raise ValueError("file_path is required for onboarding document registration")
        root = Path(self.onboarding_ingest_root).resolve()
        # Path.resolve(strict=False) in Python 3.11 stats the resolved target.
        # realpath resolves symlinks without that final stat, so containment is
        # checked before the regular-file/existence probe.
        candidate = Path(os.path.realpath(file_path))
        if not candidate.is_relative_to(root):
            raise ValueError("file_path must be inside the onboarding ingest root")
        if not S_ISREG(candidate.stat().st_mode):
            raise ValueError("file_path must refer to a regular file")
        return candidate

    # Security & authentication
    secret_key: str = "change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 10080  # 7 days
    auth_username: str = "tracelab-admin"
    auth_password: str | None = "changeme"
    auth_password_hash: str | None = None
    # RBAC enforcement master switch (Sprint 43 T43.6). Default OFF: authorize() is a
    # pass-through no-op and day-one behavior is byte-identical. Sprint C flips this ON
    # to activate the deny-by-default policy (after the owner is bootstrapped).
    rbac_enabled: bool = False
    # RL-1 fix (T48.5): the auth limiter keys on the Nth-from-the-RIGHT
    # X-Forwarded-For entry — the IP a TRUSTED proxy appended — to defeat
    # leftmost-XFF spoofing. N = number of trusted proxies that prepend to XFF.
    # The prod backend is Railway-edge-direct (a single hop), so N=1. client_ip()
    # is fail-safe when a header has fewer than N entries, so an over-estimate
    # degrades to per-edge keying rather than locking everyone out of /login.
    rate_limit_trusted_proxy_hops: int = 1
    # In-app mission-result reconciler (OPS-2): the Railway project has no cron
    # facility, so the deployed backend hosts the schedule itself. Counts-only
    # logging; latest outcome exposed on public GET /health. Disabled under tests.
    reconciler_enabled: bool = True
    reconciler_interval_seconds: int = 900
    reconciler_batch_limit: int = 500
    # Calls by agents are counted one row each (S69-READS). What was searched for is
    # not kept, only its length, unless this is switched on (ACCESS_EVENTS_STORE_QUERY).
    access_events_store_query: bool = False
    cors_allowed_origins_dev: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )
    cors_allowed_origins_prod: list[str] = Field(default_factory=list)
    cors_allowed_methods: list[str] = Field(
        default_factory=lambda: ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
    )
    cors_allowed_headers: list[str] = Field(
        default_factory=lambda: ["Authorization", "Content-Type"]
    )
    cors_allow_credentials: bool = True

    # Frontend URL — used to build the device-code verification_uri (T42.4)
    # the MCP client prints to its terminal. Dev defaults to localhost; prod
    # deployments override via env var.
    frontend_url: str = "http://localhost:3000"

    # Mission completion/failure emails via Resend (NOTIFY-1, decision #455).
    # Sending stays off until both values are set on the deployment.
    resend_api_key: str | None = None
    resend_from_address: str | None = None
    notification_emails_enabled: bool = True

    # Stage1's public support address, stage1@aquex.ai, is forwarded to its owner (Stage1 s97-m02, decision 1105).
    # Resend Inbound calls /webhooks/resend-inbound; nothing is accepted until all three are set on the deployment.
    # The inbound key needs full access, because reading received mail is not a sending permission.
    resend_webhook_secret: str | None = None
    resend_inbound_api_key: str | None = None
    support_forward_to: str | None = None

    # PEDR cache settings
    pedr_cache_max_size: int = 1000  # Max cached queries
    pedr_cache_ttl_seconds: int = 300  # 5 minutes TTL
    pedr_cache_enabled: bool = True
    pedr_candidate_multiplier: int = 3

    # DeepSearch integration
    # Mode: "worker" (DB polling, Railway prod) or "http" (API calls, local dev)
    deepsearch_mode: str = "worker"
    deepsearch_api_url: str | None = None
    deepsearch_api_key: str | None = None
    deepsearch_timeout: float = 30.0
    deepsearch_retries: int = 3
    deepsearch_backoff_multiplier: float = 2.0
    deepsearch_initial_backoff: float = 1.0
    deepsearch_webhook_secret: str | None = None
    # T40.4: renamed shared secret that both TraceLab and DeepSearch use for
    # HMAC signing/verification across all service-to-service calls (inbound
    # webhooks + outbound preview proxy). The old deepsearch_webhook_secret
    # env var continues to work as a transitional fallback; deepsearch_secret
    # takes precedence when both are set.
    deepsearch_tracelab_service_secret: str | None = None
    # DeepSearch worker health endpoint (for console monitoring)
    deepsearch_worker_health_url: str = "http://localhost:8080/health"
    # Where to POST the contract-preview request (T40.4). Falls back to
    # deepsearch_api_url when unset — useful when preview lives alongside the
    # main API.
    deepsearch_preview_url: str | None = None

    # Evidence auto-linking (T29.6: difflib → embeddings)
    auto_link_similarity_threshold: float = 0.78
    auto_link_top_k: int = 3
    auto_link_fallback_to_difflib: bool = True

    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "allow"

    @property
    def cors_origins(self) -> list[str]:
        """Return CORS origins based on deployment environment."""
        if self.environment.lower() in {"production", "prod"}:
            return self.cors_allowed_origins_prod or []
        return self.cors_allowed_origins_dev or []

    @property
    def effective_deepsearch_service_secret(self) -> str | None:
        """Resolve the shared service secret (T40.4).

        Prefers ``deepsearch_tracelab_service_secret``; falls back to the
        legacy ``deepsearch_webhook_secret`` so existing deployments keep
        working during the rename. Returns None if neither is set, in which
        case HMAC validation is skipped (dev-only mode — prod must have one).
        """
        return (
            self.deepsearch_tracelab_service_secret
            or self.deepsearch_webhook_secret
            or None
        )

    @field_validator("environment")
    @classmethod
    def _normalize_environment(cls, v: str) -> str:
        """Strip whitespace so a raw env var like ``ENVIRONMENT=production\\n`` (common
        from k8s ConfigMaps / PaaS variable UIs) is canonicalized — otherwise the
        production gate below (and cors_origins) would silently miss it (T47.5 review)."""
        return v.strip() if isinstance(v, str) else v

    @model_validator(mode="after")
    def _reject_placeholder_secrets_in_production(self) -> "Settings":
        """Fail closed: refuse to start in production on the shipped placeholder
        secrets (T47.5). ``secret_key='change-me'`` signs forgeable JWTs and
        ``auth_password='changeme'`` is a known default credential — both are safe
        dev defaults but a critical vuln if they reach prod. Dev/test keep working
        with the placeholders; only ``environment in {production, prod}`` is gated.
        """
        if self.environment.lower() in {"production", "prod"}:
            # Compare against each field's shipped DEFAULT rather than a hardcoded
            # literal: ties the check to the actual placeholder and avoids embedding
            # the secret strings here.
            defaults = type(self).model_fields
            placeholders = []
            if self.secret_key == defaults["secret_key"].default:
                placeholders.append("SECRET_KEY")
            # Only flag AUTH_PASSWORD when it is the ACTIVE credential source. A prod
            # deploy that sets AUTH_PASSWORD_HASH (the preferred path in
            # get_configured_credentials) and leaves AUTH_PASSWORD at its default is
            # secure — the default string is never read — so don't false-positive it.
            if (
                not self.auth_password_hash
                and self.auth_password == defaults["auth_password"].default
            ):
                placeholders.append("AUTH_PASSWORD")
            if placeholders:
                raise ValueError(
                    "Refusing to start in production with placeholder secret(s): "
                    f"{', '.join(placeholders)}. Set real values via environment "
                    "variables before deploying."
                )
        return self


settings = Settings()
