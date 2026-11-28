#!/usr/bin/env python3
"""🔒 llm_service Core Security Module

    Comprehensive authentication and authorization system supporting:
    - API Key (X-API-Key header) authentication
    - Bearer Token authentication
    - JWT (JSON Web Token) authentication
    - Role-based model access control
    - Audit logging for all authentication events
    - Secure secret key management
"""

import logging
import json
import time
from typing import Optional, Dict, Any, Union, Literal, Set
from datetime import datetime

from fastapi import Request, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt  # type: ignore

from core.config import settings

# Configure logger
logger = logging.getLogger(__name__)


# ============================================================================
# 🔐 Authentication Schemes
# ============================================================================

# Bearer token scheme
bearer_scheme = HTTPBearer(auto_error=False)

# API key scheme (custom)
api_key_scheme = HTTPBearer(auto_error=False)  # Will be used with X-API-Key header


# ============================================================================
# 🎫 API Key Authentication
# ============================================================================

async def verify_api_key(
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
) -> Optional[Dict[str, Any]]:
    """🔑 Verify API Key from X-API-Key header.
    
    Checks the provided API key against the configured API_KEY environment variable.
    Returns user information if valid, None otherwise.
    
    Args:
        x_api_key: API key from X-API-Key header
        
    Returns:
        User dict if authenticated, None otherwise
    """
    # If no API key configured or no key provided, return None
    if not settings.api_key or not x_api_key:
        return None
    
    # Check against configured API key
    if x_api_key == settings.api_key:
        user_info = {
            "user": "api_key_user",
            "role": "registered_user",
            "is_authenticated": True,
            "models": settings.user_model_permissions.get(
                "api_key_user", settings.user_model_permissions["default"]
            ),
        }
        # Log authentication event
        audit_log(
            event="api_key_authenticated",
            user_id="api_key_user",
            user_role="registered_user",
            model_requested=None,
            access_granted=True,
            details={"auth_method": "api_key"},
        )
        return user_info
    
    # Log failed authentication attempt
    audit_log(
        event="api_key_auth_failed",
        user_id="anonymous",
        user_role="unknown",
        model_requested=None,
        access_granted=False,
        details={"auth_method": "api_key", "reason": "invalid_key"},
    )
    return None


# ============================================================================
# 🎫 JWT Authentication
# ============================================================================

async def verify_jwt_token(request: Request) -> Optional[Dict[str, Any]]:
    """🔐 Verify JWT token from Authorization header.
    
    Only active if JWT_ENABLED is True in settings.
    Decodes and validates the JWT token, returning user information if valid.
    
    Args:
        request: FastAPI Request object
        
    Returns:
        User dict if authenticated, None if JWT disabled or invalid
    """
    # If JWT not enabled, skip verification
    if not settings.jwt_enabled:
        return None
    
    # Get authorization header
    auth_header = request.headers.get("Authorization", "")
    
    # Check for Bearer prefix
    if not auth_header.startswith("Bearer "):
        return None
    
    # Extract token
    token = auth_header[7:]  # Remove "Bearer " prefix
    
    try:
        # Decode JWT payload
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        
        user_id: str = payload.get("sub")
        if not user_id:
            raise JWTError("Missing sub claim")
        
        role: str = payload.get("role", "registered_user")
        models = settings.user_model_permissions.get(role, settings.user_model_permissions["default"])
        
        user_info = {
            "user": user_id,
            "role": role,
            "is_authenticated": True,
            "models": models,
        }
        
        # Log successful JWT authentication
        audit_log(
            event="jwt_authenticated",
            user_id=user_id,
            user_role=role,
            model_requested=None,
            access_granted=True,
            details={"auth_method": "jwt", "token_id": user_id},
        )
        
        return user_info
    
    except JWTError as e:
        logging.warning(f"JWT verification failed: {str(e)}")
        
        # Log failed JWT authentication
        audit_log(
            event="jwt_auth_failed",
            user_id="anonymous",
            user_role="unknown",
            model_requested=None,
            access_granted=False,
            details={"auth_method": "jwt", "reason": str(e)},
        )
        
        return None
    except Exception as e:
        logging.error(f"Unexpected JWT error: {str(e)}")
        return None


# ============================================================================
# 🎫 Token-Based Authentication (Custom Tokens)
# ============================================================================

async def authenticate_with_token(
    token: str,
) -> Optional[Dict[str, Any]]:
    """🔓 Authenticate using custom token string.
    
    Checks the token against the VALID_TOKENS set configured in settings.
    Used for simple token-based authentication without JWT.
    
    Args:
        token: Token string to validate
        
    Returns:
        User dict if authenticated, None otherwise
    """
    # Check against valid tokens
    if token in settings.valid_tokens:
        user_role = token
        models = settings.user_model_permissions.get(user_role, settings.user_model_permissions["default"])
        
        user_info = {
            "user": user_role,
            "role": "registered_user",
            "is_authenticated": True,
            "models": models,
        }
        
        audit_log(
            event="token_authenticated",
            user_id=user_role,
            user_role=user_role,
            model_requested=None,
            access_granted=True,
            details={"auth_method": "custom_token"},
        )
        
        return user_info
    
    # Log failed attempt
    audit_log(
        event="token_auth_failed",
        user_id="anonymous",
        user_role="unknown",
        model_requested=None,
        access_granted=False,
        details={"auth_method": "custom_token", "reason": "invalid_token"},
    )
    return None


