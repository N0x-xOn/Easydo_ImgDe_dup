#!/usr/bin/env python3
"""
主启动文件 - 启动图片去重系统
"""
import sys
import uvicorn
from config import API_CONFIG
from logger import get_app_logger

# 获取应用日志器
app_logger = get_app_logger()

def main():
    """启动API服务器"""
    # 系统兼容性检查
    try:
        from check_system import check_system
        if not check_system():
            app_logger.error("系统兼容性检查未通过，请解决上述问题后重试")
            sys.exit(1)
    except ImportError:
        app_logger.warning("未找到 check_system 模块，跳过系统检查")
    except Exception as e:
        app_logger.warning(f"系统检查时发生错误: {e}，继续启动...")
    
    app_logger.info(f"服务地址: http://{API_CONFIG['host']}:{API_CONFIG['port']}")
    app_logger.info(f"API文档: http://{API_CONFIG['host']}:{API_CONFIG['port']}/docs")
    app_logger.info(f"WebUI: http://{API_CONFIG['host']}:{API_CONFIG['port']}/static/index.html")
    
    uvicorn.run(
        "api:app",
        host=API_CONFIG['host'],
        port=API_CONFIG['port'],
        reload=API_CONFIG['debug'],
        log_level="warning"  # uvicorn自己的日志降级，我们用自己的日志系统
    )

if __name__ == "__main__":
    main()
