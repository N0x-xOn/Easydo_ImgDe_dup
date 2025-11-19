-- 图片去重与相似度分组系统数据库初始化脚本
-- 需要 PostgreSQL 15+ 和 pgvector 扩展

-- 确保 pgvector 扩展已启用
CREATE EXTENSION IF NOT EXISTS vector;

-- 创建核心表：image_vectors
CREATE TABLE IF NOT EXISTS image_vectors (
    -- 图片的唯一ID，由其内容的SHA-256哈希生成，作为主键
    id TEXT PRIMARY KEY,
    
    -- 该图片所属相似组的"代表ID"。外键自引用到本表的id字段。
    -- 如果一张图片是其所在组的代表，则 group_id = id。
    group_id TEXT,
    
    -- 由 imagededup CNN 模型生成的 1024 维特征向量
    vector VECTOR(1024),
    
    -- 图片在存储系统中的相对路径，用于访问
    storage_path TEXT NOT NULL,
    
    -- 记录创建时间
    created_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- 添加约束：group_id 不能为空
    CONSTRAINT group_id_not_null CHECK (group_id IS NOT NULL)
);

-- 为 group_id 添加外键约束，确保数据完整性
-- 注意：这里使用 DEFERRABLE INITIALLY DEFERRED 来处理插入时的循环引用问题
ALTER TABLE image_vectors 
ADD CONSTRAINT fk_group_id 
FOREIGN KEY (group_id) 
REFERENCES image_vectors(id) 
DEFERRABLE INITIALLY DEFERRED;

-- 为向量列创建 HNSW 索引，用于高性能的近似最近邻搜索（使用余弦距离）
-- 这个索引对相似度查询的性能至关重要
CREATE INDEX IF NOT EXISTS idx_image_vectors_vector_cosine 
ON image_vectors 
USING hnsw (vector vector_cosine_ops);

-- 为 group_id 创建 B-tree 索引，这对分组查询和合并操作至关重要
CREATE INDEX IF NOT EXISTS idx_image_vectors_group_id 
ON image_vectors (group_id);

-- 为 created_at 创建索引，用于时间排序查询
CREATE INDEX IF NOT EXISTS idx_image_vectors_created_at 
ON image_vectors (created_at);

-- 创建复合索引用于组内查询优化
CREATE INDEX IF NOT EXISTS idx_image_vectors_group_created 
ON image_vectors (group_id, created_at);

-- 插入一些元数据信息（可选）
CREATE TABLE IF NOT EXISTS system_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 插入系统版本信息
INSERT INTO system_metadata (key, value) 
VALUES ('schema_version', '1.0.0')
ON CONFLICT (key) DO UPDATE SET 
    value = EXCLUDED.value,
    updated_at = NOW();

-- 创建触发器来自动更新 updated_at 字段
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_system_metadata_updated_at 
BEFORE UPDATE ON system_metadata 
FOR EACH ROW 
EXECUTE FUNCTION update_updated_at_column();

-- 创建一些有用的视图

-- 视图：每个组的统计信息
CREATE OR REPLACE VIEW group_statistics AS
SELECT 
    group_id,
    COUNT(*) AS member_count,
    MIN(created_at) AS first_added,
    MAX(created_at) AS last_added,
    -- 计算组的"年龄"
    EXTRACT(EPOCH FROM (NOW() - MIN(created_at))) / 3600 AS age_hours
FROM image_vectors
GROUP BY group_id
ORDER BY member_count DESC, group_id;

-- 视图：只显示有多个成员的组
CREATE OR REPLACE VIEW duplicate_groups AS
SELECT 
    gs.*,
    -- 使用 json_agg 聚合组成员信息
    (
        SELECT json_agg(
            json_build_object(
                'id', iv.id,
                'storage_path', iv.storage_path,
                'created_at', iv.created_at,
                'is_representative', iv.id = iv.group_id
            ) ORDER BY iv.created_at ASC
        )
        FROM image_vectors iv 
        WHERE iv.group_id = gs.group_id
    ) AS members
FROM group_statistics gs
WHERE gs.member_count > 1;