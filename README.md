# Easydo_ImgDe_dup

<div align="center">

基于深度学习的图片去重和相似度分组系统，提供完整的 RESTful API 和 Web UI

[](https://www.python.org/downloads/)
[](https://fastapi.tiangolo.com/)
[](https://www.postgresql.org/)
[](https://www.google.com/search?q=LICENSE)

[功能特性](https://www.google.com/search?q=%23-%E5%8A%9F%E8%83%BD%E7%89%B9%E6%80%A7) •
[快速开始](https://www.google.com/search?q=%23-%E5%BF%AB%E9%80%9F%E5%BC%80%E5%A7%8B) •
[配置说明](https://www.google.com/search?q=%23-%E9%85%8D%E7%BD%AE%E8%AF%B4%E6%98%8E) •
[API文档](https://www.google.com/search?q=%23-api%E6%96%87%E6%A1%A3) •
[开发指南](https://www.google.com/search?q=%23-%E5%BC%80%E5%8F%91%E6%8C%87%E5%8D%97)

</div>

## 功能特性

### 核心功能

  * **智能去重**: SHA-256 内容哈希去重 + CNN 特征相似度检测
  * **相似度分组**: 使用 ViT-B/16 模型自动将相似图片分组
  * **批量处理**: 支持单张上传和 ZIP 批量上传
  * **Web UI**: 现代化的 Bootstrap 界面，支持拖拽上传
  * **高性能**: pgvector HNSW 索引，毫秒级相似度搜索
  * **完整日志**: 双通道日志系统（访问日志 + 应用日志）

### 技术亮点

  * **增量处理**: 实时更新相似度分组，无需重建索引
  * **事务安全**: 所有数据库操作在事务中执行
  * **懒加载**: 前端图片懒加载 + 缩略图优化
  * **系统检查**: 启动前自动检测 CPU 指令集、GPU 支持等

## 快速开始

本项目通过`uv`来进行环境和依赖管理，请提前[安装uv](https://uv.doczh.com/getting-started/installation/#_2)

### 系统要求

  * **Python**: 3.9 - 3.12
  * **PostgreSQL**: 15+ (需安装 pgvector 扩展)
  * **CPU**: x86_64 (推荐支持 AVX2) 或 ARM64
  * **内存**: 最低 2GB RAM
  * **磁盘**: 根据图片数量而定

你可以通过如下命令执行快速检查：

```shell
uv run python -c "from check_system import check_system; check_system()" && echo "CHECK PASSED"
```

### 1. 数据库准备（Docker 方式）

```bash
# 启动 PostgreSQL 15 容器并安装 pgvector
docker run --name postgres-pgvector \
  -e POSTGRES_DB=image_dedup \
  -e POSTGRES_USER=postgres \
  -e POSTGRES_PASSWORD=password \
  -p 5432:5432 \
  -d pgvector/pgvector:pg18-trixi

# 初始化数据库（确保 schema.sql 文件存在）
psql -h localhost -U postgres -d image_dedup -f schema.sql
```

或者使用项目提供的脚本：

```bash
uv run python init_db.py
```

### 2. 项目安装 (推荐使用 uv)

```bash
# 1. 克隆项目
git clone https://github.com/N0x-xOn/Easydo_ImgDe_dup.git
cd Easydo_ImgDe_dup

# 2. 创建虚拟环境并安装依赖
uv venv
source .venv/bin/activate  # Linux/Mac

# 3. 同步依赖
uv sync

# 4. 运行系统检查
uv run python -c "from check_system import check_system; check_system()" && echo "CHECK PASSED"

# 5. 配置环境变量
cp .env.example .env
# 编辑 .env 文件，填入数据库连接信息
```

### 3. 启动服务

```bash
# 启动 API 服务
uv run python main.py

# 或直接使用 uvicorn 启动
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

访问 `http://localhost:8000` 查看 Web UI！

## 配置说明

### 环境变量

创建 `.env` 文件（基于 `.env.example`）：

```env
# 数据库配置
DB_HOST=localhost
DB_PORT=5432
DB_NAME=image_dedup
DB_USER=postgres
DB_PASSWORD=your_password

# 图片处理配置
SIMILARITY_THRESHOLD=0.9
COSINE_DISTANCE_THRESHOLD=0.1
MAX_IMAGE_WIDTH=1024
MAX_IMAGE_HEIGHT=1024
JPEG_QUALITY=90

# 存储配置
STORAGE_ROOT=./storage

# API 配置
API_HOST=0.0.0.0
API_PORT=8000
API_DEBUG=false
```

### 相似度阈值调整

相似度阈值可以在 `.env` 文件中设置，或在 `config.py` 中修改：

```python
IMAGE_CONFIG = {
    'similarity_threshold': 0.9,  # 相似度阈值
    'cosine_distance_threshold': 0.1,  # 对应的余弦距离
}
```

> 当时用本项目默认的模型时，使用默认阀值配置即可。若需要使用自定义模型，你可以在`image_processor.py`文件中找到`custom_CNN_model`变量。自定义模型需符合imagededup库规范

## API 文档

服务启动后访问：

  * **Swagger UI**: `http://localhost:8000/docs`
  * **Web UI**: `http://localhost:8000`

### 主要接口

| 方法 | 路径 | 描述 |
| :--- | :--- | :--- |
| `POST` | `/upload` | 上传单张图片 |
| `POST` | `/upload/batch` | 批量上传（ZIP） |
| `GET` | `/api/images/light` | 获取所有图片（轻量） |
| `GET` | `/api/groups/light` | 获取相似组（轻量） |
| `GET` | `/images/{id}/file` | 下载图片 |
| `GET` | `/images/{id}/thumbnail?size=200` | 获取缩略图 |
| `DELETE` | `/images/{id}` | 删除图片 |
| `GET` | `/api/statistics/light` | 获取统计信息 |
| `GET` | `/download/non-similar` | 下载非相似图片 |

## 核心工作流

### 图片上传处理流程

1.  **图片标准化**: 转换为 RGB，调整尺寸，保存为高质量 JPEG
2.  **生成唯一ID**: 对标准化后的图片计算 SHA-256 哈希
3.  **物理去重检查**: 查询数据库，如果 ID 已存在则跳过
4.  **存储文件**: 按照分层目录结构保存图片文件
5.  **特征提取**: 使用 CNN 模型生成 1024 维特征向量
6.  **智能分组**: 查找相似图片并自动合并分组

### 相似度分组算法

  * 使用余弦距离衡量图片相似度，默认阈值为 0.10 (相似度 90%)，可根据实际情况微调
  * 新图片与所有现有图片进行相似度比较
  * 如果找到相似图片，将相关组合并，选择字典序最小的 ID 作为组代表
  * 所有数据库操作在事务中执行，保证数据一致性

## 开发指南

### 项目结构

```
Easydo_ImgDe_dup/
├── main.py              # 应用入口
├── api.py               # FastAPI 路由
├── core.py              # 业务逻辑
├── database.py          # 数据库操作
├── image_processor.py   # 图片处理
├── config.py            # 配置管理
├── logger.py            # 日志配置
├── check_system.py      # 系统检查
├── init_db.py           # 数据库初始化
├── schema.sql           # 数据库表结构
├── pyproject.toml       # 项目配置
├── .env.example         # 环境变量模板
└── examples/            # 使用示例
```

### 使用 uv 进行开发

```bash
# 添加开发依赖
uv add --dev pytest pytest-asyncio black

# 运行测试
uv run pytest

# 代码格式化
uv run black .

# 添加新依赖
uv add fastapi --version ">=0.110.0"

# 更新所有依赖
uv sync --upgrade
```

### 日志系统

项目使用双通道日志系统，日志文件默认保存在 `./logs` 目录：

  * **访问日志**: `logs/access.log`, `logs/access_error.log`
  * **应用日志**: `logs/YYYY-MM-DD.log` (按天切割)

### 性能优化

  * **HNSW 索引**: 用于高性能向量相似度搜索
  * **分层存储**: 避免单目录文件过多
  * **前端优化**: 图片懒加载、缩略图支持、LRU 缓存
  * **后端优化**: 轻量级 API、连接池管理

## 许可证

本项目采用 MIT 许可证 - 详见 [LICENSE](https://www.google.com/search?q=LICENSE) 文件

## 贡献指南

欢迎提交 Issue 和 Pull Request！

1.  Fork 本仓库
2.  创建特性分支 (`git checkout -b feature/AmazingFeature`)
3.  提交改动 (`git commit -m 'Add some AmazingFeature'`)
4.  推送到分支 (`git push origin feature/AmazingFeature`)
5.  开启 Pull Request

## 联系方式

  * 项目主页: `https://github.com/N0x-xOn/Easydo_ImgDe_dup`
  * 问题反馈: `https://github.com/N0x-xOn/Easydo_ImgDe_dup/issues`

-----

<div align="center">

Made with ❤️ by Shaw

</div>