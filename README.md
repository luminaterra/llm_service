# LLM 内部服务项目

## 项目概述
基于 FastAPI + Ollama 的局域网内部 LLM API 服务，专为 <10 用户内部使用设计。

## 快速开始

### 1. 环境要求
- Windows 操作系统
- Python 3.11+
- GPU 显卡（推荐 RTX 3070 及以上）或 CPU 仅模式
- 已部署的 Ollama 后端

### 2. 目录结构
```
llm_service/
├── app.py              # 主 API 服务代码
├── requirements.txt    # Python 依赖
├── config.py           # 配置文件
└── start.bat         # Windows 一键启动脚本
```

### 3. 启动服务

#### 方法 A：使用启动脚本（推荐）
双击 `start.bat` 或在命令行运行：
```
start.bat
```

#### 方法 B：手动启动
1. 打开 PowerShell 或 CMD
2. 进入项目目录：
   ```
   cd C:\Users\viran\Luminaterra_World\llm_service
   ```
3. 运行服务：
   ```
   python app.py
   ```
   或：
   ```
   uvicorn app:app --host 0.0.0.0 --port 8080
   ```

### 4. 服务访问

#### API 端点
- **聊天完成**: `POST http://192.168.x.x:8080/v1/chat/completions`
- **列出模型**: `GET http://192.168.x.x:8080/v1/models`
- **健康检查**: `GET http://192.168.x.x:8080/health`

#### 示例请求
```bash
curl -X POST http://192.168.1.100:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "qwen3.8:27b",
    "messages": [{"role": "user", "content": "你好，请介绍一下 yourself"}],
    "temperature": 0.7
  }'
```

#### 使用 Python SDK
```python
from openai import OpenAI

client = OpenAI(
    base_url="http://192.168.1.100:8080/v1",
    api_key="sk-test"  # Ollama 不校验真实 API key
)

response = client.chat.completions.create(
    model="qwen3.8:27b",
    messages=[{"role": "user", "content": "解释什么是量子力"}],
    max_tokens=512
)
print(response.choices[0].message.content)
```

### 5. 模型使用说明

#### 您的模型列表：
- `qwen3.8:27b` (17GB) - **推荐默认**，中文能力最强
- `nemotron-3.5-lightning:30b` (25GB) - 极速模型
- `bonsai27b:latest` (7.7GB) - 轻量版
- `nemotron-3.5-bolt:e4b` (7.9GB) - 极致轻量
- `flint:latest` (22GB) - 特殊模型

#### 设置默认模型：
编辑 `config.py` 修改 `DEFAULT_MODEL` 变量，或在请求中指定 `model` 字段。

#### 量化等级说明：
在 Ollama 中运行这些模型时，建议使用以下量化等级：
- `Q5_K_M`：质量最好，显存约 9.3GB（适合 qwen3.8:27b）
- `Q4_K_M`：质量良好，显存约 7.5GB（节省显存）
- 默认量化：由 Ollama 自动选择

### 6. 认证配置（可选）

#### 无认证（默认）：
配置文件中留空 `API_TOKEN`，任何局域网用户可访问。

#### 令牌认证：
1. 设置 `API_TOKEN="***"` 在 `config.py`
2. 将令牌分享给授权用户：`VALID_TOKENS="***"`
3. 用户请求时需包含头：
   ```
   Authorization: Bearer ***
   ```

### 7. 故障排查

| 问题 | 可能原因 | 解决方案 |
|------|----------|----------|
| 连接超时 | Ollama 未运行 | 确保 `ollama serve` 已启动 |
| 模型不存在 | 用户指定未下载模型 | 使用 `ollama pull <模型名>` 下载 |
| 401 Unauthorized | 令牌错误 | 检查 `Authorization` header 是否正确 |
| 响应缓慢 | 量化等级过低或显存不足 | 升级到 `Q5_K_M` 或检查 GPU 显存 |
| CORS 错误 | 浏览器直接访问 | 在 `app.py` 中添加 CORS 中间件 |

### 8. 扩展与定制

#### 添加新模型：
在 `app.py` 的 `MODELS_AVAILABLE` 字典中添加新条目：
```python
MODELS_AVAILABLE["新模型名"] = {"size_gb": XX, "alias": "别名", "desc": "模型描述"}
```

#### 限制用户模型访问：
在 `app.py` 中修改 `USER_ROLES` 逻辑，根据用户身份限制可用模型。

#### 添加缓存：
可在后续版本中集成 Redis 缓存常见查询，降低成本。

## 联系与支持
如有问题，请检查服务器日志或运行 `python app.py` 查看详细错误信息。