#!/usr/bin/env python3
"""
系统兼容性检查模块
在启动前检测系统是否满足运行要求
"""
import sys
import platform
import subprocess
from typing import Dict, List, Tuple


class SystemChecker:
    """系统兼容性检查器"""
    
    def __init__(self):
        self.issues = []
        self.warnings = []
        self.info = []
    
    def check_all(self) -> bool:
        """
        执行所有检查
        
        Returns:
            是否通过所有必要检查
        """
        print("=" * 60)
        print("System Compatibility Check")
        print("=" * 60)
        
        # CPU 指令集检查
        self._check_cpu_instructions()
        
        # GPU 检查
        self._check_gpu()
        
        # 依赖库检查
        self._check_dependencies()
        
        # 打印结果
        self._print_results()
        
        # 返回是否有致命问题
        return len(self.issues) == 0
    
    def _check_cpu_instructions(self):
        """检查 CPU 指令集支持"""
        system = platform.system()
        machine = platform.machine()
        
        self.info.append(f"[INFO] 系统: {system} ({machine})")
        
        # 检查 CPU 架构
        if machine.lower() in ['x86_64', 'amd64', 'i386', 'i686']:
            # x86 架构
            try:
                import cpuinfo
                info = cpuinfo.get_cpu_info()
                
                # 检查关键指令集
                flags = info.get('flags', [])
                
                # PyTorch/TensorFlow 通常需要的指令集
                required_instructions = {
                    'sse': 'SSE',
                    'sse2': 'SSE2',
                    'sse3': 'SSE3',
                    'ssse3': 'SSSE3',
                    'sse4_1': 'SSE4.1',
                    'sse4_2': 'SSE4.2',
                }
                
                recommended_instructions = {
                    'avx': 'AVX',
                    'avx2': 'AVX2',
                    'fma': 'FMA',
                }
                
                # 检查必需指令集
                missing_required = []
                for flag, name in required_instructions.items():
                    if flag not in flags:
                        missing_required.append(name)
                
                if missing_required:
                    self.issues.append(
                        f"[ERROR] CPU 缺少必需指令集: {', '.join(missing_required)}\n"
                        f"   某些深度学习库可能无法运行"
                    )
                else:
                    self.info.append("[OK] CPU 支持基本指令集 (SSE/SSE2/SSE3/SSE4)")
                
                # 检查推荐指令集
                missing_recommended = []
                for flag, name in recommended_instructions.items():
                    if flag not in flags:
                        missing_recommended.append(name)
                
                if missing_recommended:
                    self.warnings.append(
                        f"[WARN]CPU 缺少推荐指令集: {', '.join(missing_recommended)}\n"
                        f"   性能可能不是最优"
                    )
                else:
                    self.info.append("[OK] CPU 支持高级指令集 (AVX/AVX2/FMA)")
                
            except ImportError:
                self.warnings.append(
                    "[WARN]无法检测 CPU 指令集 (缺少 py-cpuinfo)\n"
                    "   可通过 'uv pip install py-cpuinfo' 安装"
                )
        
        elif machine.lower() in ['arm64', 'aarch64']:
            # ARM 架构 (如 Apple Silicon)
            self.info.append("[OK] ARM64 架构 (支持)")
            if system == 'Darwin':
                self.info.append("[OK] Apple Silicon 检测到 (原生支持)")
        
        else:
            self.warnings.append(f"[WARN]未知 CPU 架构: {machine}")
    
    def _check_gpu(self):
        """检查 GPU 支持"""
        # 检查 NVIDIA GPU (CUDA)
        cuda_available = False
        try:
            result = subprocess.run(
                ['nvidia-smi'], 
                capture_output=True, 
                text=True, 
                timeout=5
            )
            if result.returncode == 0:
                cuda_available = True
                # 解析 GPU 信息
                lines = result.stdout.split('\n')
                for line in lines:
                    if 'CUDA Version' in line:
                        self.info.append(f"[OK] NVIDIA GPU 检测到")
                        break
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        
        # 检查 AMD GPU (ROCm)
        rocm_available = False
        try:
            result = subprocess.run(
                ['rocm-smi'], 
                capture_output=True, 
                text=True, 
                timeout=5
            )
            if result.returncode == 0:
                rocm_available = True
                self.info.append("[OK] AMD GPU (ROCm) 检测到")
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        
        # 检查 Apple Metal
        metal_available = False
        if platform.system() == 'Darwin':
            try:
                # 检查是否有 Metal 支持
                result = subprocess.run(
                    ['system_profiler', 'SPDisplaysDataType'],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                if 'Metal' in result.stdout:
                    metal_available = True
                    self.info.append("[OK] Apple Metal 检测到")
            except (FileNotFoundError, subprocess.TimeoutExpired):
                pass
        
        if not (cuda_available or rocm_available or metal_available):
            self.info.append(
                "[INFO]未检测到 GPU 加速\n"
                "   将使用 CPU 运行 (速度较慢但功能完整)"
            )
    
    def _check_dependencies(self):
        """检查关键依赖库"""
        critical_packages = [
            ('PIL', 'Pillow', '图像处理'),
            ('psycopg2', 'psycopg2-binary', '数据库连接'),
            ('fastapi', 'fastapi', 'Web框架'),
            ('uvicorn', 'uvicorn', 'ASGI服务器'),
        ]
        
        optional_packages = [
            ('torch', 'torch', 'PyTorch (imagededup依赖)'),
            ('imagededup', 'imagededup', '图像去重'),
        ]
        
        # 检查关键依赖
        missing_critical = []
        for module_name, package_name, description in critical_packages:
            try:
                __import__(module_name)
                self.info.append(f"[OK] {description}: {package_name}")
            except ImportError:
                missing_critical.append((package_name, description))
        
        if missing_critical:
            packages = ', '.join([pkg for pkg, _ in missing_critical])
            self.issues.append(
                f"[ERROR] 缺少关键依赖: {packages}\n"
                f"   请运行: uv sync"
            )
        
        # 检查可选依赖
        missing_optional = []
        for module_name, package_name, description in optional_packages:
            try:
                __import__(module_name)
                self.info.append(f"[OK] {description}: {package_name}")
            except ImportError:
                missing_optional.append((package_name, description))
        
        if missing_optional:
            packages = ', '.join([pkg for pkg, _ in missing_optional])
            self.warnings.append(
                f"[WARN]缺少可选依赖: {packages}\n"
                f"   请运行: uv sync"
            )
    
    def _print_results(self):
        """打印检查结果"""
        print()
        
        # 打印信息
        if self.info:
            for msg in self.info:
                print(msg)
        
        # 打印警告
        if self.warnings:
            print()
            print("[WARN]警告:")
            for msg in self.warnings:
                print(f"   {msg}")
        
        # 打印错误
        if self.issues:
            print()
            print("[ERROR] 错误:")
            for msg in self.issues:
                print(f"   {msg}")
        
        print()
        print("=" * 60)
        
        if self.issues:
            print("[ERROR] 系统检查未通过，请解决上述问题后重试")
            print("=" * 60)
        elif self.warnings:
            print("[WARN]系统检查通过，但存在警告")
            print("=" * 60)
        else:
            print("[OK] 系统检查全部通过")
            print("=" * 60)
        print()


def check_system() -> bool:
    """
    执行系统兼容性检查
    
    Returns:
        是否通过检查
    """
    checker = SystemChecker()
    return checker.check_all()


if __name__ == "__main__":
    passed = check_system()
    sys.exit(0 if passed else 1)
