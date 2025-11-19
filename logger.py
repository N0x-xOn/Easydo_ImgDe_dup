"""
日志配置模块
提供访问日志和应用日志的双通道输出
"""
import logging
import sys
from datetime import datetime
from pathlib import Path
from logging.handlers import RotatingFileHandler, TimedRotatingFileHandler


# 创建日志目录
LOG_DIR = Path("logs")
LOG_DIR.mkdir(exist_ok=True)


def setup_access_logger():
    """
    配置访问日志
    - 输出到 access.log (info级别)
    - 输出到 access_error.log (error级别)
    - 同时输出到标准输出/错误输出
    """
    access_logger = logging.getLogger("access")
    access_logger.setLevel(logging.INFO)
    access_logger.propagate = False
    
    # 清除已有的handlers
    access_logger.handlers.clear()
    
    # 格式化器
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # 1. access.log - 记录所有访问日志 (带rotation, 10MB, 保留5个)
    access_file_handler = RotatingFileHandler(
        LOG_DIR / "access.log",
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5,
        encoding='utf-8'
    )
    access_file_handler.setLevel(logging.INFO)
    access_file_handler.setFormatter(formatter)
    access_logger.addHandler(access_file_handler)
    
    # 2. access_error.log - 只记录错误访问 (带rotation, 10MB, 保留5个)
    error_file_handler = RotatingFileHandler(
        LOG_DIR / "access_error.log",
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5,
        encoding='utf-8'
    )
    error_file_handler.setLevel(logging.ERROR)
    error_file_handler.setFormatter(formatter)
    access_logger.addHandler(error_file_handler)
    
    # 3. 标准输出 - info级别
    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setLevel(logging.INFO)
    stdout_handler.setFormatter(formatter)
    stdout_handler.addFilter(lambda record: record.levelno < logging.ERROR)
    access_logger.addHandler(stdout_handler)
    
    # 4. 错误输出 - error级别
    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setLevel(logging.ERROR)
    stderr_handler.setFormatter(formatter)
    access_logger.addHandler(stderr_handler)
    
    return access_logger


def setup_app_logger():
    """
    配置应用日志
    - 输出到 {日期}.log (按天切割)
    - 同时输出到标准输出/错误输出
    """
    app_logger = logging.getLogger("app")
    app_logger.setLevel(logging.DEBUG)
    app_logger.propagate = False
    
    # 清除已有的handlers
    app_logger.handlers.clear()
    
    # 格式化器
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # 1. 日期.log - 按天切割，保留30天
    today = datetime.now().strftime("%Y-%m-%d")
    date_file_handler = TimedRotatingFileHandler(
        LOG_DIR / f"{today}.log",
        when='midnight',
        interval=1,
        backupCount=30,
        encoding='utf-8'
    )
    date_file_handler.setLevel(logging.DEBUG)
    date_file_handler.setFormatter(formatter)
    date_file_handler.suffix = "%Y-%m-%d"  # 备份文件名格式
    app_logger.addHandler(date_file_handler)
    
    # 2. 标准输出 - info级别
    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setLevel(logging.INFO)
    stdout_handler.setFormatter(formatter)
    stdout_handler.addFilter(lambda record: record.levelno < logging.ERROR)
    app_logger.addHandler(stdout_handler)
    
    # 3. 错误输出 - error级别
    stderr_handler = logging.StreamHandler(sys.stderr)
    stderr_handler.setLevel(logging.ERROR)
    stderr_handler.setFormatter(formatter)
    app_logger.addHandler(stderr_handler)
    
    return app_logger


# 初始化日志器
access_logger = setup_access_logger()
app_logger = setup_app_logger()


def get_access_logger():
    """获取访问日志器"""
    return access_logger


def get_app_logger():
    """获取应用日志器"""
    return app_logger
