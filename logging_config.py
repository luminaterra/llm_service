# /srv/llm_service/logging_config.py - 结构化日志配置模块
# 提供标准化的日志记录功能，支持文件轮转和多处输出

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

def setup_logging(
    log_level: str = "INFO",
    log_file: str = "server.log",
    max_bytes: int = 10485760,  # 10MB
    backup_count: int = 5,
    console_output: bool = True
):
    """
    结构化日志配置函数
    
    Args:
        log_level: 日志级别 (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: 日志文件路径
        max_bytes: 单个日志文件最大字节数 (默认10MB)
        backup_count: 保留的历史日志文件数量
        console_output: 是否输出到控制台
    """
    # 确保日志目录存在
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    
    # 创建格式化器 - 结构化日志格式
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s'
    )
    
    # 创建处理器列表
    handlers = []
    
    # 文件处理器 - 支持轮转
    file_handler = RotatingFileHandler(
        log_file, maxBytes=max_bytes, backupCount=backup_count
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(getattr(logging, log_level.upper()))
    handlers.append(file_handler)
    
    # 控制台处理器
    if console_output:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        console_handler.setLevel(getattr(logging, log_level.upper()))
        handlers.append(console_handler)
    
    # 配置根日志记录器
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper()))
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    for handler in handlers:
        root_logger.addHandler(handler)
    
    # 也配置应用模块日志记录器
    app_logger = logging.getLogger("llm_service")
    app_logger.setLevel(getattr(logging, log_level.upper()))
    app_logger.handlers = handlers
    
    return {
        "log_level": log_level,
        "log_file": str(log_path.absolute()),
        "handlers": len(handlers),
        "formatter": formatter._fmt if formatter._fmt else "standard"
    }

# 快速启动函数
def quick_start(log_file: str = "server.log"):
    """快速日志初始化，使用默认参数"""
    return setup_logging(log_file=log_file, log_level="INFO", max_bytes=10485760, backup_count=5)
