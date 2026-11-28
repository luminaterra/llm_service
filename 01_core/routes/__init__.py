# /srv/llm_service/01_core/routes/ - API路由模块
# 所有API端点的模块化实现

from fastapi import APIRouter, HTTPException, Depends, Header
from typing import Optional, List, Dict, Any
import httpx
import json

router = APIRouter(prefix="/v1", tags=["LLM Service"])

# 导入配置和认证
from ..config import *
from ..auth import authenticate, get_user_role, get_user_permissions


# === 聊天完成端点 ===
@router.post("/chat/completions", response_model=dict)
async def chat_completion(
    request: dict,
    authorization: Optional[str] = Header(None)
):
    """
    兼容 OpenAI 格式的聊天完成接口
    包含基于用户权限的模型访问控制和 RAG 支持。
    """
    try:
        # 1. 解析请求
        model = request.get("model", DEFAULT_MODEL)
        messages = request.get("messages", [])
        temperature = request.get("temperature", 0.7)
        max_tokens = request.get("max_tokens", 1024)
        stream = request.get("stream", False)
        use_rag = request.get("use_rag", False)
        
        # 2. 身份验证
        user_info = None
        if authorization and authorization.startswith("Bearer "):
            token = authorization[7:]  # 去掉 "Bearer " 前缀
            user_info = authenticate(token=token)
            if not user_info or user_info.get("status") != "success":
                raise HTTPException(
                    status_code=403,
                    detail=f"无效令牌。可用令牌: API_TOKEN 或已注册用户令牌"
                )
        
        # 3. 模型权限检查
        # 管理员(或拥有*权限)可访问所有模型
        if user_info:
            models_allowed = user_info.get("models", [])
            if not check_model_access(models_allowed, model):
                raise HTTPException(
                    status_code=403,
                    detail=f"模型 '{model}' 超出您的访问权限。您可用的模型: {', '.join(models_allowed[:3])}..."
                )
        else:
            # 无认证情况下的默认行为（兼容原有配置）
            if model not in MODELS_AVAILABLE and model not in MODEL_ALIASES.values():
                raise HTTPException(
                    status_code=400,
                    detail=f"模型 '{model}' 不存在。可用模型: {', '.join(list(MODELS_AVAILABLE.keys())[:3])}..."
                )
        
        # 4. 确定实际使用的模型
        actual_model = model
        # 别名映射
        from ..config import MODEL_ALIASES
        for alias, full_name in MODEL_ALIASES.items():
            if model_lower := model.lower():
                if model_lower == alias.lower():
                    actual_model = full_name
                    break
        
        # 5. 转发到 Ollama 后端
        async with httpx.AsyncClient(timeout=120.0) as client:
            payload = {
                "model": actual_model,
                "messages": messages,
                "stream": stream
            }
            # 移除None值
            payload = {k: v for k, v in payload.items() if v is not None}
            
            try:
                resp = await client.post(
                    f"{OLLAMA_BASE}/api/chat",
                    json=payload
                )
                resp.raise_for_status()
                result = resp.json()
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 404:
                    model_info = MODELS_AVAILABLE.get(model, {"size_gb": "unknown", "desc": ""})
                    raise HTTPException(
                        status_code=400,
                        detail=f"模型 '{model}' 不存在。可用模型: {', '.join(list(MODELS_AVAILABLE.keys())[:3])}..., 或使用 'ollama pull {model}' 下载"
                    )
                raise HTTPException(status_code=502, detail="Ollama 服务错误")
            except Exception as e:
                raise HTTPException(status_code=502, detail=f"连接 Ollama 失败: {str(e)}")
        
        # 6. 处理错误结果
        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        
        # 7. RAG 处理
        rag_result = {}
        if use_rag and RAG_CONFIG.get("enabled", False):
            from ..04_rag.rag_system import rag_system
            rag_result = rag_system.query_with_rag(
                question=messages[-1].get("content", "") if messages else "",
                model=actual_model
            )
        
        # 8. 组合上下文到响应
        # 提取回复内容
        reply_content = ""
        if "message" in result:
            msg = result.get("message", {})
            reply_content = msg.get("content", "")
            if isinstance(reply_content, list):
                reply_content = " ".join(str(item) for item in reply_content)
        
        # 9. 构建最终返回格式
        response = {
            "id": f"chatcmpl-{id(time.time()) % 10000:04d}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": actual_model,
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": msg.get("role", "assistant") if 'msg' in dir() else "assistant",
                        "content": reply_content,
                        "finish_reason": "stop"
                    },
                    "finish_reason": "stop"
                }
            ],
            "usage": {
                "prompt_tokens": result.get("usage", {}).get("prompt_tokens", 0),
                "completion_tokens": result.get("usage", {}).get("eval_count", 0),
                "total_tokens": result.get("usage", {}).get("prompt_eval_count", 0) + result.get("usage", {}).get("eval_count", 0)
            },
            "rag_info": rag_result if rag_result else None
        }
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"内部服务错误: {str(e)}")


# === 模型列表端点 ===
@router.get("/models")
async def list_models():
    """列出已配置的模型"""
    models_data = []
    for model_name, info in MODELS_AVAILABLE.items():
        models_data.append({
            "id": model_name,
            "object": "model",
            "created": 0,
            "owned_by": "local",
            "description": info.get("desc", "")
        })
    # 别名也作为模型选项返回
    from ..config import MODEL_ALIASES
    for alias, full_name in MODEL_ALIASES.items():
        if full_name not in [m["id"] for m in models_data]:
            models_data.append({
                "id": full_name,
                "object": "model",
                "created": 0,
                "owned_by": "local",
                "description": f"模型别名: {alias}"
            })
    return {"status": "success", "data": models_data}


