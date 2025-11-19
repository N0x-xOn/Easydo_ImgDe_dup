"""
核心业务逻辑 - 实现主要的图片处理工作流
"""
from typing import Dict, Any, List, Optional
from pathlib import Path

from database import db_manager
from image_processor import image_processor
from config import get_storage_path
from logger import get_app_logger

# 获取应用日志器
app_logger = get_app_logger()

class ImageDeduplicationService:
    """图片去重服务 - 封装核心业务逻辑"""
    
    def __init__(self):
        self.db = db_manager
        self.processor = image_processor
    
    def process_new_image(self, uploaded_file_bytes: bytes) -> Dict[str, Any]:
        """
        处理新上传的图片 - 核心工作流
        
        严格按照以下顺序执行：
        1. 图片标准化
        2. 生成内容唯一ID  
        3. 检查重复与物理存储
        4. 生成特征向量
        5. 数据库入库与分组
        
        Args:
            uploaded_file_bytes: 原始图片二进制数据
            
        Returns:
            处理结果字典，包含状态和相关信息
        """
        try:
            app_logger.info("开始处理新图片")
            
            # 步骤1: 图片标准化
            app_logger.info("步骤1: 图片标准化")
            
            # 先验证图片格式
            if not self.processor.validate_image_format(uploaded_file_bytes):
                return {
                    'success': False,
                    'error': '不支持的图片格式',
                    'error_code': 'INVALID_FORMAT'
                }
            
            # 获取原始图片信息
            original_info = self.processor.get_image_info(uploaded_file_bytes)
            app_logger.debug(f"原始图片信息: {original_info}")
            
            # 执行标准化
            standardized_data, image_id = self.processor.standardize_image(uploaded_file_bytes)
            
            # 步骤2: 生成内容唯一ID（已在标准化过程中完成）
            app_logger.info(f"步骤2: 生成唯一ID: {image_id}")
            
            # 步骤3: 检查重复与物理存储
            app_logger.info("步骤3: 检查重复与存储")
            
            # 物理去重检查
            if self.db.check_image_exists(image_id):
                app_logger.info(f"图片 {image_id} 已存在，跳过处理")
                existing_info = self.db.get_image_info(image_id)
                return {
                    'success': True,
                    'status': 'duplicate',
                    'message': '图片已存在',
                    'image_id': image_id,
                    'group_id': existing_info.group_id if existing_info else None,
                    'storage_path': existing_info.storage_path if existing_info else None
                }
            
            # 存储新图片文件
            storage_path = self.processor.save_image_to_storage(image_id, standardized_data)
            
            # 步骤4: 生成特征向量
            app_logger.info("步骤4: 生成特征向量")
            full_path = get_storage_path(image_id)
            feature_vector = self.processor.extract_features(full_path)
            
            # 步骤5: 数据库入库与分组
            app_logger.info("步骤5: 数据库入库与分组")
            group_id = self.db.add_image_and_update_groups(image_id, storage_path, feature_vector)
            
            # 获取分组信息
            group_members = self.db.get_group_members(group_id)
            
            result = {
                'success': True,
                'status': 'processed',
                'message': '图片处理成功',
                'image_id': image_id,
                'group_id': group_id,
                'storage_path': storage_path,
                'group_size': len(group_members),
                'is_new_group': len(group_members) == 1,
                'original_info': original_info,
                'feature_vector_dim': len(feature_vector)
            }
            
            app_logger.info(f"图片处理完成: {image_id}, 分组: {group_id}, 组大小: {len(group_members)}")
            return result
            
        except ValueError as e:
            app_logger.error(f"图片格式错误: {e}")
            return {
                'success': False,
                'error': f'图片格式错误: {e}',
                'error_code': 'FORMAT_ERROR'
            }
            
        except IOError as e:
            app_logger.error(f"存储错误: {e}")
            return {
                'success': False,
                'error': f'存储错误: {e}',
                'error_code': 'STORAGE_ERROR'
            }
            
        except Exception as e:
            app_logger.error(f"处理图片时发生错误: {e}")
            return {
                'success': False,
                'error': f'处理失败: {e}',
                'error_code': 'PROCESSING_ERROR'
            }
    
    def delete_image(self, image_id: str) -> Dict[str, Any]:
        """
        删除图片
        
        Args:
            image_id: 要删除的图片ID
            
        Returns:
            删除结果字典
        """
        try:
            app_logger.info(f"开始删除图片: {image_id}")
            
            # 检查图片是否存在
            image_info = self.db.get_image_info(image_id)
            if not image_info:
                return {
                    'success': False,
                    'error': '图片不存在',
                    'error_code': 'IMAGE_NOT_FOUND'
                }
            
            storage_path = image_info.storage_path
            old_group_id = image_info.group_id
            
            # 获取删除前的组信息
            group_members_before = self.db.get_group_members(old_group_id)
            
            # 执行数据库删除（包含组重新分配逻辑）
            success = self.db.delete_image(image_id)
            
            if success:
                # 删除物理文件
                file_deleted = self.processor.delete_image_file(storage_path)
                
                # 获取删除后的组信息
                remaining_members = [m for m in group_members_before if m['id'] != image_id]
                new_group_id = None
                
                if remaining_members:
                    # 如果有剩余成员，找到新的组ID
                    new_group_id = min(m['id'] for m in remaining_members)
                
                result = {
                    'success': True,
                    'message': '图片删除成功',
                    'image_id': image_id,
                    'old_group_id': old_group_id,
                    'new_group_id': new_group_id,
                    'group_members_before': len(group_members_before),
                    'group_members_after': len(remaining_members),
                    'file_deleted': file_deleted
                }
                
                app_logger.info(f"图片删除完成: {image_id}")
                return result
            else:
                return {
                    'success': False,
                    'error': '数据库删除失败',
                    'error_code': 'DATABASE_ERROR'
                }
                
        except Exception as e:
            app_logger.error(f"删除图片时发生错误: {e}")
            return {
                'success': False,
                'error': f'删除失败: {e}',
                'error_code': 'DELETE_ERROR'
            }
    
    def get_all_groups(self, min_members: int = 2) -> Dict[str, Any]:
        """
        获取所有相似组
        
        Args:
            min_members: 最小成员数量
            
        Returns:
            组信息结果字典
        """
        try:
            app_logger.info(f"查询所有组，最小成员数: {min_members}")
            
            # 获取符合条件的组
            groups_data = self.db.get_groups_by_size(min_members)
            
            # 格式化返回数据
            groups = []
            total_images = 0
            
            for group_id, members in groups_data.items():
                group_info = {
                    'group_id': group_id,
                    'member_count': len(members),
                    'members': [
                        {
                            'id': m['id'],
                            'path': m['path'],
                            'created_at': m['created_at'].isoformat(),
                            'is_representative': m['id'] == group_id
                        }
                        for m in members
                    ]
                }
                groups.append(group_info)
                total_images += len(members)
            
            app_logger.info(f"查询完成: {len(groups)} 个组，共 {total_images} 张图片")
            
            return {
                'success': True,
                'total_groups': len(groups),
                'total_images': total_images,
                'min_members': min_members,
                'groups': groups
            }
            
        except Exception as e:
            app_logger.error(f"查询组信息时发生错误: {e}")
    
    def get_image_details(self, image_id: str) -> Dict[str, Any]:
        """
        获取图片详细信息
        
        Args:
            image_id: 图片ID
            
        Returns:
            图片详细信息
        """
        try:
            image_info = self.db.get_image_info(image_id)
            if not image_info:
                return {
                    'success': False,
                    'error': '图片不存在',
                    'error_code': 'IMAGE_NOT_FOUND'
                }
            
            # 获取组成员信息
            group_members = self.db.get_group_members(image_info.group_id)
            
            return {
                'success': True,
                'image': {
                    'id': image_info.id,
                    'group_id': image_info.group_id,
                    'storage_path': image_info.storage_path,
                    'created_at': image_info.created_at,
                    'is_representative': image_info.id == image_info.group_id,
                    'feature_vector_length': len(image_info.vector)
                },
                'group': {
                    'id': image_info.group_id,
                    'member_count': len(group_members),
                    'members': group_members
                }
            }
            
        except Exception as e:
            app_logger.error(f"获取图片详情时发生错误: {e}")
            return {
                'success': False,
                'error': f'查询失败: {e}',
                'error_code': 'QUERY_ERROR'
            }
    
    def get_statistics(self) -> Dict[str, Any]:
        """
        获取系统统计信息
        
        Returns:
            统计信息字典
        """
        try:
            # 通过查询获取统计信息
            all_groups = self.db.get_all_groups(min_members=1)  # 包含单个图片的组
            
            total_images = sum(group.member_count for group in all_groups)
            duplicate_groups = [group for group in all_groups if group.member_count > 1]
            duplicate_images = sum(group.member_count for group in duplicate_groups)
            unique_images = total_images - duplicate_images
            non_similar_count = len([g for g in all_groups if g.member_count == 1])
            
            # 获取所有图片列表（用于WebUI显示）
            all_images_list = []
            for group in all_groups:
                for member in group.members:
                    all_images_list.append({
                        'id': member['id'],
                        'group_id': group.group_id,
                        'storage_path': member['path'],
                        'created_at': member['created_at'],
                        'is_representative': member['is_representative']
                    })
            
            return {
                'success': True,
                'statistics': {
                    'total_images': total_images,
                    'total_groups': len(all_groups),
                    'unique_images': unique_images,
                    'duplicate_groups': len(duplicate_groups),
                    'duplicate_images': duplicate_images,
                    'non_similar_count': non_similar_count,
                    'largest_group_size': max((group.member_count for group in duplicate_groups), default=0),
                    'all_images': all_images_list
                }
            }
            
        except Exception as e:
            app_logger.error(f"获取统计信息时发生错误: {e}")
            return {
                'success': False,
                'error': f'查询失败: {e}',
                'error_code': 'QUERY_ERROR'
            }

# 全局服务实例
dedup_service = ImageDeduplicationService()

# 导出主要函数以保持向后兼容
def process_new_image(uploaded_file_bytes: bytes) -> Dict[str, Any]:
    """主要的图片处理函数"""
    return dedup_service.process_new_image(uploaded_file_bytes)

def delete_image(image_id: str) -> Dict[str, Any]:
    """删除图片函数"""
    return dedup_service.delete_image(image_id)

def get_all_groups(min_members: int = 2) -> Dict[str, Any]:
    """获取所有组函数"""
    return dedup_service.get_all_groups(min_members)