# /srv/llm_service/config.py - 服务配置（基于您的环境）
# 项目要求：API 认证
# 请在生产环境中将以下令牌更改为安全的随机字符串

# === 安全与认证配置 ===
# 项目要求：API 认证
# 请在生产环境中将以下令牌更改为安全的随机字符串
API_TOKEN = ""  # 主管理员令牌 - 建议使用生成的安全令牌

# 附加用户令牌列表（可选，逗号分隔）
# 示例: VALID_TOKENS="user1-token,user2-token"
# 实际使用时请从数据库动态加载用户令牌
VALID_TOKENS = ""  # 用户令牌列表，实际使用时请配合数据库加载

# === 模型权限控制 ===
# 基于令牌的模型访问权限
# 格式: "令牌": [["可用模型1", "可用模型2"]]
# "admin": ["*"] 表示所有模型
# "user1": ["qwen3.8:27b", "bonsai27b:latest"] 表示仅这些模型
USER_MODEL_PERMISSIONS = {
    "admin": ["*"],  # 主令牌可访问所有模型
    # 普通用户权限将从 auth 模块/database 动态加载
}

# === 硬件与性能配置 ===
# 基于 RTX 5070 Laptop (8GB VRAM) + 64GB System RAM 的优化配置
SERVER_HOST = "0.0.0.0"  # 监听所有网卡，局域网其他电脑可通过 192.168.0.116:8080 访问
SERVER_PORT = 8080       # API 端口
DEFAULT_MODEL = "qwen3.8:27b"  # 默认模型（建议 Q3量化版本，在 8GB 显存上平衡质量和速度）

# 模型别名映射（用户输入别名自动对应全名）
MODEL_ALIASES = {
    "qwen": "qwen3.8:27b",
    "lightning": "nemotron-3.5-lightning:30b",
    "bonsai": "bonsai27b:latest", 
    "bolt": "nemotron-3.5-bolt:e4b",
    "flint": "flint:latest"
}

# === Ollama 后端 ===
OLLAMA_BASE = "http://localhost:11434"  # Ollama 后端地址

# 量化建议（针对 RTX 5070 8GB 的优化）
# Q3_K_M: 显存约 12GB（可接受，质量好）
# Q2_K: 显存约 8.5GB（更快，质量略降）
# 对于 8GB 显卡，建议使用 Q2_K 或 Q3_K_M 量化级别的模型
QUANTIZATION_RECOMMENDATION = {
    "qwen3.8:27b": "Q3_K_M",  # 最推荐，在 8GB 上的最佳平衡
    "bonsai27b:latest": "Q4_K_M",  # 轻量模型，默认量化足够
    "nemotron-3.5-bolt:e4b": "Q4_K_M"  # 最小模型
}

# === RAG 配置 ===
RAG_CONFIG = {
    "enabled": False,  # 是否启用 RAG，建议先验证基础服务再逐步启用
    "vector_db_path": "./04_rag/vector_index",  # 向量数据库路径
    "embedding_model": "nvidia/nvolveqa-5b-v2",  # 嵌入模型
    "context_window": 32768,  # 利用64GB RAM
    "retrieval_top_k": 5,  # 检索顶K个
    "rerank": True,  # 是否重排序
    "chunk_size": 512,  # 文档分块大小
    "chunk_overlap": 50  # 文档分块重叠
}

# === 服务配置 ===
# 限制局域网内部使用 (<10-13用户)
TOKEN_EXPIRY_DAYS = 30
MAX_CONCURRENT_USERS = 13  # 最大并发用户限制
RATE_LIMIT_PER_MINUTE = 60  # 每分钟请求限制
ENABLE_IP_WHITELIST = False  # 是否启用IP白名单（生产环境建议开启）
IP_WHITELIST = ["127.0.0.1", "::1"]  # IP白名单列表
