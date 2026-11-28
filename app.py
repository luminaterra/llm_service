#!/usr/bin/env python3
"""🔥 llm_service - Enhanced LLM API Service (FastAPI + Ollama)

    A production-ready, fully-featured LLM service with:
    - Comprehensive authentication (API Key, Bearer Token, JWT)
    - Role-based model access control
    - Retrieval-Augmented Generation (RAG) support
    - Hardware auto-detection and quantization recommendations
    - Rate limiting per user/IP
    - Security hardening and audit logging
    - Docker-ready deployment

    Version: 4.0.0 (Comprehensive Enhancement)
"""

import os
import sys
import json
import time
import logging
import asyncio
import warnings
from datetime import datetime
from typing import Optional, List, Dict, Any, Union, Annotated, Literal

# Suppress unnecessary warnings
warnings.filterwarnings("ignore", category=UserWarning)

# ============================================================================
# 📦 Package Imports - stdlib + third-party
# ============================================================================

import uvicorn
from fastapi import FastAPI, HTTPException, Depends, Header, Request, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from pydantic import BaseModel, Field, validator
import httpx

# ============================================================================
# 🔧 Project-Specific Modules (enhanced & organized)
# ============================================================================

from core.hardware import detect_hardware, get_optimal_settings
from core.config import Settings, get_settings, SettingsValidationError
from core.security import (
    verify_api_key, verify_jwt_token, authenticate_user,
    authenticate_with_token, check_model_access,
    SecurityMiddleware, audit_log
)
from services.ollama import OllamaClient, ModelInfo, call_ollama_streaming
from services.rag import RAGEngine, RAGConfig, ingest_documents, search_documents
from middleware.rate_limit import RateLimitConfig, rate_limit_dependency
from api.v1.chat import router as chat_router
from api.v1.models import router as model_router
from api.v1.rag import router as rag_router
from api.v1.admin import router as admin_router
from api.v1.monitoring import router as monitoring_router

# ============================================================================
# 🚀 FastAPI Application Factory
# ============================================================================

