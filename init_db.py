#!/usr/bin/env python3
"""
数据库初始化脚本
"""
import sys
import os
import subprocess
from pathlib import Path

from database import db_manager
from config import DATABASE_CONFIG

def create_database():
    """创建数据库（如果不存在）"""
    print("[DB] 检查数据库是否存在...")
    
    # 连接到默认的postgres数据库来创建目标数据库
    temp_config = DATABASE_CONFIG.copy()
    target_db = temp_config['database']
    temp_config['database'] = 'postgres'
    
    try:
        import psycopg2
        conn = psycopg2.connect(**temp_config)
        conn.autocommit = True
        
        with conn.cursor() as cursor:
            # 检查数据库是否存在
            cursor.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s",
                (target_db,)
            )
            
            if cursor.fetchone():
                print(f"[OK] 数据库 {target_db} 已存在")
            else:
                # 创建数据库
                cursor.execute(f'CREATE DATABASE "{target_db}"')
                print(f"[OK] 数据库 {target_db} 创建成功")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"[ERROR] 数据库操作失败: {e}")
        return False

def run_schema():
    """执行schema.sql初始化表结构"""
    print("\n[SCHEMA] 初始化数据库表结构...")
    
    schema_file = Path(__file__).parent / "schema.sql"
    if not schema_file.exists():
        print(f"[ERROR] schema.sql 文件不存在: {schema_file}")
        return False
    
    try:
        # 使用psql命令执行schema
        cmd = [
            'psql',
            '-h', DATABASE_CONFIG['host'],
            '-p', str(DATABASE_CONFIG['port']),
            '-U', DATABASE_CONFIG['user'],
            '-d', DATABASE_CONFIG['database'],
            '-f', str(schema_file)
        ]
        
        env = os.environ.copy()
        env['PGPASSWORD'] = DATABASE_CONFIG['password']
        
        result = subprocess.run(cmd, env=env, capture_output=True, text=True)
        
        if result.returncode == 0:
            print("[OK] 数据库表结构初始化成功")
            return True
        else:
            print(f"[ERROR] 初始化失败: {result.stderr}")
            return False
            
    except FileNotFoundError:
        print("[ERROR] 未找到 psql 命令，请确保已安装 PostgreSQL 客户端")
        return False
    except Exception as e:
        print(f"[ERROR] 执行schema失败: {e}")
        return False

def test_connection():
    """测试数据库连接"""
    print("\n[CONN] 测试数据库连接...")
    
    try:
        with db_manager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT version()")
                version = cursor.fetchone()
                print(f"[OK] 连接成功: {version}")
                
                # 检查pgvector扩展
                cursor.execute(
                    "SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname = 'vector')"
                )
                has_vector = cursor.fetchone()
                
                if has_vector:
                    print("[OK] pgvector 扩展已安装")
                else:
                    print("[WARN] pgvector 扩展未安装，请手动安装")
                
                # 检查表是否存在
                cursor.execute("""
                    SELECT EXISTS (
                        SELECT 1 FROM information_schema.tables 
                        WHERE table_name = 'image_vectors'
                    )
                """)
                has_table = cursor.fetchone()
                
                if has_table:
                    print("[OK] image_vectors 表已存在")
                    
                    # 查询记录数
                    cursor.execute("SELECT COUNT(*) FROM image_vectors")
                    count = cursor.fetchone()
                    print(f"[STATS] 当前记录数: {count}")
                else:
                    print("[WARN] image_vectors 表不存在")
                
        return True
        
    except Exception as e:
        print(f"[ERROR] 连接测试失败: {e}")
        return False

def main():
    """主函数"""
    print("[START] 数据库初始化脚本")
    print("=" * 40)
    
    print(f"目标数据库: {DATABASE_CONFIG['host']}:{DATABASE_CONFIG['port']}/{DATABASE_CONFIG['database']}")
    print(f"用户: {DATABASE_CONFIG['user']}")
    
    # 步骤1: 创建数据库
    if not create_database():
        return 1
    
    # 步骤2: 初始化表结构
    if not run_schema():
        print("\n[TIP] 手动初始化方法:")
        print(f"psql -h {DATABASE_CONFIG['host']} -U {DATABASE_CONFIG['user']} -d {DATABASE_CONFIG['database']} -f schema.sql")
        return 1
    
    # 步骤3: 测试连接
    if not test_connection():
        return 1
    
    print("\n[DONE] 数据库初始化完成！")
    print("\n[NOTE] 后续步骤:")
    print("1. 运行 python start.py 启动服务")
    print("2. 访问 http://localhost:8000/docs 查看API文档")
    print("3. 使用示例脚本测试功能")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())