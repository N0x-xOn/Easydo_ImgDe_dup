#!/usr/bin/env python3
"""
批量处理示例 - 批量上传图片并分析结果
本测试代码由AI生成，仅供参考和学习使用
"""
import asyncio
import httpx
import aiofiles
from pathlib import Path
import time
from typing import List, Dict
import json

API_BASE_URL = "http://localhost:8000"

class BatchProcessor:
    """批量图片处理器"""
    
    def __init__(self, max_concurrent: int = 5):
        self.max_concurrent = max_concurrent
        self.semaphore = asyncio.Semaphore(max_concurrent)
        self.results = []
    
    async def upload_single_image(self, file_path: Path, client: httpx.AsyncClient) -> Dict:
        """上传单个图片"""
        async with self.semaphore:
            try:
                async with aiofiles.open(file_path, 'rb') as f:
                    file_content = await f.read()
                
                files = {"file": (file_path.name, file_content, "image/jpeg")}
                response = await client.post(f"{API_BASE_URL}/upload", files=files)
                result = response.json()
                
                # 添加额外信息
                result['file_path'] = str(file_path)
                result['file_size'] = len(file_content)
                result['upload_time'] = time.time()
                
                return result
                
            except Exception as e:
                return {
                    'success': False,
                    'error': str(e),
                    'file_path': str(file_path),
                    'upload_time': time.time()
                }
    
    async def process_directory(self, directory: str, extensions: List[str] = None) -> List[Dict]:
        """批量处理目录中的图片"""
        if extensions is None:
            extensions = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.webp', '.gif']
        
        # 查找所有图片文件
        directory_path = Path(directory)
        image_files = []
        
        for ext in extensions:
            image_files.extend(directory_path.glob(f"**/*{ext}"))
            image_files.extend(directory_path.glob(f"**/*{ext.upper()}"))
        
        print(f"找到 {len(image_files)} 个图片文件")
        
        if not image_files:
            print("未找到图片文件")
            return []
        
        # 并发上传
        start_time = time.time()
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            tasks = [
                self.upload_single_image(file_path, client)
                for file_path in image_files
            ]
            
            print(f"开始批量上传 (最大并发: {self.max_concurrent})...")
            results = await asyncio.gather(*tasks, return_exceptions=True)
        
        end_time = time.time()
        
        # 处理结果
        self.results = []
        for result in results:
            if isinstance(result, Exception):
                self.results.append({
                    'success': False,
                    'error': str(result),
                    'upload_time': time.time()
                })
            else:
                self.results.append(result)
        
        print(f"批量上传完成，耗时: {end_time - start_time:.2f} 秒")
        return self.results
    
    def analyze_results(self) -> Dict:
        """分析批量处理结果"""
        if not self.results:
            return {}
        
        total_count = len(self.results)
        success_count = sum(1 for r in self.results if r.get('success', False))
        error_count = total_count - success_count
        
        # 按状态分类
        status_counts = {}
        new_groups = 0
        total_file_size = 0
        
        for result in self.results:
            if not result.get('success'):
                continue
                
            status = result.get('status', 'unknown')
            status_counts[status] = status_counts.get(status, 0) + 1
            
            if result.get('is_new_group', False):
                new_groups += 1
                
            total_file_size += result.get('file_size', 0)
        
        # 错误分类
        error_types = {}
        for result in self.results:
            if not result.get('success', True):
                error_type = result.get('error_code', 'unknown_error')
                error_types[error_type] = error_types.get(error_type, 0) + 1
        
        return {
            'summary': {
                'total_files': total_count,
                'successful_uploads': success_count,
                'failed_uploads': error_count,
                'success_rate': (success_count / total_count * 100) if total_count > 0 else 0,
                'total_file_size_mb': total_file_size / (1024 * 1024),
                'new_groups_created': new_groups
            },
            'status_breakdown': status_counts,
            'error_breakdown': error_types,
            'failed_files': [
                r.get('file_path', 'unknown') 
                for r in self.results 
                if not r.get('success', True)
            ]
        }
    
    def save_results(self, output_file: str):
        """保存结果到JSON文件"""
        analysis = self.analyze_results()
        
        output_data = {
            'timestamp': time.time(),
            'analysis': analysis,
            'detailed_results': self.results
        }
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        
        print(f"结果已保存到: {output_file}")

