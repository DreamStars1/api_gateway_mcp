"""配置管理工具

提供配置的读取和持久化功能，支持从 .env 文件读取和更新配置。
"""
import os
import re
from pathlib import Path
from typing import Optional

from app.infrastructure.config import settings


def get_env_file_path() -> Path:
    """获取 .env 文件路径
    
    Returns:
        Path: .env 文件路径
    """
    return settings.project_root / ".env"


def update_env_file(key: str, value: str) -> bool:
    """更新 .env 文件中的配置项
    
    Args:
        key: 配置项名称（环境变量名）
        value: 配置项值
        
    Returns:
        bool: 是否成功更新
    """
    env_file = get_env_file_path()
    
    # 如果 .env 文件不存在，创建它
    if not env_file.exists():
        env_file.touch()
    
    # 读取现有内容
    try:
        with open(env_file, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception:
        lines = []
    
    # 查找并更新或添加配置项
    key_pattern = re.compile(rf"^{re.escape(key)}\s*=", re.IGNORECASE)
    found = False
    new_lines = []
    
    for line in lines:
        if key_pattern.match(line):
            # 找到现有配置，更新它
            new_lines.append(f"{key}={value}\n")
            found = True
        else:
            new_lines.append(line)
    
    # 如果没找到，添加新配置
    if not found:
        # 确保文件末尾有换行
        if new_lines and not new_lines[-1].endswith("\n"):
            new_lines[-1] = new_lines[-1] + "\n"
        new_lines.append(f"{key}={value}\n")
    
    # 写回文件
    try:
        with open(env_file, "w", encoding="utf-8") as f:
            f.writelines(new_lines)
        return True
    except Exception:
        return False


def get_env_value(key: str) -> Optional[str]:
    """从 .env 文件读取配置项值
    
    Args:
        key: 配置项名称（环境变量名）
        
    Returns:
        Optional[str]: 配置项值，如果不存在则返回 None
    """
    env_file = get_env_file_path()
    
    if not env_file.exists():
        return None
    
    try:
        with open(env_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                # 跳过注释和空行
                if not line or line.startswith("#"):
                    continue
                
                # 解析 KEY=VALUE 格式
                if "=" in line:
                    env_key, env_value = line.split("=", 1)
                    env_key = env_key.strip()
                    env_value = env_value.strip()
                    
                    # 移除引号（如果有）
                    if env_value.startswith('"') and env_value.endswith('"'):
                        env_value = env_value[1:-1]
                    elif env_value.startswith("'") and env_value.endswith("'"):
                        env_value = env_value[1:-1]
                    
                    if env_key.upper() == key.upper():
                        return env_value
    except Exception:
        pass
    
    return None
