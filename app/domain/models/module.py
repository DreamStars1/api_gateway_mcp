"""模块领域模型

定义 API 模块的领域实体。
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class Module(BaseModel):
    """API 模块实体
    
    表示一个从 /swagger-resources 发现的 API Group。
    
    Attributes:
        name: 模块名称，如 "core", "aireport"
        is_active: 是否活跃（True=活跃，False=不活跃），系统判定是否能从 swagger 查询到该模块
        manual_control: 手动控制是否提供服务（True=提供，False=不提供）
            0=默认关闭 (视为不可信), 1=人工开启 (视为可信)
            只有此字段为 1 时，MCP 才会暴露该模块
        last_check_time: 最后检查时间
        created_at: 创建时间
        updated_at: 更新时间
    """
    name: str = Field(..., description="模块名称")
    is_active: bool = Field(default=True, description="是否活跃")
    manual_control: bool = Field(default=False, description="手动控制是否提供服务")
    last_check_time: Optional[datetime] = Field(default=None, description="最后检查时间")
    created_at: Optional[datetime] = Field(default=None, description="创建时间")
    updated_at: Optional[datetime] = Field(default=None, description="更新时间")