async def main():
    """主函数"""
    print("[START] 批量图片处理示例")
    print("=" * 50)
    
    # 检查API服务
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{API_BASE_URL}/health")
            if response.status_code != 200:
                print("[ERROR] API 服务未运行")
                return
    except httpx.ConnectError:
        print("[ERROR] 无法连接到 API 服务")
        return
    
    print("[OK] API 服务运行正常")
    
    # 配置处理参数
    target_directory = input("\n请输入图片目录路径 (默认: ./test_images): ").strip()
    if not target_directory:
        target_directory = "/Users/shawing/Downloads/trainset_data"
    
    if not Path(target_directory).exists():
        print(f"[ERROR] 目录不存在: {target_directory}")
        
        # 创建示例目录
        create_example = input("是否创建示例目录? (y/n): ").strip().lower()
        if create_example == 'y':
            Path(target_directory).mkdir(parents=True, exist_ok=True)
            print(f"[OK] 已创建目录: {target_directory}")
            print("请将图片文件放入该目录，然后重新运行程序")
        return
    
    max_concurrent = input("最大并发数 (默认: 5): ").strip()
    try:
        max_concurrent = int(max_concurrent) if max_concurrent else 5
    except ValueError:
        max_concurrent = 5
    
    # 开始批量处理
    print(f"\n[FOLDER] 处理目录: {target_directory}")
    print(f"[FAST] 最大并发: {max_concurrent}")
    
    processor = BatchProcessor(max_concurrent=max_concurrent)
    
    # 处理前先获取统计信息
    print("\n[STATS] 处理前的系统状态:")
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{API_BASE_URL}/statistics")
        if response.status_code == 200:
            stats_before = response.json()['statistics']
            print(f"  总图片: {stats_before['total_images']}")
            print(f"  总组数: {stats_before['total_groups']}")
        else:
            stats_before = None
    
    # 执行批量处理
    results = await processor.process_directory(target_directory)
    
    if not results:
        print("未处理任何文件")
        return
    
    # 分析结果
    print("\n[ANALYSIS] 处理结果分析:")
    analysis = processor.analyze_results()
    
    summary = analysis['summary']
    print(f"  总文件数: {summary['total_files']}")
    print(f"  成功上传: {summary['successful_uploads']}")
    print(f"  失败上传: {summary['failed_uploads']}")
    print(f"  成功率: {summary['success_rate']:.1f}%")
    print(f"  总大小: {summary['total_file_size_mb']:.2f} MB")
    print(f"  新建组数: {summary['new_groups_created']}")
    
    if analysis['status_breakdown']:
        print("\n[LIST] 状态分布:")
        for status, count in analysis['status_breakdown'].items():
            print(f"  {status}: {count}")
    
    if analysis['error_breakdown']:
        print("\n[ERROR] 错误分布:")
        for error_type, count in analysis['error_breakdown'].items():
            print(f"  {error_type}: {count}")
    
    if analysis['failed_files']:
        print(f"\n[WARN] 失败文件 (显示前10个):")
        for file_path in analysis['failed_files'][:10]:
            print(f"  {file_path}")
    
    # 处理后的统计信息
    print("\n[STATS] 处理后的系统状态:")
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{API_BASE_URL}/statistics")
        if response.status_code == 200:
            stats_after = response.json()['statistics']
            print(f"  总图片: {stats_after['total_images']}")
            print(f"  总组数: {stats_after['total_groups']}")
            
            if stats_before:
                print(f"  新增图片: {stats_after['total_images'] - stats_before['total_images']}")
                print(f"  新增组数: {stats_after['total_groups'] - stats_before['total_groups']}")
    
    # 保存结果
    output_file = f"batch_results_{int(time.time())}.json"
    processor.save_results(output_file)
    
    print(f"\n[DONE] 批量处理完成!")
    print("\n[TIP] 后续操作建议:")
    print("- 查看生成的结果文件了解详细信息")
    print("- 访问 /groups API 查看新生成的相似组")
    print("- 对失败的文件进行单独处理")

if __name__ == "__main__":
    asyncio.run(main())