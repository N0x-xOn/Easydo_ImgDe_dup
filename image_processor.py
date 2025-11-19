"""
图片处理模块 - 处理图片标准化、哈希生成、特征向量提取
"""
from ctypes.wintypes import RGB
import hashlib
import os
import shutil
from io import BytesIO
from typing import List, Tuple
from pathlib import Path

import numpy as np
from PIL import Image
from imagededup.methods import CNN
from imagededup.utils.models import CustomModel
from imagededup.utils.models import ViT

from config import IMAGE_CONFIG, get_storage_path, ensure_storage_dir
from logger import get_app_logger

# 获取应用日志器
app_logger = get_app_logger()

custom_CNN_model = CustomModel(
    name=ViT.name,
    model=ViT().model,
    transform=ViT().transform,
)

class ImageProcessor:
    """图片处理器 - 负责图片的标准化、哈希计算和特征提取"""
    
    def __init__(self):
        """初始化图片处理器和CNN模型"""
        try:
            # 初始化 imagededup CNN 模型
            self.cnn_encoder = CNN(model_config=custom_CNN_model)
            app_logger.info("CNN特征提取模型初始化成功")
        except Exception as e:
            app_logger.error(f"CNN模型初始化失败: {e}")
            raise
    
    def standardize_image(self, image_bytes: bytes) -> Tuple[bytes, str]:
        """
        标准化图片并生成唯一ID
        
        处理步骤：
        1. 转换为RGB色彩模式
        2. 可选的尺寸限制
        3. 保存为高质量JPEG格式
        4. 计算SHA-256哈希作为唯一ID
        
        Args:
            image_bytes: 原始图片二进制数据
            
        Returns:
            (标准化后的JPEG二进制数据, 图片唯一ID)
        """
        try:
            # 步骤1: 使用PIL打开图片
            with Image.open(BytesIO(image_bytes)) as img:
                # 步骤2: 转换为RGB模式，处理透明度等问题
                if img.mode != 'RGB':
                    # 如果有透明度，使用白色背景
                    if img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info):
                        background = Image.new('RGB', img.size, RGB(255, 255, 255))
                        if img.mode == 'P':
                            img = img.convert('RGBA')
                        background.paste(img, mask=img.split()[-1] if img.mode in ('RGBA', 'LA') else None)
                        img = background
                    else:
                        img = img.convert('RGB')
                
                # 步骤3: 可选的尺寸限制
                max_size = IMAGE_CONFIG['max_image_size']
                if img.size[0] > max_size[0] or img.size[1] > max_size[1]:
                    img.thumbnail(max_size, Image.Resampling.LANCZOS)
                    app_logger.debug(f"图片尺寸调整为: {img.size}")
                
                # 步骤4: 保存为高质量JPEG格式到内存
                output_buffer = BytesIO()
                img.save(
                    output_buffer, 
                    format='JPEG', 
                    quality=IMAGE_CONFIG['jpeg_quality'],
                    optimize=True
                )
                
                standardized_bytes = output_buffer.getvalue()
                
                # 步骤5: 计算SHA-256哈希作为唯一ID
                image_hash = hashlib.sha256(standardized_bytes).hexdigest()
                
                app_logger.debug(f"图片标准化完成，ID: {image_hash}, 大小: {len(standardized_bytes)} bytes")
                return standardized_bytes, image_hash
                
        except Exception as e:
            app_logger.error(f"图片标准化失败: {e}")
            raise ValueError(f"无法处理图片数据: {e}")
    
    def save_image_to_storage(self, image_id: str, image_data: bytes) -> str:
        """
        将图片保存到存储系统
        
        Args:
            image_id: 图片唯一ID
            image_data: 图片二进制数据
            
        Returns:
            相对存储路径
        """
        try:
            # 获取完整存储路径
            storage_path = ensure_storage_dir(image_id)
            
            # 写入文件
            with open(storage_path, 'wb') as f:
                f.write(image_data)
            
            # 返回相对路径（去掉存储根目录）
            relative_path = storage_path.relative_to(storage_path.parent.parent.parent)
            
            app_logger.debug(f"图片保存到: {storage_path}")
            return str(relative_path)
            
        except Exception as e:
            app_logger.error(f"保存图片失败: {e}")
            raise IOError(f"无法保存图片到存储系统: {e}")
    
    def extract_features(self, image_path: Path) -> List[float]:
        """
        使用CNN模型提取图片特征向量
        
        Args:
            image_path: 图片文件路径
            
        Returns:
            1024维特征向量
        """
        try:
            # 确保文件存在
            if not image_path.exists():
                raise FileNotFoundError(f"图片文件不存在: {image_path}")
            
            # 使用imagededup的CNN方法提取特征
            # encode_image方法返回的是numpy数组
            features = self.cnn_encoder.encode_image(image_file=str(image_path))

            # 验证特征向量维度
            expected_dim = IMAGE_CONFIG['vector_dimension']
            if not hasattr(features, "tolist"):
                raise RuntimeError(
                    f"特征提取失败，返回了意外的类型: {type(features)}。请检查PyTorch或硬件兼容性。"
                )

            if hasattr(features, "ndim") and features.ndim > 1:
                flattened = features.reshape(-1)
            else:
                flattened = features.flatten() if hasattr(features, "flatten") else np.array(features).reshape(-1)

            feature_vector_list = flattened.tolist()
            current_dim = len(feature_vector_list)

            if current_dim != expected_dim:
                if current_dim == 0:
                    raise RuntimeError("特征提取失败，模型返回空向量。")

                if current_dim < expected_dim:
                    app_logger.warning(
                        "特征向量维度不足，自动使用零填充: 期望%s，实际%s", expected_dim, current_dim
                    )
                    feature_vector_list.extend([0.0] * (expected_dim - current_dim))
                else:
                    app_logger.warning(
                        "特征向量维度超出，自动截断: 期望%s，实际%s", expected_dim, current_dim
                    )
                    feature_vector_list = feature_vector_list[:expected_dim]

            app_logger.debug("特征提取完成，向量维度: %s", len(feature_vector_list))
            return feature_vector_list
            
        except Exception as e:
            app_logger.error(f"特征提取失败: {e}")
            raise RuntimeError(f"无法提取图片特征: {e}")
    
    def delete_image_file(self, storage_path: str) -> bool:
        """
        从存储系统删除图片文件
        
        Args:
            storage_path: 相对存储路径
            
        Returns:
            删除是否成功
        """
        try:
            # 构建完整路径
            from config import STORAGE_CONFIG
            full_path = STORAGE_CONFIG['storage_root'] / storage_path
            
            if full_path.exists():
                full_path.unlink()
                app_logger.debug(f"删除文件: {full_path}")
                
                # 尝试删除空目录
                self._cleanup_empty_directories(full_path.parent)
                return True
            else:
                app_logger.warning(f"要删除的文件不存在: {full_path}")
                return False
                
        except Exception as e:
            app_logger.error(f"删除文件失败: {e}")
            return False
    
    def _cleanup_empty_directories(self, directory: Path):
        """
        清理空的父目录（最多清理3层）
        
        Args:
            directory: 要检查的目录
        """
        try:
            levels = 0
            current_dir = directory
            
            while levels < 3 and current_dir.exists():
                # 检查目录是否为空
                if not any(current_dir.iterdir()):
                    parent_dir = current_dir.parent
                    current_dir.rmdir()
                    app_logger.debug(f"删除空目录: {current_dir}")
                    current_dir = parent_dir
                    levels += 1
                else:
                    break
                    
        except Exception as e:
            app_logger.debug(f"清理空目录时出错: {e}")
            # 这个错误不是致命的，只记录日志
    
    def validate_image_format(self, image_bytes: bytes) -> bool:
        """
        验证图片格式是否受支持
        
        Args:
            image_bytes: 图片二进制数据
            
        Returns:
            是否是受支持的图片格式
        """
        try:
            with Image.open(BytesIO(image_bytes)) as img:
                # 检查是否是常见的图片格式
                supported_formats = {'JPEG', 'PNG', 'BMP', 'TIFF', 'WEBP', 'GIF'}
                return img.format in supported_formats
        except Exception:
            return False
    
    def get_image_info(self, image_bytes: bytes) -> dict:
        """
        获取图片基本信息
        
        Args:
            image_bytes: 图片二进制数据
            
        Returns:
            包含图片信息的字典
        """
        try:
            with Image.open(BytesIO(image_bytes)) as img:
                return {
                    'format': img.format,
                    'mode': img.mode,
                    'size': img.size,
                    'has_transparency': img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info)
                }
        except Exception as e:
            return {'error': str(e)}

# 全局图片处理器实例
image_processor = ImageProcessor()