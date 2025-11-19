"""
FastAPI Web API - 提供图片去重和相似度分组的RESTful接口
"""
import mimetypes
import zipfile
import io
import tempfile
import time
from typing import List, Optional
from pathlib import Path
from datetime import datetime

from fastapi import FastAPI, File, UploadFile, HTTPException, Query, Response, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn

from core import dedup_service
from config import API_CONFIG, get_storage_path, STORAGE_CONFIG
from logger import get_access_logger, get_app_logger

# 获取日志器
access_logger = get_access_logger()
app_logger = get_app_logger()

# 创建 FastAPI 应用
app = FastAPI(
    title="图片去重与相似度分组系统",
    description="基于深度学习的图片去重和相似度分组API",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# 配置 CORS（根据需要调整）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境中应该限制具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 访问日志中间件
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """记录所有HTTP请求和响应"""
    start_time = time.time()
    
    # 记录请求信息
    access_logger.info(
        f"Request: {request.method} {request.url.path} "
        f"Client: {request.client.host if request.client else 'unknown'} "
        f"User-Agent: {request.headers.get('user-agent', 'unknown')[:100]}"
    )
    
    # 处理请求
    try:
        response = await call_next(request)
        process_time = time.time() - start_time
        
        # 记录响应信息
        log_level = access_logger.error if response.status_code >= 400 else access_logger.info
        log_level(
            f"Response: {request.method} {request.url.path} "
            f"Status: {response.status_code} "
            f"Duration: {process_time:.3f}s"
        )
        
        return response
    except Exception as e:
        process_time = time.time() - start_time
        access_logger.error(
            f"Request failed: {request.method} {request.url.path} "
            f"Error: {str(e)} "
            f"Duration: {process_time:.3f}s"
        )
        raise

# 挂载静态文件目录
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
    app_logger.info(f"静态文件目录: {static_dir}")

# Pydantic 模型定义
class UploadResponse(BaseModel):
    """图片上传响应模型"""
    success: bool
    status: str
    message: str
    image_id: Optional[str] = None
    group_id: Optional[str] = None
    storage_path: Optional[str] = None
    group_size: Optional[int] = None
    is_new_group: Optional[bool] = None
    error: Optional[str] = None
    error_code: Optional[str] = None

class DeleteResponse(BaseModel):
    """删除响应模型"""
    success: bool
    message: Optional[str] = None
    image_id: Optional[str] = None
    old_group_id: Optional[str] = None
    new_group_id: Optional[str] = None
    error: Optional[str] = None
    error_code: Optional[str] = None

class GroupMember(BaseModel):
    """组成员模型"""
    id: str
    path: str
    created_at: str
    is_representative: bool

class GroupInfo(BaseModel):
    """组信息模型"""
    group_id: str
    member_count: int
    members: List[GroupMember]

class GroupsResponse(BaseModel):
    """组查询响应模型"""
    success: bool
    total_groups: int
    total_images: int
    min_members: int
    groups: List[GroupInfo]
    error: Optional[str] = None

class ImageDetailsResponse(BaseModel):
    """图片详情响应模型"""
    success: bool
    image: Optional[dict] = None
    group: Optional[dict] = None
    error: Optional[str] = None

class StatisticsResponse(BaseModel):
    """统计信息响应模型"""
    success: bool
    statistics: Optional[dict] = None
    error: Optional[str] = None

class CleanResponse(BaseModel):
    """清理响应模型"""
    success: bool
    message: str
    deleted_records: int
    deleted_files: int
    error: Optional[str] = None

class ThresholdUpdateRequest(BaseModel):
    """阈值更新请求模型"""
    cosine_distance_threshold: float
    
    class Config:
        json_schema_extra = {
            "example": {
                "cosine_distance_threshold": 0.05
            }
        }

class ThresholdResponse(BaseModel):
    """阈值响应模型"""
    success: bool
    cosine_distance_threshold: float
    similarity_threshold: float
    message: Optional[str] = None
    error: Optional[str] = None

# API 端点定义

@app.get("/")
async def root():
    """返回WebUI界面"""
    static_dir = Path(__file__).parent / "static"
    index_file = static_dir / "index.html"
    
    if index_file.exists():
        return FileResponse(index_file)
    else:
        return {
            "name": "图片去重与相似度分组系统",
            "version": "1.0.0",
            "status": "运行中",
            "api_docs": "/docs",
            "endpoints": [
                "POST /upload - 上传图片",
                "DELETE /images/{image_id} - 删除图片",
                "GET /groups - 获取所有相似组",
                "GET /images/{image_id} - 获取图片详情",
                "GET /images/{image_id}/file - 下载图片文件",
                "GET /statistics - 获取统计信息",
                "GET /download/non-similar - 下载非相似图片压缩包"
            ]
        }

@app.post("/upload", response_model=UploadResponse, summary="上传图片")
async def upload_image(file: UploadFile = File(...)):
    """
    上传图片进行去重和分组处理
    
    - **file**: 图片文件（支持 JPEG, PNG, BMP, TIFF, WEBP, GIF）
    
    返回处理结果，包括图片ID、分组信息等
    """
    try:
        # 验证文件类型
        if not file.content_type or not file.content_type.startswith('image/'):
            raise HTTPException(
                status_code=400, 
                detail="只支持图片文件"
            )
        
        # 读取文件内容
        file_content = await file.read()
        
        if len(file_content) == 0:
            raise HTTPException(
                status_code=400,
                detail="文件内容为空"
            )
        
        # 处理图片
        result = dedup_service.process_new_image(file_content)
        
        if result['success']:
            return UploadResponse(**result)
        else:
            # 根据错误类型返回适当的HTTP状态码
            status_code = 400
            if result.get('error_code') == 'INVALID_FORMAT':
                status_code = 400
            elif result.get('error_code') == 'STORAGE_ERROR':
                status_code = 500
                
            raise HTTPException(
                status_code=status_code,
                detail=result.get('error', '处理失败')
            )
    except HTTPException:
        raise
    except Exception as e:
        app_logger.error(f"上传图片失败: {e}")
        raise HTTPException(status_code=500, detail=f"服务器错误: {str(e)}")

@app.post("/upload/batch", summary="批量上传图片（支持压缩包）")
async def upload_batch(file: UploadFile = File(...)):
    """
    批量上传图片，支持上传 ZIP 压缩包
    
    - **file**: ZIP 压缩包文件，包含多个图片
    
    返回批量处理结果，包括成功和失败的图片信息
    """
    try:
        import zipfile
        from io import BytesIO
        
        # 验证是否为压缩包
        if not file.filename.lower().endswith('.zip'):
            raise HTTPException(
                status_code=400,
                detail="只支持 ZIP 压缩包文件"
            )
        
        # 读取压缩包
        zip_content = await file.read()
        
        if len(zip_content) == 0:
            raise HTTPException(
                status_code=400,
                detail="文件内容为空"
            )
        
        results = {
            'success': True,
            'total': 0,
            'processed': 0,
            'duplicate': 0,
            'failed': 0,
            'details': []
        }
        
        # 解压并处理图片
        try:
            with zipfile.ZipFile(BytesIO(zip_content), 'r') as zip_ref:
                # 获取所有文件列表
                file_list = zip_ref.namelist()
                
                # 过滤图片文件
                image_extensions = ('.jpg', '.jpeg', '.png', '.bmp', '.gif', '.tiff', '.webp')
                image_files = [f for f in file_list if f.lower().endswith(image_extensions) and not f.startswith('__MACOSX')]
                
                results['total'] = len(image_files)
                
                if results['total'] == 0:
                    raise HTTPException(
                        status_code=400,
                        detail="压缩包中没有找到图片文件"
                    )
                
                # 处理每个图片
                for image_file in image_files:
                    try:
                        # 读取图片数据
                        image_data = zip_ref.read(image_file)
                        
                        # 处理图片
                        result = dedup_service.process_new_image(image_data)
                        
                        if result['success']:
                            if result['status'] == 'duplicate':
                                results['duplicate'] += 1
                            else:
                                results['processed'] += 1
                            
                            results['details'].append({
                                'filename': image_file,
                                'success': True,
                                'status': result['status'],
                                'image_id': result.get('image_id'),
                                'group_id': result.get('group_id')
                            })
                        else:
                            results['failed'] += 1
                            results['details'].append({
                                'filename': image_file,
                                'success': False,
                                'error': result.get('error', '处理失败')
                            })
                    
                    except Exception as e:
                        app_logger.error(f"处理图片 {image_file} 失败: {e}")
                        results['failed'] += 1
                        results['details'].append({
                            'filename': image_file,
                            'success': False,
                            'error': str(e)
                        })
        
        except zipfile.BadZipFile:
            raise HTTPException(
                status_code=400,
                detail="无效的 ZIP 文件"
            )
        
        app_logger.info(f"批量上传完成: 总数={results['total']}, 成功={results['processed']}, 重复={results['duplicate']}, 失败={results['failed']}")
        
        return results
        
    except HTTPException:
        raise
    except Exception as e:
        app_logger.error(f"批量上传异常: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"服务器内部错误: {str(e)}"
        )

@app.delete("/images/{image_id}", response_model=DeleteResponse, summary="删除图片")
async def delete_image(image_id: str):
    """
    删除指定的图片
    
    - **image_id**: 图片的唯一ID（SHA-256哈希）
    
    删除图片记录和文件，如果是组代表会自动重新分配代表
    """
    try:
        result = dedup_service.delete_image(image_id)
        
        if result['success']:
            return DeleteResponse(**result)
        else:
            status_code = 404 if result.get('error_code') == 'IMAGE_NOT_FOUND' else 500
            raise HTTPException(
                status_code=status_code,
                detail=result['error']
            )
            
    except HTTPException:
        raise
    except Exception as e:
        app_logger.error(f"删除处理异常: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"服务器内部错误: {str(e)}"
        )

@app.get("/api/images/light", summary="获取所有图片（轻量级）")
async def get_all_images_light():
    """
    获取所有图片的轻量级信息（不包含特征向量）
    专为前端快速加载设计
    
    返回：
    - id: 图片ID
    - group_id: 所属组ID
    - storage_path: 存储路径
    - created_at: 创建时间
    """
    try:
        from database import db_manager
        images = db_manager.get_all_images_light()
        
        return {
            "success": True,
            "total": len(images),
            "images": images
        }
    except Exception as e:
        app_logger.error(f"查询图片列表异常: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"服务器内部错误: {str(e)}"
        )

@app.get("/api/groups/light", summary="获取相似组（轻量级）")
async def get_groups_light(min_members: int = Query(2, ge=1, description="最小成员数量")):
    """
    获取所有相似组的轻量级信息（不包含特征向量）
    专为前端快速加载设计
    
    参数：
    - min_members: 最小成员数量，默认为2
    
    返回组及其成员信息（不含向量数据）
    """
    try:
        from database import db_manager
        groups = db_manager.get_groups_light(min_members)
        
        return {
            "success": True,
            "total_groups": len(groups),
            "groups": groups
        }
    except Exception as e:
        app_logger.error(f"查询相似组异常: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"服务器内部错误: {str(e)}"
        )

@app.get("/api/statistics/light", summary="获取统计信息（轻量级）")
async def get_statistics_light():
    """
    获取系统统计信息（不包含特征向量）
    专为前端快速加载设计
    """
    try:
        from database import db_manager
        stats = db_manager.get_statistics_light()
        
        return {
            "success": True,
            "statistics": stats
        }
    except Exception as e:
        app_logger.error(f"获取统计信息异常: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"服务器内部错误: {str(e)}"
        )

@app.get("/groups", response_model=GroupsResponse, summary="获取所有相似组")
async def get_groups(min_members: int = Query(2, ge=1, description="最小成员数量")):
    """
    获取所有相似组的信息
    
    - **min_members**: 最小成员数量，默认为2（只显示有重复的组）
    
    返回所有满足条件的组及其成员信息
    """
    try:
        result = dedup_service.get_all_groups(min_members)
        
        if result['success']:
            return GroupsResponse(**result)
        else:
            raise HTTPException(
                status_code=500,
                detail=result['error']
            )
            
    except HTTPException:
        raise
    except Exception as e:
        app_logger.error(f"查询组异常: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"服务器内部错误: {str(e)}"
        )

@app.get("/images/{image_id}", response_model=ImageDetailsResponse, summary="获取图片详情")
async def get_image_details(image_id: str):
    """
    获取指定图片的详细信息
    
    - **image_id**: 图片的唯一ID
    
    返回图片信息和所属组的详细信息
    """
    try:
        result = dedup_service.get_image_details(image_id)
        
        if result['success']:
            return ImageDetailsResponse(**result)
        else:
            status_code = 404 if result.get('error_code') == 'IMAGE_NOT_FOUND' else 500
            raise HTTPException(
                status_code=status_code,
                detail=result['error']
            )
            
    except HTTPException:
        raise
    except Exception as e:
        app_logger.error(f"查询图片详情异常: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"服务器内部错误: {str(e)}"
        )

@app.get("/images/{image_id}/thumbnail", summary="获取缩略图")
async def get_image_thumbnail(image_id: str, size: int = Query(300, ge=50, le=800, description="缩略图尺寸")):
    """
    获取指定图片的缩略图
    
    - **image_id**: 图片的唯一ID
    - **size**: 缩略图最大尺寸（宽或高），默认300px
    
    返回缩略图的二进制数据
    """
    try:
        from PIL import Image
        import io
        
        # 获取图片信息
        image_info = dedup_service.get_image_details(image_id)
        
        if not image_info['success']:
            raise HTTPException(
                status_code=404,
                detail="图片不存在"
            )
        
        # 构建文件路径
        storage_path = image_info['image']['storage_path']
        full_path = STORAGE_CONFIG['storage_root'] / storage_path
        
        if not full_path.exists():
            raise HTTPException(
                status_code=404,
                detail="图片文件不存在"
            )
        
        # 生成缩略图
        img = Image.open(full_path)
        img.thumbnail((size, size), Image.Resampling.LANCZOS)
        
        # 转换为JPEG并返回
        img_io = io.BytesIO()
        if img.mode in ('RGBA', 'LA', 'P'):
            img = img.convert('RGB')
        img.save(img_io, 'JPEG', quality=85, optimize=True)
        img_io.seek(0)
        
        return Response(
            content=img_io.getvalue(),
            media_type="image/jpeg",
            headers={"Cache-Control": "public, max-age=86400"}
        )
        
    except HTTPException:
        raise
    except Exception as e:
        app_logger.error(f"生成缩略图异常: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"服务器内部错误: {str(e)}"
        )

@app.get("/images/{image_id}/file", summary="下载图片文件")
async def get_image_file(image_id: str):
    """
    下载指定图片的文件
    
    - **image_id**: 图片的唯一ID
    
    返回图片文件的二进制数据
    """
    try:
        # 获取图片信息
        image_info = dedup_service.get_image_details(image_id)
        
        if not image_info['success']:
            raise HTTPException(
                status_code=404,
                detail="图片不存在"
            )
        
        # 构建文件路径
        storage_path = image_info['image']['storage_path']
        full_path = STORAGE_CONFIG['storage_root'] / storage_path
        
        if not full_path.exists():
            raise HTTPException(
                status_code=404,
                detail="图片文件不存在"
            )
        
        # 确定MIME类型
        mime_type, _ = mimetypes.guess_type(str(full_path))
        if not mime_type:
            mime_type = "image/jpeg"
        
        # 返回文件
        return FileResponse(
            path=full_path,
            media_type=mime_type,
            filename=f"{image_id}.jpg"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        app_logger.error(f"获取图片文件异常: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"服务器内部错误: {str(e)}"
        )

@app.get("/statistics", response_model=StatisticsResponse, summary="获取统计信息")
async def get_statistics():
    """
    获取系统的统计信息
    
    返回图片总数、组数、重复图片数等统计信息
    """
    try:
        result = dedup_service.get_statistics()
        
        if result['success']:
            return StatisticsResponse(**result)
        else:
            raise HTTPException(
                status_code=500,
                detail=result['error']
            )
            
    except HTTPException:
        raise
    except Exception as e:
        app_logger.error(f"获取统计信息异常: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"服务器内部错误: {str(e)}"
        )

@app.get("/config/threshold", response_model=ThresholdResponse, summary="获取相似度阈值")
async def get_threshold():
    """
    获取当前的相似度阈值配置
    
    返回余弦距离阈值和相似度阈值（两者是互补关系）。
    - cosine_distance_threshold: 余弦距离阈值（越小表示越相似）
    - similarity_threshold: 相似度阈值（越大表示越相似）
    
    关系：similarity_threshold = 1 - cosine_distance_threshold
    """
    try:
        from config import IMAGE_CONFIG
        
        cosine_distance = IMAGE_CONFIG['cosine_distance_threshold']
        similarity = IMAGE_CONFIG['similarity_threshold']
        
        return ThresholdResponse(
            success=True,
            cosine_distance_threshold=cosine_distance,
            similarity_threshold=similarity,
            message=f"当前余弦距离阈值: {cosine_distance}, 相似度阈值: {similarity}"
        )
        
    except Exception as e:
        app_logger.error(f"获取阈值配置异常: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"服务器内部错误: {str(e)}"
        )

@app.put("/config/threshold", response_model=ThresholdResponse, summary="更新相似度阈值")
async def update_threshold(request: ThresholdUpdateRequest):
    """
    更新相似度阈值配置
    
    参数：
    - cosine_distance_threshold: 余弦距离阈值（0-2之间，通常使用0.01-0.2）
      - 0.05: 非常相似（推荐用于严格去重）
      - 0.1: 相似（推荐用于一般去重）
      - 0.2: 较为相似（推荐用于宽松去重）
    
    注意：此修改仅影响后续上传的图片，不会重新计算已有图片的分组。
    """
    try:
        # 验证阈值范围
        if not (0 <= request.cosine_distance_threshold <= 2):
            raise HTTPException(
                status_code=400,
                detail="余弦距离阈值必须在 0 到 2 之间"
            )
        
        # 更新配置
        from config import IMAGE_CONFIG
        IMAGE_CONFIG['cosine_distance_threshold'] = request.cosine_distance_threshold
        IMAGE_CONFIG['similarity_threshold'] = 1 - request.cosine_distance_threshold
        
        app_logger.info(f"阈值已更新: cosine_distance={request.cosine_distance_threshold}, similarity={IMAGE_CONFIG['similarity_threshold']}")
        
        return ThresholdResponse(
            success=True,
            cosine_distance_threshold=IMAGE_CONFIG['cosine_distance_threshold'],
            similarity_threshold=IMAGE_CONFIG['similarity_threshold'],
            message=f"阈值已成功更新为: {request.cosine_distance_threshold}"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        app_logger.error(f"更新阈值配置异常: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"服务器内部错误: {str(e)}"
        )

@app.delete("/clean", response_model=CleanResponse, summary="清空所有数据")
async def clean_all_data():
    """
    清空所有数据
    
    删除数据库中所有图片记录，并删除本地存储的所有图片文件。
    此操作不可逆，请谨慎使用。
    """
    try:
        from database import db_manager
        
        # 步骤1: 获取所有存储路径
        storage_paths = db_manager.get_all_storage_paths()
        app_logger.info(f"准备删除 {len(storage_paths)} 个文件")
        
        # 步骤2: 删除数据库记录
        deleted_records = db_manager.clean_all_data()
        
        # 步骤3: 删除本地文件
        deleted_files = 0
        for storage_path in storage_paths:
            try:
                full_path = STORAGE_CONFIG['storage_root'] / storage_path
                if full_path.exists():
                    full_path.unlink()
                    deleted_files += 1
            except Exception as e:
                app_logger.warning(f"删除文件失败 {storage_path}: {e}")
        
        # 步骤4: 清理空目录
        try:
            storage_root = STORAGE_CONFIG['storage_root']
            for dirpath in storage_root.rglob('*'):
                if dirpath.is_dir() and not any(dirpath.iterdir()):
                    dirpath.rmdir()
                    app_logger.debug(f"删除空目录: {dirpath}")
        except Exception as e:
            app_logger.warning(f"清理空目录时出错: {e}")
        
        app_logger.info(f"清理完成: 删除 {deleted_records} 条记录, {deleted_files} 个文件")
        
        return CleanResponse(
            success=True,
            message=f"成功清空所有数据",
            deleted_records=deleted_records,
            deleted_files=deleted_files
        )
        
    except Exception as e:
        app_logger.error(f"清理数据异常: {e}")
        return CleanResponse(
            success=False,
            message="清理失败",
            deleted_records=0,
            deleted_files=0,
            error=str(e)
        )

@app.get("/download/non-similar", summary="下载非相似图片")
async def download_non_similar_images():
    """
    下载所有非相似图片（单独成组的图片）的压缩包
    
    返回一个包含所有非相似图片的 ZIP 文件。
    图片在 ZIP 中以其 ID 命名。
    """
    try:
        from database import db_manager
        
        # 获取所有非相似图片
        non_similar_images = db_manager.get_non_similar_images()
        
        if not non_similar_images:
            raise HTTPException(
                status_code=404,
                detail="没有找到非相似图片"
            )
        
        app_logger.info(f"准备打包 {len(non_similar_images)} 个非相似图片")
        
        # 创建内存中的 ZIP 文件
        zip_buffer = io.BytesIO()
        
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            for img in non_similar_images:
                image_id = img['id']
                storage_path = img['storage_path']
                
                # 构建完整的文件路径
                full_path = STORAGE_CONFIG['storage_root'] / storage_path
                
                if full_path.exists():
                    # 将图片添加到 ZIP，使用 ID 作为文件名
                    zip_file.write(full_path, f"{image_id}.jpg")
                    app_logger.debug(f"添加图片到 ZIP: {image_id}")
                else:
                    app_logger.warning(f"图片文件不存在: {storage_path}")
        
        # 重置缓冲区位置到开始
        zip_buffer.seek(0)
        
        # 生成文件名（包含时间戳）
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"non_similar_images_{timestamp}.zip"
        
        app_logger.info(f"成功创建压缩包: {filename}，包含 {len(non_similar_images)} 个图片")
        
        # 返回流式响应
        return StreamingResponse(
            io.BytesIO(zip_buffer.getvalue()),
            media_type="application/zip",
            headers={
                "Content-Disposition": f"attachment; filename={filename}"
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        app_logger.error(f"下载非相似图片异常: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"服务器内部错误: {str(e)}"
        )

@app.get("/health", summary="健康检查")
async def health_check():
    """健康检查端点"""
    try:
        # 简单的数据库连通性检查
        from database import db_manager
        with db_manager.get_connection():
            pass
        
        return {
            "status": "healthy",
            "database": "connected",
            "timestamp": "2024-11-18"
        }
    except Exception as e:
        app_logger.error(f"健康检查失败: {e}")
        return Response(
            content=f'{{"status": "unhealthy", "error": "{str(e)}"}}',
            status_code=503,
            media_type="application/json"
        )

# 错误处理器
@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """全局异常处理器"""
    app_logger.error(f"未处理的异常: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": "服务器内部错误",
            "error_code": "INTERNAL_ERROR"
        }
    )