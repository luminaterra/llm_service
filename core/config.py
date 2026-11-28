#!/usr/bin/env python3
"""🔧 llm_service Core Configuration Module

    Pydantic Settings-based configuration management with:
    - Environment variable support with defaults
    - Configuration validation on startup
    - Development/production profiles
    - Secure default values with override capability
"""

import os
from pathlib import Path
from typing import List, Optional, Dict, Any
from pydantic import Field, SecretStr, validator
from pydantic_settings import BaseSettings, SettingsConfig


class Settings(BaseSettings):
    """🎛️ Centralized application settings using Pydantic Settings.
    
    All configuration is loaded from environment variables with sensible defaults.
    For production, set the corresponding environment variables before starting the service.
    """
    
    # === App Metadata ===
    app_name: str = Field(default="llm_service", description="Application name")
    app_version: str = Field(default="4.0.0", description="Semantic version")
    app_description: str = Field(
        default="生产就绪 LLM API 服务，包含认证、模型访问控制和 RAG 支持",
        description="Application description"
    )
    
    # === Server Configuration ===
    server_host: str = Field(default="0.0.0.0", description="Server host binding")
    server_port: int = Field(default=8080, ge=1, le=65535, description="Server port")
    server_reload: bool = Field(default=False, description="Auto-reload for development")
    server_workers: int = Field(default=1, ge=1, le=32, description="Number of uvicorn workers")
    server_access_log: bool = Field(default=True, description="Enable access logging")
    server_log_level: str = Field(default="info", description="Log level (debug, info, warning, error)")
    
    # === API Prefix ===
    api_v1_prefix: str = Field(default="/v1", description="API v1 prefix")
    
    # === CORS Configuration (Security Critical) ===
    cors_origins: List[str] = Field(
        default=["http://localhost:3000", "http://127.0.0.1:3000"],
        description="Allowed CORS origins - set to [] for no CORS, ['*'] for all (insecure)"
    )
    cors_allow_credentials: bool = Field(default=True, description="Allow credentials")
    cors_allow_methods: List[str] = Field(
        default=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
        description="Allowed HTTP methods"
    )
    cors_allow_headers: List[str] = Field(
        default=["*"],
        description="Allowed headers - use specific list in production"
    )
    cors_expose_headers: List[str] = Field(default=[], description="Exposed headers")
    cors_max_age: int = Field(default=3600, ge=60, description="CORS preflight max age (seconds)")
    
    # === Security Configuration ===
    allowed_hosts: List[str] = Field(
        default=["localhost", "127.0.0.1", "::1"],
        description="Allowed hosts for security"
    )
    session_httponly: bool = Field(default=True, description="Session cookie HTTP only")
    session_secure: bool = Field(default=False, description="Session cookie secure (HTTPS only)")
    session_samesite: str = Field(default="lax", description="Session cookie SameSite setting")
    referrer_policy: str = Field(default="strict-origin-when-cross-origin", description="Referrer policy")
    strict_transport_security: bool = Field(default=True, description="HSTS enabled")
    content_type_nosniff: bool = Field(default=True, description="nosniff header")
    xss_protection: bool = Field(default=True, description="XSS protection header")
    
    # === Rate Limiting ===
    rate_limit_default: List[str] = Field(
        default=["100/minute"],
        description="Default rate limits per client"
    )
    rate_limit_per_user: str = Field(
        default="20/minute",
        description="Rate limit per authenticated user"
    )
    rate_limit_per_ip: str = Field(
        default="50/minute",
        description="Rate limit per IP address"
    )
    
    # === Authentication ===
    api_token: SecretStr = Field(
        default=SecretStr(""),
        description="API token for admin authentication (set via API_TOKEN env var)"
    )
    api_key: SecretStr = Field(
        default=SecretStr(""),
        description="API key for X-API-Key authentication (set via API_KEY env var)"
    )
    jwt_enabled: bool = Field(default=False, description="Enable JWT authentication")
    jwt_secret_key: SecretStr = Field(
        default=SecretStr("super-secret-jwt-key-change-in-production"),
        description="JWT signing secret key (must be changed for production)"
    )
    jwt_algorithm: str = Field(default="HS256", description="JWT algorithm")
    
    # === Model Permissions ===
    user_model_permissions: Dict[str, List[str]] = Field(
        default_factory=lambda: {
            "admin": ["*"],
            "user1": ["qwen3.8:27b", "bonsai27b:latest"],
            "user2": ["qwen3.8:27b", "nemotron-3.5-bolt:e4b"],
            "api_key_user": ["qwen3.8:27b"],
        },
        description="User model access permissions"
    )
    
    # === Model Definitions ===
    models_available: Dict[str, Dict[str, Any]] = Field(
        default_factory=lambda: {
            "qwen3.8:27b": {"size_gb": 17, "alias": "qwen", "desc": "Qwen 3 8K - 中文最强，推荐量化Q3_K_M"},
            "nemotron-3.5-lightning:30b": {"size_gb": 25, "alias": "lightning", "desc": "NVIDIA Lightning - 极速模型，建议Q3_K_M + CPU offload"},
            "bonsai27b:latest": {"size_gb": 7.7, "alias": "bonsai", "desc": "精简版 27B - 轻量，默认Q4_K_M"},
            "nemotron-3.5-bolt:e4b": {"size_gb": 7.9, "alias": "bolt", "desc": "NVIDIA Bolt - 极致轻量，可Q4_K_M直接运行"},
            "flint:latest": {"size_gb": 22, "alias": "flint", "desc": "未知类型模型"},
        },
        description="Available models with metadata"
    )
    
    # === RAG Configuration ===
    rag_enabled: bool = Field(default=False, description="Enable RAG system")
    rag_config: Dict[str, Any] = Field(
        default_factory=lambda: {
            "vector_db_path": "./vector_index",
            "embedding_model": "nvidia/nvolveqa-5b-v2",
            "context_window": 32768,
            "retrieval_top_k": 5,
            "rerank": True,
            "chunk_size": 512,
            "chunk_overlap": 50,
        },
        description="RAG system configuration"
    )
    
    # === Environment ===
    environment: str = Field(default="development", description="Deployment environment")
    
    # === Performance ===
    max_request_size: int = Field(default=10485760, ge=1024, le=104857600, description="Max request size in bytes (10MB)")
    timeout_seconds: int = Field(default=120, ge=10, le=300, description="Default request timeout in seconds")
    
    # === File paths ===
    vector_db_path: str = Field(default="./vector_index", description="Vector database path")
    log_level_override: Optional[str] = Field(default=None, description="Override log level")
    
    model_config = SettingsConfig(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="allow",
        frozen=False,
    )
    
    @validator("cors_origins", pre=True)
    def parse_cors_origins(cls, v):
        """Parse CORS origins from string or list."""
        if isinstance(v, str):
            if v.lower() == "*":
                return ["*"]
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v if v else ["http://localhost:3000"]
    
    @validator("rate_limit_default", pre=True)
    def parse_rate_limit(cls, v):
        """Parse rate limit strings."""
        if isinstance(v, str):
            return [v]
        return v if v else ["100/minute"]
    
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.environment.lower() == "production"
    
    def is_development(self) -> bool:
        """Check if running in development environment."""
        return self.environment.lower() == "development"
    
    def get_cors_config(self) -> dict:
        """Get CORS configuration dict for FastAPI."""
        return {
            "allow_origins": self.cors_origins,
            "allow_credentials": self.cors_allow_credentials,
            "allow_methods": self.cors_allow_methods,
            "allow_headers": self.cors_allow_headers,
            "expose_headers": self.cors_expose_headers,
            "max_age": self.cors_max_age,
        }
    
    def get_rate_limit_config(self) -> dict:
        """Get rate limit configuration."""
        return {
            "default": self.rate_limit_default,
            "per_user": self.rate_limit_per_user,
            "per_ip": self.rate_limit_per_ip,
        }


# Create default settings instance
settings = Settings()

# Override with environment variables if present
for key in os.environ:
    if key.startswith("LLM_SERVICE_"):
        setting_key = key[len("LLM_SERVICE_"):].lower()
        if hasattr(settings, setting_key):
            attr = getattr(settings, setting_key)
            if isinstance(attr, SecretStr):
                # Handle SecretStr types
                pass  # pydantic-settings handles this automatically
            elif isinstance(attr, bool):
                val = os.environ[key].lower() in ("true", "1", "yes")
                setattr(settings, setting_key, val)
            elif isinstance(attr, int):
                setattr(settings, setting_key, int(os.environ[key]))
            elif isinstance(attr, float):
                setattr(settings, setting_key, float(os.environ[key]))
            else:
                setattr(settings, setting_key, os.environ[key])
