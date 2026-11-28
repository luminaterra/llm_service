# /srv/llm_service/02_config/auth.py - 增强版用户认证模块
# 支持13人局域网部署的用户注册、令牌管理和权限控制

import sqlite3
import os
import secrets
import hashlib
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

# 数据库路径
DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "03_monitor", "monitor.db")

# 令牌有效期(天)
TOKEN_EXPIRY_DAYS = 30

# 密码哈希
def hash_token(token: str) -> str:
    """对令牌进行哈希处理以提高安全性"""
    return hashlib.sha256(token.encode('utf-8')).hexdigest()

def init_auth_db():
    """初始化认证数据库表"""
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 用户表 - 新增字段：full_name, email
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            token_hash TEXT NOT NULL,
            full_name TEXT,
            email TEXT,
            enabled BOOLEAN DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP,
            request_count INTEGER DEFAULT 0
        )
    ''')
    
    # 用户模型权限表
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
    print("✓ 认证数据库表初始化完成")

def register_user(username: str, full_name: str, email: str, 
                  models: List[str] = None) -> Dict[str, Any]:
    """注册新用户，自动生成唯一令牌并记录权限"""
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 检查用户名是否已存在
    cursor.execute("SELECT id FROM users WHERE username = ?", (username,))
    if cursor.fetchone():
        conn.close()
        return {"status": "error", "message": "用户名已存在"}
    
    # 生成唯一令牌
    token = secrets.token_urlsafe(32)
    token_hash = hash_token(token)
    
    # 插入用户记录
    cursor.execute('''
        INSERT INTO users (username, token_hash, full_name, email, enabled) 
        VALUES (?, ?, ?, ?, 1)
    ''', (username, token_hash, full_name, email))
    
    # 插入模型权限
    if models and isinstance(models, list):
        for model in models:
            cursor.execute('''
                INSERT INTO user_model_permissions (username, model_name) 
                VALUES (?, ?)
            ''', (username, model))
    
    conn.commit()
    conn.close()
    
    return {
        "status": "success", 
        "message": f"用户 {username} 注册成功",
        "token": token,  # 仅在注册时返回一次，建议保存
        "expires_at": (datetime.now() + timedelta(days=TOKEN_EXPIRY_DAYS)).strftime("%Y-%m-%d")
    }

def authenticate(token: str) -> Optional[Dict[str, Any]]:
    """基于令牌验证用户，返回用户信息和模型权限"""
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 验证令牌哈希
    token_hash = hash_token(token)
    cursor.execute("SELECT id, username, token_hash, enabled, full_name, email FROM users WHERE token_hash = ?", (token_hash,))
    row = cursor.fetchone()
    
    if row is None:
        conn.close()
        return None
    
    # 检查用户是否启用
    if not row[3]:  # enabled
        conn.close()
        return {"status": "disabled", "message": "用户已被禁用"}
    
    username = row[1]
    
    # 获取用户的模型权限
    cursor.execute("SELECT model_name FROM user_model_permissions WHERE username = ?", (username,))
    models = [r[0] for r in cursor.fetchall()]
    
    # 更新最后登录时间和请求计数
    cursor.execute('''
        UPDATE users SET last_login = CURRENT_TIMESTAMP, request_count = request_count + 1 WHERE username = ?
    ''', (username,))
    conn.commit()
    conn.close()
    
    return {
        "status": "success",
        "user": username,
        "full_name": row[4] or username,
        "email": row[5] or "",
        "role": "registered_user",
        "models": models if models else ["qwen3.8:27b"],  # 默认模型
        "is_authenticated": True
    }

def get_user_role(username: str) -> str:
    """获取用户角色/权限级别"""
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 检查是否为管理员（拥有所有模型权限）
    cursor.execute("SELECT COUNT(*) FROM user_model_permissions WHERE username = ?", (username,))
    model_count = cursor.fetchone()[0]
    
    # 如果用户拥有模型权限，视为有权限用户
    if model_count > 0:
        conn.close()
        return "registered_user"
    
    conn.close()
    return "unauthenticated"

def get_user_permissions(username: str) -> List[str]:
    """获取用户的模型权限列表"""
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute("SELECT model_name FROM user_model_permissions WHERE username = ?", (username,))
    models = [row[0] for row in cursor.fetchall()]
    conn.close()
    return models

def set_user_permissions(username: str, model_names: list) -> Dict[str, Any]:
    """设置用户的模型权限（删除旧权限并重新插入新权限）"""
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 先删除现有权限
    cursor.execute("DELETE FROM user_model_permissions WHERE username = ?", (username,))
    
    # 重新插入新权限
    if model_names and isinstance(model_names, list):
        for model in model_names:
            cursor.execute('''
                INSERT INTO user_model_permissions (username, model_name) VALUES (?, ?)
            ''', (username, model))
    
    conn.commit()
    conn.close()
    
    return {
        "status": "success",
        "message": f"用户 {username} 的模型权限已更新",
        "count": len(model_names) if model_names else 0
    }

def list_users() -> List[Dict[str, Any]]:
    """列出所有已注册用户（不含密码哈希）"""
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, username, full_name, email, enabled, created_at, request_count FROM users")
    users = cursor.fetchall()
    conn.close()
    
    result = []
    for u in users:
        result.append({
            "id": u[0],
            "username": u[1],
            "full_name": u[2] or "",
            "email": u[3] or "",
            "enabled": bool(u[4]),
            "created_at": str(u[5]) if u[5] else None,
            "request_count": u[6]
        })
    return result

def toggle_user(username: str) -> Dict[str, Any]:
    """启用/禁用用户"""
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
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

def delete_user(username: str) -> Dict[str, Any]:
    """删除用户"""
    import sqlite3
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