def create_app() -> FastAPI:
    """🏭 Create and configure the FastAPI application with all middleware and settings.

    Returns:
        FastAPI: Configured application instance with all enhancements
    """

    # Load configuration with validation
    try:
        settings = get_settings()
    except SettingsValidationError as e:
        # Fallback to environment variables with defaults for development
        logging.warning(f"Configuration validation warning: {e}")
        settings = Settings.create_dev_fallback()

    # Initialize FastAPI app with metadata from settings
    app = FastAPI(
        title=settings.app_title,
        version=settings.app_version,
        description=settings.app_description,
        docs_url=settings.docs_url,
        redoc_url=settings.redoc_url,
        openapi_url=settings.openapi_url,
    )

    # ====================================================================
    # 🛡️ Security Middleware Stack (Order matters!)
    # ====================================================================

    # 1. Trusted host middleware - prevent DNS rebinding attacks
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=settings.allowed_hosts,
    )

    # 2. CORS configuration - secure defaults, configurable for production
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=settings.cors_allow_methods,
        allow_headers=settings.cors_allow_headers,
        expose_headers=settings.cors_expose_headers,
        max_age=settings.cors_max_age,
    )

    # 3. Rate limiting middleware - per-user/IP based
    limiter = Limiter(
        key_func=rate_limit_dependency,
        default_limits=settings.rate_limit_default,
    )
    app.state.limiter = limiter
    app.add_middleware(SlowAPIMiddleware)
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    # 4. Security headers middleware
    app.add_middleware(
        SecurityMiddleware,
        session_cookie_httponly=settings.session_httponly,
        session_cookie_secure=settings.session_secure,
        session_cookie_samesite=settings.session_samesite,
        referrer_policy=settings.referrer_policy,
        strict_transport_security=settings.strict_transport_security,
        content_type_nosniff=settings.content_type_nosniff,
        xss_protection=settings.xss_protection,
    )

    # ====================================================================
    # 📋 Application State Initialization
    # ====================================================================

    # Hardware detection on startup
    @app.on_event("startup")
    async def startup_event():
        """🚀 Initialize hardware detection and system configuration on startup."""
        try:
            HARDWARE = detect_hardware()
            optimal_settings = get_optimal_settings(HARDWARE)
            app.state.hardware = HARDWARE
            app.state.optimal_settings = optimal_settings
            logging.info(f"Hardware detected: {HARDWARE}")
            logging.info(f"Optimal settings: {optimal_settings}")

            # Initialize RAG system if enabled
            if settings.rag_enabled:
                rag_engine = RAGEngine(settings.rag_config)
                app.state.rag_engine = rag_engine
                await rag_engine.initialize()
                logging.info(f"RAG system initialized with {len(rag_engine.documents)} documents")
            else:
                app.state.rag_engine = None
                logging.info("RAG system disabled")

        except Exception as e:
            logging.error(f"Startup initialization error: {e}")
            HARDWARE = detect_hardware()
            app.state.hardware = HARDWARE
            app.state.rag_engine = None

    # ====================================================================
    # 📦 API Router Inclusion
    # ====================================================================

    # Versioned API routes
    app.include_router(chat_router, prefix=settings.api_v1_prefix, tags=["chat"])
    app.include_router(model_router, prefix=settings.api_v1_prefix, tags=["models"])
    app.include_router(rag_router, prefix=settings.api_v1_prefix, tags=["rag"])
    app.include_router(admin_router, prefix=settings.api_v1_prefix, tags=["admin"])
    app.include_router(monitoring_router, prefix=settings.api_v1_prefix, tags=["monitoring"])

    # Root endpoint
    @app.get("/", tags=["root"], summary="Service root endpoint")
    async def root():
        """Return service information and status."""
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "description": settings.app_description,
            "status": "operational",
            "timestamp": datetime.utcnow().isoformat(),
            "docs": settings.docs_url,
        }

    # Health check endpoint
    @app.get("/health", tags=["monitoring"], summary="Health check endpoint")
    async def health_check():
        """Comprehensive health check including Ollama connection and system status."""
        hardware = getattr(app.state, 'hardware', {})
        rag_engine = getattr(app.state, 'rag_engine', None)

        # Check Ollama connectivity
        ollama_status = "unknown"
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get("http://localhost:11434/api/tags", timeout=5.0)
                ollama_status = "ok" if resp.status_code == 200 else "degraded"
        except Exception:
            ollama_status = "unreachable"

        # RAG status
        rag_status = "disabled"
        if rag_engine:
            rag_status = "initialized" if rag_engine.initialized else "pending"

        return {
            "status": "healthy" if ollama_status == "ok" else "degraded",
            "timestamp": datetime.utcnow().isoformat(),
            "ollama": {
                "status": ollama_status,
                "connected": ollama_status == "ok",
                "model_count": len(MODELS_AVAILABLE) if MODELS_AVAILABLE else 0,
            },
            "rag": {
                "status": rag_status,
                "document_count": len(rag_engine.documents) if rag_engine and rag_engine.documents else 0,
            },
            "hardware": {
                "cpu": hardware.get("cpu", "Unknown"),
                "ram_gb": hardware.get("ram_gb", 0),
                "gpu_nvidia": hardware.get("gpu_nvidia", "Unknown"),
                "gpu_memory_gb": hardware.get("gpu_memory_gb", 0),
            },
            "version": settings.app_version,
        }

    # ====================================================================
    # ✅ Application Complete - Return Configured Instance
    # ====================================================================

    return app


# ============================================================================
# 🌐 Application Entry Point
# ============================================================================

if __name__ == "__main__":
    # Create the app using the factory function
    app = create_app()

    # Run the server with enhanced configuration
    uvicorn.run(
        app,
        host=os.getenv("SERVER_HOST", "0.0.0.0"),
        port=int(os.getenv("SERVER_PORT", "8080")),
        reload=os.getenv("SERVER_RELOAD", "false").lower() == "true",
        workers=int(os.getenv("SERVER_WORKERS", "1")),
        access_log=os.getenv("SERVER_ACCESS_LOG", "true").lower() == "true",
        log_level=os.getenv("SERVER_LOG_LEVEL", "info").lower(),
    )
PYEOF
FIXEOF