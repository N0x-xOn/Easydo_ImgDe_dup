#!/usr/bin/env python3
"""
基本使用示例 - 演示系统的核心功能
本测试代码由AI生成，仅供参考和学习使用
"""
import asyncio
import aiofiles
import httpx
from pathlib import Path

# API 服务地址
API_BASE_URL = "http://localhost:8000"

async def upload_image(file_path: str) -> dict:
    """上传图片"""
    async with httpx.AsyncClient() as client:
        async with aiofiles.open(file_path, 'rb') as f:
            file_content = await f.read()
        
        files = {"file": (Path(file_path).name, file_content, "image/jpeg")}
        response = await client.post(f"{API_BASE_URL}/upload", files=files)
        return response.json()

async def get_groups(min_members: int = 2) -> dict:
    """获取所有相似组"""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{API_BASE_URL}/groups", params={"min_members": min_members})
        return response.json()

async def get_statistics() -> dict:
    """获取统计信息"""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{API_BASE_URL}/statistics")
        return response.json()

async def get_image_details(image_id: str) -> dict:
    """获取图片详情"""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{API_BASE_URL}/images/{image_id}")
        return response.json()

async def delete_image(image_id: str) -> dict:
    """删除图片"""
    async with httpx.AsyncClient() as client:
        response = await client.delete(f"{API_BASE_URL}/images/{image_id}")
        return response.json()

async def download_image(image_id: str, save_path: str) -> bool:
    """下载图片"""
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{API_BASE_URL}/images/{image_id}/file")
        if response.status_code == 200:
            async with aiofiles.open(save_path, 'wb') as f:
                await f.write(response.content)
            return True
        return False

async def main():
    """主函数 - 演示完整的使用流程"""
    print("[START] 图片去重系统使用示例")
    print("=" * 50)
    
    # 检查服务是否运行
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{API_BASE_URL}/health")
            if response.status_code != 200:
                print("[ERROR] API 服务未运行，请先启动服务")
                return
    except httpx.ConnectError:
        print("[ERROR] 无法连接到 API 服务，请确保服务已启动")
        return
    
    print("[OK] API 服务运行正常")
    
    # 示例图片路径（请替换为实际图片路径）
    sample_images = [
        "/Users/shawing/Downloads/trainset_data/01.jpg",
        "/Users/shawing/Downloads/trainset_data/02.jpg", 
        "/Users/shawing/Downloads/trainset_data/03.jpg"
    ]
    
    uploaded_images = []
    
    # 1. 上传图片
    print("\n[UPLOAD] 上传图片测试")
    print("-" * 30)
    
    for image_path in sample_images:
        if Path(image_path).exists():
            print(f"上传: {image_path}")
            try:
                result = await upload_image(image_path)
                if result.get('success'):
                    print(f"  [OK] 成功: {result['status']}")
                    print(f"     ID: {result.get('image_id', 'N/A')}")
                    print(f"     组: {result.get('group_id', 'N/A')}")
                    print(f"     组大小: {result.get('group_size', 'N/A')}")
                    uploaded_images.append(result.get('image_id'))
                else:
                    print(f"  [ERROR] 失败: {result.get('error', '未知错误')}")
            except Exception as e:
                print(f"  [ERROR] 异常: {e}")
        else:
            print(f"[WARN] 文件不存在: {image_path}")
    
    # 2. 获取统计信息
    print("\n[STATS] 系统统计信息")
    print("-" * 30)
    
    try:
        stats = await get_statistics()
        if stats.get('success'):
            stat_data = stats['statistics']
            print(f"总图片数: {stat_data['total_images']}")
            print(f"总组数: {stat_data['total_groups']}")
            print(f"唯一图片: {stat_data['unique_images']}")
            print(f"重复组数: {stat_data['duplicate_groups']}")
            print(f"重复图片: {stat_data['duplicate_images']}")
            print(f"最大组大小: {stat_data['largest_group_size']}")
        else:
            print(f"[ERROR] 获取统计失败: {stats.get('error')}")
    except Exception as e:
        print(f"[ERROR] 异常: {e}")
    
    # 3. 查询相似组
    print("\n[GROUP] 相似组信息")
    print("-" * 30)
    
    try:
        groups = await get_groups(min_members=1)  # 包含单个图片的组
        if groups.get('success'):
            print(f"共 {groups['total_groups']} 个组，{groups['total_images']} 张图片")
            
            for group in groups['groups'][:5]:  # 只显示前5个组
                print(f"\n组 {group['group_id'][:8]}... ({group['member_count']} 成员):")
                for member in group['members']:
                    status = "[REP]代表" if member['is_representative'] else "[MEMBER]成员"
                    print(f"  {status} {member['id'][:8]}... ({member['created_at']})")
        else:
            print(f"[ERROR] 查询失败: {groups.get('error')}")
    except Exception as e:
        print(f"[ERROR] 异常: {e}")
    
    # 4. 获取图片详情
    if uploaded_images:
        print("\n[SEARCH] 图片详情查询")
        print("-" * 30)
        
        image_id = uploaded_images[0]
        try:
            details = await get_image_details(image_id)
            if details.get('success'):
                img_info = details['image']
                group_info = details['group']
                
                print(f"图片ID: {img_info['id']}")
                print(f"存储路径: {img_info['storage_path']}")
                print(f"创建时间: {img_info['created_at']}")
                print(f"是否代表: {img_info['is_representative']}")
                print(f"所属组: {group_info['id']} ({group_info['member_count']} 成员)")
            else:
                print(f"[ERROR] 查询失败: {details.get('error')}")
        except Exception as e:
            print(f"[ERROR] 异常: {e}")
    
    # 5. 下载图片示例
    if uploaded_images:
        print("\n[DOWNLOAD] 图片下载测试")
        print("-" * 30)
        
        image_id = uploaded_images[0]
        download_path = f"./downloaded_{image_id[:8]}.jpg"
        
        try:
            success = await download_image(image_id, download_path)
            if success:
                print(f"[OK] 图片下载成功: {download_path}")
            else:
                print("[ERROR] 图片下载失败")
        except Exception as e:
            print(f"[ERROR] 异常: {e}")
    
    print("\n[DONE] 示例运行完成!")
    print("\n[TIP] 提示:")
    print("- 访问 http://localhost:8000/docs 查看完整 API 文档")
    print("- 使用真实图片路径替换示例中的占位符路径")
    print("- 可以上传相似的图片测试自动分组功能")

if __name__ == "__main__":
    asyncio.run(main())