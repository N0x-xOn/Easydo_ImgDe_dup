"""
配置文件 - 管理数据库连接和系统参数
"""
import os
import json
from typing import Optional
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# 数据库连接配置
DATABASE_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'port': int(os.getenv('DB_PORT', '5432')),
    'database': os.getenv('DB_NAME', 'image_dedup'),
    'user': os.getenv('DB_USER', 'postgres'),
    'password': os.getenv('DB_PASSWORD', 'password')
}

# 图片处理配置
IMAGE_CONFIG = {
    # 相似度阈值 (0.90 对应余弦距离 0.10)
    'similarity_threshold': 0.90,
    'cosine_distance_threshold': 0.1,
    
    # 图片标准化参数
    'max_image_size': (1024, 1024),  # 最大尺寸限制
    'jpeg_quality': 90,  # JPEG 压缩质量
    
    # 特征向量维度
    'vector_dimension': 1024
}

# 存储配置
STORAGE_CONFIG = {
    # 图片存储根目录
    'storage_root': Path(os.getenv('STORAGE_ROOT', './storage')),
    
    # 存储路径模板: storage/{id[:2]}/{id[2:4]}/{id}.jpg
    'path_template': '{prefix2}/{prefix4}/{filename}'
}

# 确保存储目录存在
STORAGE_CONFIG['storage_root'].mkdir(parents=True, exist_ok=True)

# API 配置
API_CONFIG = {
    'host': os.getenv('API_HOST', '0.0.0.0'),
    'port': int(os.getenv('API_PORT', '8000')),
    'debug': os.getenv('DEBUG', 'false').lower() == 'true'
}

def get_storage_path(image_id: str) -> Path:
    """
    根据图片ID生成存储路径
    
    Args:
        image_id: 图片的SHA-256哈希ID
        
    Returns:
        完整的存储路径
    """
    prefix2 = image_id[:2]
    prefix4 = image_id[2:4]
    filename = f"{image_id}.jpg"
    
    relative_path = STORAGE_CONFIG['path_template'].format(
        prefix2=prefix2,
        prefix4=prefix4,
        filename=filename
    )
    
    return STORAGE_CONFIG['storage_root'] / relative_path

def ensure_storage_dir(image_id: str) -> Path:
    """
    确保存储目录存在，并返回完整路径
    
    Args:
        image_id: 图片的SHA-256哈希ID
        
    Returns:
        完整的存储路径
    """
    storage_path = get_storage_path(image_id)
    storage_path.parent.mkdir(parents=True, exist_ok=True)
    return storage_path