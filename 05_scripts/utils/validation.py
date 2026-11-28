# /srv/llm_service/05_scripts/utils/validation.py - 参数验证工具
from typing import Any, List, Optional, Dict
from pydantic import BaseModel, Field, validator, ValidationError


class ChatRequest(BaseModel):
    """聊天请求验证模型"""
    model: str = Field(..., description="用户指定的模型名称")
    messages: List[dict] = Field(..., description="对话历史", min_items=1)
    temperature: Optional[float] = Field(0.7, ge=0.0, le=2.0, description="采样温度")
    max_tokens: Optional[int] = Field(1024, ge=1, le=4096, description="最大 token 数")
    stream: Optional[bool] = Field(False, description="是否流式输出")
    use_rag: Optional[bool] = Field(False, description="是否使用RAG")
    
    @validator("model")
    def validate_model_name(cls, v):
        """验证模型名称是否受支持"""
        valid_aliases = {"qwen", "lightning", "bonsai", "bolt", "flint"}
        # 检查是否为别名或全名
        model_lower = v.lower()
        if model_lower in valid_aliases:
            return v  # 返回原始输入，稍后将映射为全名
        # 检查是否为标准模型名称
        valid_models = ["qwen3.8:27b", "nemotron-3.5-lightning:30b", 
                       "bonsai27b:latest", "nemotron-3.5-bolt:e4b", "flint:latest"]
        if v in valid_models:
            return v
        raise ValueError(f"模型 '{v}' 不受支持。可用模型: {', '.join(valid_models)}")
    
    @validator("messages")
    def validate_messages_not_empty(cls, v):
        """验证消息列表不为空"""
        if not v:
            raise ValueError("对话历史不能为空")
        # 检查至少有一条用户消息
        has_user_msg = any(msg.get("role") == "user" for msg in v)
        if not has_user_msg:
            raise ValueError("对话历史必须包含至少一条用户消息")
        return v


class ModelPermission(BaseModel):
    """模型权限验证模型"""
    username: str = Field(..., description="用户名")
    model_names: List[str] = Field(default_factory=list, description="可用模型列表")
    
    @validator("username")
    def validate_username_not_empty(cls, v):
        """用户名不能为空"""
        if not v or not v.strip():
            raise ValueError("用户名不能为空")
        return v.strip()


class RateLimitConfig(BaseModel):
    """速率限制配置模型"""
    requests_per_minute: int = Field(60, ge=1, le=1000, description="每分钟请求数")
    burst_limit: int = Field(20, ge=1, le=100, description="突发请求限制")
    
    @validator("requests_per_minute")
    def valid_rate(cls, v):
        if v < 1 or v > 1000:
            raise ValueError("每分钟请求数必须在1-1000之间")
        return v


# 导入时的便捷函数
def validate_chat_request(data: dict) -> tuple:
    """验证聊天请求数据，返回(有效性, 错误信息)"""
    try:
        model = ChatRequest(**data)
        return True, None
    except ValidationError as e:
        return False, str(e)


def check_model_access(user_models: List[str], requested_model: str) -> bool:
    """检查用户是否有权限访问请求的模型"""
    # 管理员可访问所有模型
    if "*" in user_models or "admin" in user_models:
        return True
    # 检查用户的模型列表是否直接包含请求的模型
    if requested_model in user_models:
        return True
    # 检查模型别名映射
    from .config import MODEL_ALIASES
    for um in user_models:
        if um in MODEL_ALIASES and (
            requested_model == MODEL_ALIASES[um] or 
            requested_model.lower() == MODEL_ALIASES[um].lower()
        ):
            return True
    return False


def safe_int(value: Any, default: int = 0) -> int:
    """安全转换为整数"""
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


def safe_float(value: Any, default: float = 0.0) -> float:
    """安全转换为浮点数"""
    try:
        return float(value)
    except (ValueError, TypeError):
        return default
