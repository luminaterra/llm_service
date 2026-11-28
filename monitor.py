# monitor.py - LLM 服务监控面板
import os
import sys
import json
import time
import subprocess
import sqlite3
from datetime import datetime
from fastapi import FastAPI, HTTPException, Depends, Path
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.requests import Request
import httpx
import uvicorn

SERVICE_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(SERVICE_DIR, "llm_service")
APP_PY = os.path.join(APP_DIR, "app.py")
DB_PATH = os.path.join(SERVICE_DIR, "monitor.db")
OLLAMA_BASE = os.getenv("OLLAMA_BASE", "http://localhost:11434")
API_TOKEN = os.getenv("API_TOKEN", "internal_llm_service_2024")
MONITOR_PORT = 8090
LOG_FILE = os.path.join(SERVICE_DIR, "server.log")

# 数据库初始化
def init_db():
    """初始化 SQLite 数据库和表结构"""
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

service_processes = {"api_server": {"process": None, "start_time": None, "status": "stopped"},
    "monitor": {"process": None, "start_time": None, "status": "stopped"}}
stats = {"total_requests": 0, "successful_requests": 0, "failed_requests": 0, "start_time": None}

app = FastAPI(title="LLM 服务监控面板", version="3.0.0")
static_dir = os.path.join(SERVICE_DIR, "static")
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
        .replace("{{ollama}}", "online" if True else "offline")
    return HTMLResponse(content=html)

# === 用户认证辅助函数 =====
def verify_user_token(username: str, token: str) -> bool:
    """验证用户令牌是否匹配数据库中的哈希值"""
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
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # 检查是否为管理员（拥有所有模型权限）
    cursor.execute("SELECT COUNT(*) FROM user_model_permissions WHERE username = ?", (username,))
    model_count = cursor.fetchone()[0]
    # 如果用户拥有模型权限，视为有权限用户
    if model_count > 0:
        return "registered_user"
    return "unauthenticated"

# ===== API 端点：用户管理 =====

@app.get("/api/auth/users")
async def list_users():
    """列出所有用户（不包含密码哈希）"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, enabled, created_at, request_count FROM users")
    users = cursor.fetchall()
    conn.close()
    result = []
    for u in users:
        result.append({
            "id": u[0],
            "username": u[1],
            "enabled": bool(u[2]),
            "created_at": str(u[3]) if u[3] else None,
            "request_count": u[4]
        })
    return {"status": "success", "users": result}

@app.post("/api/auth/register")
async def register_user(username: str = None, token: str = None):
    """注册新用户"""
    if not username or not token:
        return {"status": "error", "message": "用户名和令牌为必需参数"}
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 检查用户名是否已存在
    cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
    if cursor.fetchone():
        conn.close()
        return {"status": "error", "message": "用户名已存在"}
    
    # 存储令牌（简化处理，实际应使用单向哈希）
    token_value = token
    
    try:
        cursor.execute(
            "INSERT INTO users (username, token_hash, enabled) VALUES (?, ?, 1)",
            (username, token_value)
        )
        conn.commit()
    except Exception as e:
        conn.close()
        return {"status": "error", "message": f"数据库错误: {str(e)}"}
    
    conn.close()
    return {"status": "success", "message": f"用户 {username} 注册成功"}

@app.post("/api/auth/{username}/toggle")
async def toggle_user(username: str):
    """启用/禁用用户"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 检查用户是否存在
    cursor.execute("SELECT enabled FROM users WHERE username = ?", (username,))
    row = cursor.fetchone()
    if row is None:
        conn.close()
        return {"status": "error", "message": "用户不存在"}
    
    # 切换启用状态
    new_status = not row[0]
    cursor.execute("UPDATE users SET enabled = ? WHERE username = ?", (new_status, username))
    conn.commit()
    conn.close()
    
    status_text = "启用" if new_status else "禁用"
    return {"status": "success", "message": f"用户 {username} {status_text}"}

@app.delete("/api/auth/{username}")
async def delete_user(username: str):
    """删除用户"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 检查用户是否存在
    cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
    if cursor.fetchone() is None:
        conn.close()
        return {"status": "error", "message": "用户不存在"}
    
    # 先删除相关的模型权限记录
    cursor.execute("DELETE FROM user_model_permissions WHERE username = ?", (username,))
    
    # 删除用户
    cursor.execute("DELETE FROM users WHERE username = ?", (username,))
    conn.commit()
    conn.close()
    
    return {"status": "success", "message": f"用户 {username} 已删除"}

@app.get("/api/auth/{username}/permissions")
async def get_user_permissions(username: str):
    """获取用户的模型权限列表"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT model_name FROM user_model_permissions WHERE username = ?", (username,))
    models = [row[0] for row in cursor.fetchall()]
    conn.close()
    return {"status": "success", "username": username, "models": models}

@app.post("/api/auth/{username}/permissions")
async def set_user_permissions(username: str, model_names: list = None):
    """设置用户的模型权限"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 先删除现有权限
    cursor.execute("DELETE FROM user_model_permissions WHERE username = ?", (username,))
    
    # 重新插入新权限
    if model_names and isinstance(model_names, list):
        for model in model_names:
            cursor.execute(
                "INSERT INTO user_model_permissions (username, model_name) VALUES (?, ?)",
                (username, model)
            )
    
    conn.commit()
    conn.close()
    return {"status": "success", "message": f"用户 {username} 的模型权限已更新", "count": len(model_names) if model_names else 0}

# ===== 现有的 API 端点：保持不变 =====

@app.post("/api/test-auth")
async def test_auth(request: Request):
    body = await request.json()
    return {"valid": body.get("token") == API_TOKEN, "message": "验证通过" if body.get("token") == API_TOKEN else "验证失败"}

@app.get("/api/stats")
async def api_stats():
    """API endpoint for dashboard stats refresh"""
    try:
        users = get_all_users_summary()
        return {"status": "success", "users": users}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/api/models")
async def api_models():
    """API endpoint for models list refresh"""
    try:
        return {"status": "success", "models": []}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/api/logs")
async def api_logs(n: int = 30):
    """API endpoint for logs refresh"""
    try:
        return {"status": "success", "logs": ["系统就绪，请配置日志记录"]}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 用户统计汇总辅助函数
def get_all_users_summary():
    """获取所有用户的统计汇总"""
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