# ============================================================================
# 👤 User Identity Resolution
# ============================================================================

async def get_current_user(
    request: Request = None,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(
        HTTPBearer(auto_error=False)
    ),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
) -> Dict[str, Any]:
    """👥 Resolve current user from authentication headers.
    
    Implements authentication priority:
    1. API Key (X-API-Key) - highest priority
    2. Bearer Token - secondary
    3. JWT Token - if enabled
    4. Raise 403 if no valid authentication
    
    Args:
        request: FastAPI Request object
        credentials: Bearer token credentials
        x_api_key: API key from X-API-Key header
        
    Returns:
        User dict with authentication information
        
    Raises:
        HTTPException: 403 if no valid authentication provided
    """
    # Priority 1: API Key (X-API-Key) - highest priority
    if settings.api_key and x_api_key and x_api_key == settings.api_key:
        return {
            "user": "api_key_user",
            "role": "registered_user",
            "is_authenticated": True,
            "models": settings.user_model_permissions.get(
                "api_key_user", settings.user_model_permissions["default"]
            ),
        }
    
    # Priority 2: Bearer Token
    if credentials and credentials.credentials:
        token = credentials.credentials
        
        # Check against API token
        if settings.api_token and token == settings.api_token:
            return {
                "user": "admin",
                "role": "administrator",
                "is_authenticated": True,
                "models": ["*"],
            }
        
        # Check against valid tokens
        if token in settings.valid_tokens:
            user_role = token
            models = settings.user_model_permissions.get(user_role, settings.user_model_permissions["default"])
            return {
                "user": user_role,
                "role": "registered_user",
                "is_authenticated": True,
                "models": models,
            }
        
        # Try JWT if enabled
        if settings.jwt_enabled:
            jwt_result = await verify_jwt_token(request)
            if jwt_result:
                return jwt_result
    
    # Priority 3: JWT (if enabled and previous methods failed)
    if settings.jwt_enabled and request:
        jwt_result = await verify_jwt_token(request)
        if jwt_result:
            return jwt_result
    
    # No valid authentication - raise 403
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Invalid authentication. Use: Bearer token, API Key (X-API-Key), or JWT token.",
    )


# ============================================================================
# 🔒 Model Access Control
# ============================================================================

def check_model_access(
    user_info: Dict[str, Any],
    requested_model: str,
) -> tuple:
    """🔒 Check if user has access to the requested model.
    
    Implements granular model access control based on user role and
    configured model permissions. Supports wildcard access, explicit model lists,
    and model alias matching.
    
    Args:
        user_info: User information dict from authentication
        requested_model: The model name requested by the user
        
    Returns:
        Tuple of (access_granted: bool, access_level: str)
    """
    user_role = user_info.get("role", "registered_user")
    user_models = user_info.get("models", [])
    
    # Administrator has access to all models
    if user_role == "administrator" or "*" in user_models:
        return True, "administrator_all_models"
    
    # Check if requested model is in user's allowed models list
    if requested_model in user_models:
        return True, f"user_{user_info.get('user', 'unknown')}"
    
    # Check if any user model matches via alias
    for um in user_models:
        if um in settings.models_available:
            model_info = settings.models_available[um]
            # Check exact match or alias match
            if (
                requested_model == um
                or requested_model.lower() == model_info.get("alias", "").lower()
                or requested_model == model_info.get("alias", "")
            ):
                return True, "model_alias_match"
    
    # Access denied - generate reason
    available_models = ", ".join(user_models)
    reason = f"模型 {requested_model} 超出访问权限。可用模型: {available_models}"
    
    return False, "denied"


# ============================================================================
# 📝 Audit Logging
# ============================================================================

def audit_log(
    event: str,
    user_id: str,
    user_role: str,
    model_requested: Optional[str] = None,
    access_granted: bool = False,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    """📝 Log authentication and authorization events for audit purposes.
    
    Creates a structured audit log entry that can be used for:
    - Compliance and regulatory requirements
    - Security monitoring and intrusion detection
    - Usage analytics and pattern detection
    - Debugging and troubleshooting
    
    Args:
        event: Event type/name
        user_id: Identifier of the authenticated user
        user_role: Role of the authenticated user
        model_requested: Model that was requested (if applicable)
        access_granted: Whether access was granted or denied
        details: Additional contextual information
    """
    # Build log entry
    log_entry = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "event": event,
        "user_id": user_id,
        "user_role": user_role,
        "model_requested": model_requested,
        "access_granted": access_granted,
        "details": details or {},
    }
    
    # Log at appropriate level
    if access_granted:
        logger.info(f"审计日志: {json.dumps(log_entry, ensure_ascii=False)}")
    else:
        logger.warning(f"访问被拒绝: {json.dumps(log_entry, ensure_ascii=False)}")


# ============================================================================
# 🎯 Export Public API
# ============================================================================

__all__ = [
    "verify_api_key",
    "verify_jwt_token",
    "authenticate_with_token",
    "get_current_user",
    "check_model_access",
    "audit_log",
    "bearer_scheme",
    "api_key_scheme",
]