# === 健康检查端点 ===
@router.get("/health")
async def health_check():
    """健康检查端点"""
    ollama_status = "ok"
    try:
        import httpx
        resp = httpx.get(f"{OLLAMA_BASE}/api/tags", timeout=5.0)
        ollama_status = "ok" if resp.status_code == 200 else "degraded"
    except Exception:
        ollama_status = "unreachable"
    
    # 硬件信息
    from ..05_scripts.utils.hardware import detect_hardware
    hw_info = detect_hardware()
    
    return {
        "status": ollama_status,
        "ollama_connected": ollama_status == "ok",
        "model_count": len(MODELS_AVAILABLE),
        "server_info": {
            "cpu": hw_info.get("cpu", "Unknown"),
            "gpu": hw_info.get("gpu_nvidia", "Unknown"),
            "ram_gb": hw_info.get("ram_gb", 0)
        }
    }


# === RAG 端点 ===
@router.post("/rag/initialize")
async def rag_initialize():
    """初始化 RAG 系统"""
    from ..04_rag.rag_system import rag_system
    rag_system.initialize()
    return {"status": "initialized", "documents_count": len(rag_system.documents) if rag_system.documents else 0}

@router.post("/rag/retrieve")
async def rag_retrieve(request: dict):
    """检索相关文档"""
    query = request.get("query", "")
    top_k = request.get("top_k", RAG_CONFIG.get("retrieval_top_k", 5))
    from ..04_rag.rag_system import rag_system
    results = rag_system.retrieve(query, top_k)
    return {"results": results, "query": query}

@router.post("/rag/query")
async def rag_query(request: dict):
    """RAG 聊天查询"""
    question = request.get("question", "")
    model = request.get("model", DEFAULT_MODEL)
    from ..04_rag.rag_system import rag_system
    result = rag_system.query_with_rag(question, model)
    return result


# === 配置端点 ===
@app.get("/config")
async def get_config():
    """获取服务配置信息"""
    from ..02_config import config as config_module
    return {
        "hardware": {
            "cpu": "Unknown",  # 将在运行时填充
            "gpu": "Unknown",
            "ram_gb": 0
        },
        "models": {
            k: {"size_gb": v.get("size_gb", "unknown"), "desc": v.get("desc", "")} 
            for k, v in MODELS_AVAILABLE.items()
        },
        "rag_config": RAG_CONFIG,
        "default_model": DEFAULT_MODEL,
        "api_token": "***配置中***" if API_TOKEN else "未配置"
    }


# 在模块级别加载模型可用性信息
# 从原始 app.py 中迁移
try:
    from .. import MODELS_AVAILABLE as _MODELS_AVAILABLE
    from .. import MODEL_ALIASES as _MODEL_ALIASES
    from .. import DEFAULT_MODEL as _DEFAULT_MODEL
    from .. import RAG_CONFIG as _RAG_CONFIG
    from .. import OLLAMA_BASE as _OLLAMA_BASE
    from .. import API_TOKEN as _API_TOKEN
except ImportError:
    # 如果直接运行此模块，使用默认值
    _MODELS_AVAILABLE = {
        "qwen3.8:27b": {"size_gb": 17, "alias": "qwen", "desc": "Qwen 3 8K - 中文最强，推荐量化Q3_K_M"},
        "nemotron-3.5-lightning:30b": {"size_gb": 25, "alias": "lightning", "desc": "NVIDIA Lightning - 极速模型，建议Q3_K_M + CPU offload"},
        "bonsai27b:latest": {"size_gb": 7.7, "alias": "bonsai", "desc": "精简版 27B - 轻量，默认Q4_K_M"},
        "nemotron-3.5-bolt:e4b": {"size_gb": 7.9, "alias": "bolt", "desc": "NVIDIA Bolt - 极致轻量，可Q4_K_M直接运行"},
        "flint:latest": {"size_gb": 22, "alias": "flint", "desc": "未知类型模型"}
    }
    _MODEL_ALIASES = {"qwen": "qwen3.8:27b", "lightning": "nemotron-3.5-lightning:30b", 
                     "bonsai": "bonsai27b:latest", "bolt": "nemotron-3.5-bolt:e4b", "flint": "flint:latest"}
    _DEFAULT_MODEL = "qwen3.8:27b"
    _RAG_CONFIG = {
        "enabled": False,
        "vector_db_path": "./04_rag/vector_index",
        "embedding_model": "nvidia/nvolveqa-5b-v2",
        "context_window": 32768,
        "retrieval_top_k": 5,
        "rerank": True,
        "chunk_size": 512,
        "chunk_overlap": 50
    }
    _OLLAMA_BASE = "http://localhost:11434"
    _API_TOKEN = ""

# 将导入的配置赋值到模块级别（确保可访问）
MODELS_AVAILABLE = _MODELS_AVAILABLE
MODEL_ALIASES = _MODEL_ALIASES
DEFAULT_MODEL = _DEFAULT_MODEL
RAG_CONFIG = _RAG_CONFIG
OLLAMA_BASE = _OLLAMA_BASE
API_TOKEN = _API_TOKEN
