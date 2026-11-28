# /srv/llm_service/config.py - 服务配置（基于您的环境）

# === 安全与认证配置 ===
# 项目要求：API 认证
# 请在生产环境中将以下令牌更改为安全的随机字符串
API_TOKEN="internal_llm_service_2024"  # 主管理员令牌 (Bearer token)

# API Key authentication (alternative to Bearer tokens)
# Set API_KEY to a secret value to enable API key auth
# Users can then use either: Authorization: Bearer <token> OR X-API-Key: <key>
API_KEY = os.getenv("API_KEY", "")  # API key for auth (empty = disabled)

# 附加用户令牌列表（可选，逗号分隔）
# 示例: VALID_TOKENS="user1-token,user2-token"
VALID_TOKENS="user1-token,user2-token"  # 示例令牌，实际使用时请替换

# JWT 支持配置
# 启用 JWT 认证: JWT_ENABLED=true
# JWT 密钥用于验证签名
JWT_ENABLED = os.getenv("JWT_ENABLED", "false").lower() == "true"
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "super-secret-jwt-key-change-in-production")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")

# === 模型权限控制 ===
# 基于令牌的模型访问权限
# 格式: "令牌": ["可用模型1", "可用模型2"]
# "admin": ["*"] 表示所有模型
# "user1": ["qwen3.8:27b", "bonsai27b:latest"] 表示仅这些模型
USER_MODEL_PERMISSIONS = {
    "admin": ["*"],  # 主令牌可访问所有模型
    "user1": ["qwen3.8:27b", "bonsai27b:latest"],  # 普通用户权限
    "user2": ["qwen3.8:27b", "nemotron-3.5-bolt:e4b"]  # 受限用户权限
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