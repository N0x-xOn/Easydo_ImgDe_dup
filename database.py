"""
数据库操作模块 - 处理 PostgreSQL 连接、事务管理和核心数据库操作
"""
import logging
import psycopg2
import psycopg2.extras
from contextlib import contextmanager
from typing import List, Dict, Any, Tuple, Optional, Generator, cast
from dataclasses import dataclass
import json

from config import DATABASE_CONFIG, IMAGE_CONFIG

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class ImageRecord:
    """图片记录数据类"""
    id: str
    group_id: str
    vector: List[float]
    storage_path: str
    created_at: str

@dataclass
class GroupInfo:
    """组信息数据类"""
    group_id: str
    member_count: int
    members: List[Dict[str, Any]]

class DatabaseManager:
    """数据库管理器 - 处理连接池和核心数据库操作"""
    
    def __init__(self):
        self.connection_params = DATABASE_CONFIG
        self._test_connection()
        
    def _test_connection(self):
        """测试数据库连接"""
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT 1")
                logger.info("数据库连接测试成功")
        except Exception as e:
            logger.error(f"数据库连接失败: {e}")
            raise
    
    @contextmanager
    def get_connection(self) -> Generator[psycopg2.extensions.connection, None, None]:
        """
        获取数据库连接的上下文管理器
        
        Yields:
            数据库连接对象
        """
        conn = None
        try:
            conn = psycopg2.connect(**self.connection_params)
            # 设置自动提交为False，手动控制事务
            conn.autocommit = False
            yield conn
        except Exception as e:
            if conn:
                conn.rollback()
            logger.error(f"数据库操作错误: {e}")
            raise
        finally:
            if conn:
                conn.close()
    
    @contextmanager
    def get_transaction(self) -> Generator[psycopg2.extensions.cursor, None, None]:
        """
        获取数据库事务的上下文管理器
        
        Yields:
            数据库游标对象，所有操作在同一事务中
        """
        with self.get_connection() as conn:
            cursor = None
            try:
                cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
                yield cursor
                conn.commit()
                logger.debug("事务提交成功")
            except Exception as e:
                conn.rollback()
                logger.error(f"事务回滚: {e}")
                raise
            finally:
                if cursor:
                    cursor.close()
    
    def check_image_exists(self, image_id: str) -> bool:
        """
        检查图片是否已存在
        
        Args:
            image_id: 图片ID
            
        Returns:
            图片是否存在
        """
        with self.get_transaction() as cursor:
            cursor.execute(
                "SELECT 1 FROM image_vectors WHERE id = %s",
                (image_id,)
            )
            return cursor.fetchone() is not None
    
    def find_similar_images(
        self,
        vector: List[float],
        distance_threshold: Optional[float] = None,
        cursor: Optional[psycopg2.extensions.cursor] = None,
    ) -> List[Tuple[str, str]]:
        """
        查找与给定向量相似的图片
        
        Args:
            vector: 查询向量
            distance_threshold: 距离阈值，默认使用配置中的值
            
        Returns:
            相似图片的 (id, group_id) 列表
        """
        if distance_threshold is None:
            distance_threshold = IMAGE_CONFIG['cosine_distance_threshold']

        def _execute(cur: psycopg2.extensions.cursor) -> List[Tuple[str, str]]:
            # 使用 pgvector 的余弦距离操作符进行相似度搜索
            cur.execute(
                """
                SELECT id, group_id, vector <=> %s::vector AS distance
                FROM image_vectors 
                WHERE vector <=> %s::vector < %s
                ORDER BY distance
                """,
                (vector, vector, distance_threshold),
            )
            rows = cast(List[Dict[str, Any]], cur.fetchall())
            return [(row['id'], row['group_id']) for row in rows]

        if cursor is not None:
            return _execute(cursor)

        with self.get_transaction() as local_cursor:
            return _execute(local_cursor)
    
    def add_image_and_update_groups(self, image_id: str, storage_path: str, vector: List[float]) -> str:
        """
        添加新图片并更新分组 - 核心事务逻辑
        
        Args:
            image_id: 图片ID
            storage_path: 存储路径
            vector: 特征向量
            
        Returns:
            分配的 group_id
        """
        with self.get_transaction() as cursor:
            # 步骤1: 查找相似图片（使用配置中的阈值）
            similar_images = self.find_similar_images(vector, cursor=cursor)
            logger.info(f"找到 {len(similar_images)} 个相似图片")
            
            if not similar_images:
                # 情况1: 无相似图片，自成一组
                group_id = image_id
                cursor.execute("""
                    INSERT INTO image_vectors (id, group_id, vector, storage_path)
                    VALUES (%s, %s, %s, %s)
                """, (image_id, group_id, vector, storage_path))
                
                logger.info(f"图片 {image_id} 自成一组，group_id: {group_id}")
                return group_id
            
            else:
                # 情况2: 有相似图片，需要合并组
                # 收集所有涉及的 group_id 并去重
                involved_group_ids = list(set(group_id for _, group_id in similar_images))
                
                # 选择字典序最小的作为最终 group_id
                final_group_id = min(involved_group_ids)
                
                # 插入新图片记录
                cursor.execute("""
                    INSERT INTO image_vectors (id, group_id, vector, storage_path)
                    VALUES (%s, %s, %s, %s)
                """, (image_id, final_group_id, vector, storage_path))
                
                # 如果涉及多个组，需要合并
                if len(involved_group_ids) > 1:
                    # 更新所有涉及组的成员到最终组
                    cursor.execute("""
                        UPDATE image_vectors 
                        SET group_id = %s 
                        WHERE group_id = ANY(%s)
                    """, (final_group_id, involved_group_ids))
                    
                    logger.info(f"合并了 {len(involved_group_ids)} 个组到 {final_group_id}")
                
                logger.info(f"图片 {image_id} 添加到组 {final_group_id}")
                return final_group_id
    
    def delete_image(self, image_id: str) -> bool:
        """
        删除图片并处理组重新分配
        
        Args:
            image_id: 要删除的图片ID
            
        Returns:
            删除是否成功
        """
        with self.get_transaction() as cursor:
            # 步骤1: 查询图片信息
            cursor.execute("""
                SELECT id, group_id, storage_path 
                FROM image_vectors 
                WHERE id = %s
            """, (image_id,))
            
            image_record = cast(Optional[Dict[str, Any]], cursor.fetchone())
            if not image_record:
                logger.warning(f"图片 {image_id} 不存在")
                return False
            
            current_group_id = image_record['group_id']
            storage_path = image_record['storage_path']
            
            # 步骤2: 检查是否是组代表
            is_representative = (image_id == current_group_id)
            
            if is_representative:
                # 步骤3: 如果是代表，查找组内其他成员
                cursor.execute("""
                    SELECT id FROM image_vectors 
                    WHERE group_id = %s AND id != %s
                    ORDER BY id ASC
                """, (current_group_id, image_id))
                
                remaining_members = cast(List[Dict[str, Any]], cursor.fetchall())
                
                if remaining_members:
                    # 选择字典序最小的成员作为新代表
                    new_representative_id = remaining_members[0]['id']
                    
                    # 更新组内所有成员的 group_id
                    cursor.execute("""
                        UPDATE image_vectors 
                        SET group_id = %s 
                        WHERE group_id = %s AND id != %s
                    """, (new_representative_id, current_group_id, image_id))
                    
                    logger.info(f"组 {current_group_id} 的新代表是 {new_representative_id}")
            
            # 步骤4: 删除图片记录
            cursor.execute("DELETE FROM image_vectors WHERE id = %s", (image_id,))
            
            logger.info(f"成功删除图片 {image_id}")
            return True
    
    def get_all_groups(self, min_members: int = 2) -> List[GroupInfo]:
        """
        获取所有相似组信息
        
        Args:
            min_members: 最小成员数量
            
        Returns:
            组信息列表
        """
        with self.get_transaction() as cursor:
            cursor.execute("""
                SELECT
                    group_id,
                    COUNT(*) AS member_count,
                    json_agg(
                        json_build_object(
                            'id', id,
                            'path', storage_path,
                            'created_at', created_at,
                            'is_representative', id = group_id
                        ) ORDER BY created_at ASC
                    ) AS members
                FROM
                    image_vectors
                GROUP BY
                    group_id
                HAVING
                    COUNT(*) >= %s
                ORDER BY
                    member_count DESC, group_id ASC
            """, (min_members,))
            
            results = cast(List[Dict[str, Any]], cursor.fetchall())
            groups = []
            
            for row in results:
                group_info = GroupInfo(
                    group_id=row['group_id'],
                    member_count=row['member_count'],
                    members=row['members']  # 已经是解析好的 JSON
                )
                groups.append(group_info)
            
            logger.info(f"查询到 {len(groups)} 个组，最小成员数: {min_members}")
            return groups
    
    def get_all_images_light(self) -> List[Dict[str, Any]]:
        """
        获取所有图片的轻量级信息（不包含特征向量）
        用于前端快速加载
        
        Returns:
            图片信息列表
        """
        with self.get_transaction() as cursor:
            cursor.execute("""
                SELECT 
                    id,
                    group_id,
                    storage_path,
                    created_at
                FROM image_vectors
                ORDER BY created_at DESC
            """)
            
            results = cast(List[Dict[str, Any]], cursor.fetchall())
            logger.info(f"查询到 {len(results)} 张图片（轻量级）")
            return [dict(row) for row in results]
    
    def get_groups_light(self, min_members: int = 2) -> List[Dict[str, Any]]:
        """
        获取所有相似组的轻量级信息（不包含特征向量）
        用于前端快速加载
        
        Args:
            min_members: 最小成员数量
            
        Returns:
            组信息列表
        """
        with self.get_transaction() as cursor:
            cursor.execute("""
                SELECT
                    group_id,
                    COUNT(*) AS member_count,
                    json_agg(
                        json_build_object(
                            'id', id,
                            'path', storage_path,
                            'created_at', created_at,
                            'is_representative', id = group_id
                        ) ORDER BY created_at ASC
                    ) AS members
                FROM
                    image_vectors
                GROUP BY
                    group_id
                HAVING
                    COUNT(*) >= %s
                ORDER BY
                    member_count DESC, group_id ASC
            """, (min_members,))
            
            results = cast(List[Dict[str, Any]], cursor.fetchall())
            logger.info(f"查询到 {len(results)} 个组（轻量级），最小成员数: {min_members}")
            return [dict(row) for row in results]
    
    def get_statistics_light(self) -> Dict[str, int]:
        """
        获取统计信息（不包含特征向量）
        
        Returns:
            统计信息字典
        """
        with self.get_transaction() as cursor:
            # 获取总图片数和组数
            cursor.execute("""
                SELECT 
                    COUNT(DISTINCT id) as total_images,
                    COUNT(DISTINCT group_id) as total_groups,
                    COUNT(DISTINCT CASE WHEN group_id IN (
                        SELECT group_id FROM image_vectors 
                        GROUP BY group_id HAVING COUNT(*) = 1
                    ) THEN id END) as non_similar_count
                FROM image_vectors
            """)
            
            stats = cast(Dict[str, Any], cursor.fetchone())
            
            # 获取重复组数
            cursor.execute("""
                SELECT COUNT(*) as duplicate_groups
                FROM (
                    SELECT group_id
                    FROM image_vectors
                    GROUP BY group_id
                    HAVING COUNT(*) > 1
                ) sub
            """)
            
            dup_result = cast(Dict[str, Any], cursor.fetchone())
            stats['duplicate_groups'] = dup_result['duplicate_groups']
            
            logger.info(f"获取统计信息（轻量级）：{stats}")
            return dict(stats)
    
    def get_image_info(self, image_id: str) -> Optional[ImageRecord]:
        """
        获取单个图片的详细信息
        
        Args:
            image_id: 图片ID
            
        Returns:
            图片记录，如果不存在返回 None
        """
        with self.get_transaction() as cursor:
            cursor.execute("""
                SELECT id, group_id, vector, storage_path, created_at
                FROM image_vectors 
                WHERE id = %s
            """, (image_id,))
            
            row = cast(Optional[Dict[str, Any]], cursor.fetchone())
            if not row:
                return None
            
            return ImageRecord(
                id=row['id'],
                group_id=row['group_id'],
                vector=row['vector'],  # pgvector 会自动转换为 Python list
                storage_path=row['storage_path'],
                created_at=row['created_at'].isoformat()
            )
    
    def get_group_members(self, group_id: str) -> List[Dict[str, Any]]:
        """
        获取指定组的所有成员
        
        Args:
            group_id: 组ID
            
        Returns:
            组成员列表
        """
        with self.get_transaction() as cursor:
            cursor.execute("""
                SELECT 
                    id, 
                    storage_path, 
                    created_at,
                    (id = group_id) as is_representative
                FROM image_vectors 
                WHERE group_id = %s
                ORDER BY created_at ASC
            """, (group_id,))
            
            results = cast(List[Dict[str, Any]], cursor.fetchall())
            return [dict(row) for row in results]
    
    def get_all_storage_paths(self) -> List[str]:
        """
        获取所有图片的存储路径
        
        Returns:
            所有图片的存储路径列表
        """
        with self.get_transaction() as cursor:
            cursor.execute("SELECT storage_path FROM image_vectors")
            results = cast(List[Dict[str, Any]], cursor.fetchall())
            return [row['storage_path'] for row in results]
    
    def get_non_similar_images(self) -> List[Dict[str, Any]]:
        """
        获取非相似图片（单独成组的图片）
        
        Returns:
            非相似图片列表，每个图片包含 id, storage_path, created_at
        """
        with self.get_transaction() as cursor:
            cursor.execute("""
                SELECT 
                    iv.id,
                    iv.storage_path,
                    iv.created_at
                FROM image_vectors iv
                WHERE iv.group_id IN (
                    SELECT group_id 
                    FROM image_vectors 
                    GROUP BY group_id 
                    HAVING COUNT(*) = 1
                )
                ORDER BY iv.created_at ASC
            """)
            
            results = cast(List[Dict[str, Any]], cursor.fetchall())
            logger.info(f"查询到 {len(results)} 个非相似图片")
            return [dict(row) for row in results]
    
    def clean_all_data(self) -> int:
        """
        清空所有图片数据
        
        Returns:
            删除的记录数
        """
        with self.get_transaction() as cursor:
            cursor.execute("SELECT COUNT(*) as count FROM image_vectors")
            count_result = cast(Dict[str, Any], cursor.fetchone())
            count = count_result['count']
            
            cursor.execute("DELETE FROM image_vectors")
            logger.info(f"已清空数据库中的 {count} 条记录")
            return count

# 全局数据库管理器实例
db_manager = DatabaseManager()