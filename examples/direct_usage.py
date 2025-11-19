#!/usr/bin/env python3
"""
直接使用核心模块示例 - 不通过 API 接口直接调用核心功能
本测试代码由AI生成，仅供参考和学习使用
"""
import asyncio
from pathlib import Path
import sys
sys.path.append('..')  # 添加父目录到路径

from core import dedup_service
from database import db_manager
import json
import time

async def test_direct_usage():
    """测试直接使用核心模块"""
    print("[TOOL] 直接使用核心模块示例")
    print("=" * 50)
    
    # 示例图片路径（请替换为实际路径）
    sample_images = [
        "/path/to/test1.jpg",
        "/path/to/test2.jpg",
        "/path/to/test3.jpg"
    ]
    
    uploaded_images = []
    
    # 1. 测试图片处理
    print("[UPLOAD] 测试图片处理")
    print("-" * 30)
    
    for image_path in sample_images:
        if Path(image_path).exists():
            print(f"处理: {image_path}")
            
            try:
                # 读取图片文件
                with open(image_path, 'rb') as f:
                    image_data = f.read()
                
                # 调用核心处理函数
                result = dedup_service.process_new_image(image_data)
                
                if result['success']:
                    print(f"  [OK] 成功: {result['status']}")
                    print(f"     ID: {result.get('image_id')}")
                    print(f"     组: {result.get('group_id')}")
                    print(f"     新组: {result.get('is_new_group')}")
                    uploaded_images.append(result.get('image_id'))
                else:
                    print(f"  [ERROR] 失败: {result.get('error')}")
                    
            except Exception as e:
                print(f"  [ERROR] 异常: {e}")
        else:
            print(f"[WARN] 文件不存在: {image_path}")
    
    # 2. 测试数据库直接查询
    print("\n[DB] 测试数据库直接查询")
    print("-" * 30)
    
    try:
        # 查询所有组
        groups = db_manager.get_all_groups(min_members=1)
        print(f"查询到 {len(groups)} 个组")
        
        for group in groups[:3]:  # 只显示前3个
            print(f"  组 {group.group_id[:8]}... - {group.member_count} 成员")
            
    except Exception as e:
        print(f"[ERROR] 查询异常: {e}")
    
    # 3. 测试特征向量相似度搜索
    if uploaded_images:
        print("\n[SEARCH] 测试相似度搜索")
        print("-" * 30)
        
        try:
            image_id = uploaded_images[0]
            image_info = db_manager.get_image_info(image_id)
            
            if image_info:
                # 查找相似图片
                similar_images = db_manager.find_similar_images(
                    image_info.vector,
                    distance_threshold=0.1  # 更宽松的阈值
                )
                
                print(f"为图片 {image_id[:8]}... 找到 {len(similar_images)} 个相似图片")
                for similar_id, group_id in similar_images[:5]:
                    print(f"  {similar_id[:8]}... (组: {group_id[:8]}...)")
                    
        except Exception as e:
            print(f"[ERROR] 相似度搜索异常: {e}")
    
    # 4. 测试删除功能
    if len(uploaded_images) > 1:
        print("\n[DELETE] 测试删除功能")
        print("-" * 30)
        
        try:
            image_to_delete = uploaded_images[-1]
            print(f"删除图片: {image_to_delete[:8]}...")
            
            # 获取删除前的组信息
            image_info = db_manager.get_image_info(image_to_delete)
            if image_info:
                old_group_members = db_manager.get_group_members(image_info.group_id)
                print(f"  删除前组成员: {len(old_group_members)}")
            
            # 执行删除
            result = dedup_service.delete_image(image_to_delete)
            
            if result['success']:
                print(f"  [OK] 删除成功")
                print(f"     原组: {result.get('old_group_id', 'N/A')[:8]}...")
                print(f"     新组: {result.get('new_group_id', 'N/A')[:8] if result.get('new_group_id') else 'N/A'}...")
                print(f"     文件删除: {result.get('file_deleted', False)}")
            else:
                print(f"  [ERROR] 删除失败: {result.get('error')}")
                
        except Exception as e:
            print(f"[ERROR] 删除异常: {e}")
    
    # 5. 测试统计功能
    print("\n[STATS] 测试统计功能")
    print("-" * 30)
    
    try:
        stats_result = dedup_service.get_statistics()
        
        if stats_result['success']:
            stats = stats_result['statistics']
            print(f"总图片数: {stats['total_images']}")
            print(f"总组数: {stats['total_groups']}")
            print(f"重复图片数: {stats['duplicate_images']}")
            print(f"最大组大小: {stats['largest_group_size']}")
        else:
            print(f"[ERROR] 统计查询失败: {stats_result.get('error')}")
            
    except Exception as e:
        print(f"[ERROR] 统计异常: {e}")

def test_image_processor():
    """测试图片处理器模块"""
    print("\n[IMAGE] 测试图片处理器")
    print("-" * 30)
    
    try:
        from image_processor import image_processor
        
        # 测试图片路径
        test_image = "/path/to/test.jpg"
        
        if Path(test_image).exists():
            with open(test_image, 'rb') as f:
                image_data = f.read()
            
            # 测试格式验证
            is_valid = image_processor.validate_image_format(image_data)
            print(f"格式验证: {'有效' if is_valid else '无效'}")
            
            # 测试图片信息获取
            image_info = image_processor.get_image_info(image_data)
            print(f"图片信息: {json.dumps(image_info, indent=2)}")
            
            # 测试标准化
            if is_valid:
                standardized_data, image_id = image_processor.standardize_image(image_data)
                print(f"标准化成功:")
                print(f"  原始大小: {len(image_data)} bytes")
                print(f"  标准化大小: {len(standardized_data)} bytes")
                print(f"  图片ID: {image_id}")
        else:
            print(f"测试图片不存在: {test_image}")
            
    except Exception as e:
        print(f"图片处理器测试异常: {e}")

def test_database_operations():
    """测试数据库操作"""
    print("\n️ 测试数据库操作")
    print("-" * 30)
    
    try:
        # 测试连接
        print("测试数据库连接...")
        with db_manager.get_connection():
            print("数据库连接成功")
        
        # 测试事务
        print("测试事务操作...")
        with db_manager.get_transaction() as cursor:
            cursor.execute("SELECT COUNT(*) as total FROM image_vectors")
            result = cursor.fetchone()
            print(f"当前记录数: {result['total']}")
            
    except Exception as e:
        print(f"数据库测试异常: {e}")

def main():
    """主函数"""
    print("核心模块直接使用测试")
    print("=" * 60)
    
    # 测试数据库操作
    test_database_operations()
    
    # 测试图片处理器
    test_image_processor()
    
    # 测试完整流程（需要真实图片文件）
    print(f"\n{'='*60}")
    print("注意: 完整流程测试需要修改示例代码中的图片路径")
    print("请将 sample_images 中的路径替换为实际的图片文件路径")
    print("然后取消注释下面的代码行:")
    print("# asyncio.run(test_direct_usage())")
    
    # 取消注释下面这行以运行完整测试
    # asyncio.run(test_direct_usage())

if __name__ == "__main__":
    main()