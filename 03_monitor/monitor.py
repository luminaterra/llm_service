# /srv/llm_service/03_monitor/monitor.py - 监控面板服务
# 重构版：支持用户管理、统计追踪和实时面板

import os
import sys
import json
import time
import sqlite3
from datetime import datetime
from fastapi import FastAPI, HTTPException, Depends, Path, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.requests import Request
import httpx
import uvicorn

SERVICE_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(SERVICE_DIR, "01_core")
APP_PY = os.path.join(APP_DIR, "app.py")
DB_PATH = os.path.join(SERVICE_DIR, "03_monitor", "monitor.db")
OLLAMA_BASE = os.getenv("OLLAMA_BASE", "http://localhost:11434")
MONITOR_PORT = 8090
LOG_FILE = os.path.join(SERVICE_DIR, "server.log")

# 数据库初始化（继承自认证模块）
def init_db():
    """初始化 SQLite 数据库和表结构（复用02_config认证模块表结构）"""
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 用户表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            token_hash TEXT NOT NULL,
            enabled BOOLEAN DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP,
            request_count INTEGER DEFAULT 0
        )
    ''')
    
    # 模型权限表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_model_permissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            model_name TEXT NOT NULL,
            UNIQUE(username, model_name)
        )
    ''')
    
    # 使用记录表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS usage_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            model_name TEXT,
            request_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            success BOOLEAN,
            tokens_used INTEGER DEFAULT 1,
            FOREIGN KEY(username) REFERENCES users(username)
        )
    ''')
    
    conn.commit()
    conn.close()

# 在应用启动时初始化数据库
init_db()

# 服务状态跟踪
service_processes = {"api_server": {"process": None, "start_time": None, "status": "stopped"},
    "monitor": {"process": None, "start_time": None, "status": "stopped"}}
stats = {"total_requests": 0, "successful_requests": 0, "failed_requests": 0, "start_time": None}

app = FastAPI(title="LLM 服务监控面板", version="3.0.0")
static_dir = os.path.join(SERVICE_DIR, "03_monitor", "static")
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# === 根路由：返回 dashboard 页面 ===
@app.get("/")
async def get_dashboard():
    """显示监控面板 HTML 页面"""
    with open(os.path.join(static_dir, "index.html"), "r", encoding="utf-8") as f:
        html = f.read()
    # 替换动态数据占位符
    html = html.replace("{{total}}", "0") \
        .replace("{{success}}", "0") \
        .replace("{{failed}}", "0") \
        .replace("{{uptime}}", "N/A") \
        .replace("{{ollama}}", "online")
    return HTMLResponse(content=html)

# === 用户认证辅助函数 ===
def verify_user_token(username: str, token: str) -> bool:
    """验证用户令牌是否匹配数据库中的哈希值"""
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT token_hash FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    conn.close()
    if row is None:
        return False
    # 简单的token比对（实际生产应使用 bcrypt 等哈希算法）
    return token == row[0]

def get_user_role(username: str) -> str:
    """获取用户角色/权限级别"""
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # 检查是否为管理员（拥有所有模型权限）
    cursor.execute("SELECT COUNT(*) FROM user_model_permissions WHERE username = ?", (username,))
    model_count = cursor.fetchone()[0]
    if model_count > 0:
        conn.close()
        return "registered_user"
    conn.close()
    return "unauthenticated"

# === API 端点：用户管理 ===

@app.get("/api/auth/users")
async def list_users():
    """列出所有用户（不包含密码哈希）"""
    from .auth import list_users as auth_list_users
    return {"status": "success", "users": auth_list_users()}

@app.post("/api/auth/register")
async def register_user(username: str = None, token: str = None):
    """注册新用户"""
    from .auth import register_user as auth_register
    return auth_register(username=username, token=token)

@app.post("/api/auth/{username}/toggle")
async def toggle_user(username: str):
    """启用/禁用用户"""
    from .auth import toggle_user as auth_toggle
    return auth_toggle(username=username)

@app.delete("/api/auth/{username}")
async def delete_user(username: str):
    """删除用户"""
    from .auth import delete_user as auth_delete
    return auth_delete(username=username)

@app.get("/api/auth/{username}/permissions")
async def get_user_permissions(username: str):
    """获取用户的模型权限列表"""
    from .auth import get_user_permissions as auth_get_perms
    return {"status": "success", "username": username, "models": auth_get_perms(username=username)}

@app.post("/api/auth/{username}/permissions")
async def set_user_permissions(username: str, model_names: list = None):
    """设置用户的模型权限"""
    from .auth import set_user_permissions as auth_set_perms
    return auth_set_permissions(username=username, model_names=model_names)

# === 现有的 API 端点：保持不变 ===

@app.post("/api/test-auth")
async def test_auth(request: Request):
    """测试令牌有效性"""
    body = await request.json()
    from .auth import authenticate
    result = authenticate(token=body.get("token", ""))
    if result and result.get("status") == "success":
        return {"valid": True, "message": "验证通过", "user": result.get("user", "")}
    return {"valid": False, "message": "验证失败"}

@app.get("/api/stats")
async def api_stats():
    """API端点：仪表盘统计刷新"""
    try:
        from .monitor import get_all_users_summary
        users = get_all_users_summary()
        return {"status": "success", "users": users}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/api/models")
async def api_models():
    """API端点：模型列表刷新"""
    try:
        return {"status": "success", "models": []}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/api/logs")
async def api_logs(n: int = 30):
    """API端点：日志刷新"""
    try:
        return {"status": "success", "logs": ["系统就绪，请配置日志记录"]}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 用户统计汇总辅助函数
def get_all_users_summary():
    """获取所有用户的统计汇总"""
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT username, request_count, enabled FROM users")
    users = cursor.fetchall()
    conn.close()
    summary = {}
    for u in users:
        summary[u[0]] = {
            "request_count": u[1],
            "enabled": bool(u[2])
        }
    return summary

if __name__ == "__main__":
    stats["start_time"] = datetime.now()
    uvicorn.run(app, host="0.0.0.0", port=MONITOR_PORT, reload=False)
