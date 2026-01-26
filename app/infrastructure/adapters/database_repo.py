"""数据库仓库实现

SQLite 数据库操作，实现模块管理功能。
"""
import sqlite3
import json
from typing import List, Optional, Dict, Any
from datetime import datetime

from app.domain.models.module import Module
from app.infrastructure.config import settings


class DatabaseRepository:
    """数据库仓库
    
    负责 SQLite 数据库的 CRUD 操作。
    所有面向 MCP 的查询必须强制附加条件: WHERE is_active = 1 AND manual_control = 1
    确保 LLM 永远不会接触到未经人工审核的"垃圾接口"。
    
    Attributes:
        db_path: 数据库文件路径
    """
    
    def __init__(self, db_path: str):
        """初始化数据库仓库
        
        Args:
            db_path: 数据库文件路径
            
        Raises:
            FileNotFoundError: 如果 schema.sql 文件不存在
            sqlite3.Error: 如果数据库初始化失败
        """
        self.db_path = db_path
        
        # 初始化数据库结构
        self._init_database()
    
    def _init_database(self) -> None:
        """初始化数据库结构
        
        读取 database/schema.sql 并执行，如果表已存在则跳过。
        """
        schema_path = settings.project_root / "database" / "schema.sql"
        
  
        if not schema_path.exists():
            raise FileNotFoundError(f"Schema file not found: {schema_path}")
        
        with open(schema_path, "r", encoding="utf-8") as f:
            schema_sql = f.read()
        
        # 执行 SQL（IF NOT EXISTS 会跳过已存在的表）
        # SQLite 的 executescript 支持多语句，但需要确保语句以分号分隔
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.executescript(schema_sql)
            conn.commit()
        finally:
            conn.close()
    
    def get_modules(self, include_inactive: bool = False) -> List[Module]:
        """查询模块列表
        
        Args:
            include_inactive: 如果为 True，返回所有模块；如果为 False，只返回活跃且提供服务的模块
            
        Returns:
            List[Module]: 模块列表
            
        Note:
            默认只返回 is_active=1 AND manual_control=1 的模块（MCP 查询）
        """
        if include_inactive:
            query = "SELECT name, is_active, manual_control, last_check_time, created_at, updated_at FROM api_modules"
            params = ()
        else:
            # MCP 查询：只返回活跃且提供服务的模块
            query = """
                SELECT name, is_active, manual_control, last_check_time, created_at, updated_at 
                FROM api_modules 
                WHERE is_active = 1 AND manual_control = 1
            """
            params = ()
        
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = cursor.fetchall()
            
            modules = []
            for row in rows:
                modules.append(Module(
                    name=row["name"],
                    is_active=bool(row["is_active"]),
                    manual_control=bool(row["manual_control"]),
                    last_check_time=self._parse_datetime(row["last_check_time"]),
                    created_at=self._parse_datetime(row["created_at"]),
                    updated_at=self._parse_datetime(row["updated_at"]),
                ))
            
            return modules
        finally:
            conn.close()
    
    def insert_module(
        self, 
        name: str, 
        is_active: bool = True, 
        manual_control: bool = False
    ) -> None:
        """插入新模块
        
        Args:
            name: 模块名称
            is_active: 是否活跃，默认为 True
            manual_control: 是否提供服务，默认为 False（新发现的模块默认不提供服务）
            
        Raises:
            sqlite3.IntegrityError: 如果模块名称已存在
        """
        query = """
            INSERT INTO api_modules (name, is_active, manual_control, last_check_time)
            VALUES (?, ?, ?, datetime('now'))
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (name, int(is_active), int(manual_control)))
            conn.commit()
        finally:
            conn.close()
    
    def update_module_status(self, name: str, is_active: bool) -> None:
        """更新模块活跃状态
        
        Args:
            name: 模块名称
            is_active: 是否活跃
        """
        query = """
            UPDATE api_modules 
            SET is_active = ?, updated_at = datetime('now')
            WHERE name = ?
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (int(is_active), name))
            conn.commit()
        finally:
            conn.close()
    
    def update_module_check_time(self, name: str) -> None:
        """更新模块最后检查时间
        
        Args:
            name: 模块名称
        """
        query = """
            UPDATE api_modules 
            SET last_check_time = datetime('now'), updated_at = datetime('now')
            WHERE name = ?
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (name,))
            conn.commit()
        finally:
            conn.close()
    
    def get_module_by_name(self, name: str) -> Optional[Module]:
        """根据名称查询模块
        
        Args:
            name: 模块名称
            
        Returns:
            Optional[Module]: 模块对象，如果不存在则返回 None
        """
        query = """
            SELECT name, is_active, manual_control, last_check_time, created_at, updated_at
            FROM api_modules
            WHERE name = ?
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, (name,))
            row = cursor.fetchone()
            
            if row is None:
                return None
            
            return Module(
                name=row["name"],
                is_active=bool(row["is_active"]),
                manual_control=bool(row["manual_control"]),
                last_check_time=self._parse_datetime(row["last_check_time"]),
                created_at=self._parse_datetime(row["created_at"]),
                updated_at=self._parse_datetime(row["updated_at"]),
            )
        finally:
            conn.close()
    
    def update_manual_control(self, name: str, enabled: bool) -> None:
        """更新人工控制状态（开启/关闭服务）
        
        Args:
            name: 模块名称
            enabled: 是否启用服务（True=发布给 MCP，False=仅管理员可见）
        """
        query = """
            UPDATE api_modules 
            SET manual_control = ?, updated_at = datetime('now')
            WHERE name = ?
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (int(enabled), name))
            conn.commit()
        finally:
            conn.close()
    
    def module_exists(self, name: str) -> bool:
        """检查模块是否存在
        
        Args:
            name: 模块名称
            
        Returns:
            bool: 如果模块存在返回 True，否则返回 False
        """
        query = "SELECT 1 FROM api_modules WHERE name = ? LIMIT 1"
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (name,))
            return cursor.fetchone() is not None
        finally:
            conn.close()
    
    def _parse_datetime(self, value: Optional[str]) -> Optional[datetime]:
        """解析 SQLite 的 DATETIME 字符串为 Python datetime 对象
        
        Args:
            value: SQLite DATETIME 字符串，格式为 "YYYY-MM-DD HH:MM:SS"
            
        Returns:
            Optional[datetime]: datetime 对象，如果 value 为 None 则返回 None
        """
        if value is None:
            return None
        
        try:
            # SQLite 的 DATETIME 格式: "YYYY-MM-DD HH:MM:SS"
            return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
        except (ValueError, TypeError):
            return None
    
    # ========== 快照管理方法 ==========
    
    def save_snapshot(self, module_name: str, content_json: str, content_hash: str) -> None:
        """保存或更新 Swagger 快照
        
        Args:
            module_name: 模块名
            content_json: Swagger JSON 内容（字符串格式）
            content_hash: MD5 哈希值
        """
        query = """
            INSERT OR REPLACE INTO api_snapshots (module_name, content_json, content_hash, updated_at)
            VALUES (?, ?, ?, datetime('now'))
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (module_name, content_json, content_hash))
            conn.commit()
        finally:
            conn.close()
    
    def get_snapshot(self, module_name: str) -> Optional[Dict[str, Any]]:
        """获取 Swagger 快照
        
        Args:
            module_name: 模块名
            
        Returns:
            Optional[Dict[str, Any]]: Swagger JSON 对象，如果不存在则返回 None
        """
        query = "SELECT content_json FROM api_snapshots WHERE module_name = ?"
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (module_name,))
            row = cursor.fetchone()
            if row:
                return json.loads(row[0])
            return None
        finally:
            conn.close()
    
    def get_snapshot_hash(self, module_name: str) -> Optional[str]:
        """获取快照的哈希值
        
        Args:
            module_name: 模块名
            
        Returns:
            Optional[str]: 哈希值，如果不存在则返回 None
        """
        query = "SELECT content_hash FROM api_snapshots WHERE module_name = ?"
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (module_name,))
            row = cursor.fetchone()
            if row:
                return row[0]
            return None
        finally:
            conn.close()
    
    # ========== 变更日志管理方法 ==========
    
    def save_change_log(self, module_name: str, diff_content: str) -> None:
        """保存变更日志
        
        Args:
            module_name: 模块名
            diff_content: 变更报告内容（文本格式）
        """
        query = """
            INSERT INTO change_logs (module_name, diff_content, created_at)
            VALUES (?, ?, datetime('now'))
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (module_name, diff_content))
            conn.commit()
        finally:
            conn.close()
    
    def get_change_logs_count(self, module_name: str) -> int:
        """获取模块的变更日志数量
        
        Args:
            module_name: 模块名
            
        Returns:
            int: 变更日志数量
        """
        query = "SELECT COUNT(*) FROM change_logs WHERE module_name = ?"
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (module_name,))
            result = cursor.fetchone()
            return result[0] if result else 0
        finally:
            conn.close()
    
    def get_change_logs(self, module_name: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """获取模块的变更日志详情
        
        Args:
            module_name: 模块名
            limit: 返回的最大记录数，如果为 None 则返回所有记录
            
        Returns:
            List[Dict[str, Any]]: 变更日志列表，每个元素包含 id, module_name, diff_content, created_at
        """
        query = """
            SELECT id, module_name, diff_content, created_at
            FROM change_logs
            WHERE module_name = ?
            ORDER BY created_at DESC
        """
        if limit:
            query += f" LIMIT {limit}"
        
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, (module_name,))
            rows = cursor.fetchall()
            return [
                {
                    "id": row["id"],
                    "module_name": row["module_name"],
                    "diff_content": row["diff_content"],
                    "created_at": row["created_at"]
                }
                for row in rows
            ]
        finally:
            conn.close()
    
    # ========== 订阅者管理方法 ==========
    
    def get_subscribers(self, module_name: str) -> List[Dict[str, Any]]:
        """获取模块的活跃订阅者
        
        Args:
            module_name: 模块名
            
        Returns:
            List[Dict[str, Any]]: 订阅者列表，每个元素包含 subscriber_name, notification_type, notification_address
        """
        query = """
            SELECT subscriber_name, notification_type, notification_address
            FROM module_subscribers
            WHERE module_name = ? AND is_active = 1
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, (module_name,))
            rows = cursor.fetchall()
            return [
                {
                    "subscriber_name": row["subscriber_name"],
                    "notification_type": row["notification_type"],
                    "notification_address": row["notification_address"]
                }
                for row in rows
            ]
        finally:
            conn.close()
    
    def get_all_subscribers(self, module_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取所有订阅者（包括不活跃的）
        
        Args:
            module_name: 模块名，如果为 None 则返回所有订阅者
            
        Returns:
            List[Dict[str, Any]]: 订阅者列表，每个元素包含 id, module_name, subscriber_name, notification_type, notification_address, is_active
        """
        if module_name:
            query = """
                SELECT id, module_name, subscriber_name, notification_type, notification_address, is_active
                FROM module_subscribers
                WHERE module_name = ?
                ORDER BY created_at DESC
            """
            params = (module_name,)
        else:
            query = """
                SELECT id, module_name, subscriber_name, notification_type, notification_address, is_active
                FROM module_subscribers
                ORDER BY module_name, created_at DESC
            """
            params = ()
        
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = cursor.fetchall()
            return [
                {
                    "id": row["id"],
                    "module_name": row["module_name"],
                    "subscriber_name": row["subscriber_name"],
                    "notification_type": row["notification_type"],
                    "notification_address": row["notification_address"],
                    "is_active": bool(row["is_active"])
                }
                for row in rows
            ]
        finally:
            conn.close()
    
    def add_subscriber(
        self,
        module_name: str,
        subscriber_name: str,
        notification_type: str,
        notification_address: str
    ) -> int:
        """添加订阅者
        
        Args:
            module_name: 模块名
            subscriber_name: 订阅者姓名
            notification_type: 通知类型（"email" 或 "feishu"）
            notification_address: 通知地址（邮箱或 Webhook URL）
            
        Returns:
            int: 新创建的订阅者 ID
            
        Raises:
            ValueError: 如果通知类型无效
        """
        if notification_type not in ["email", "feishu"]:
            raise ValueError(f"无效的通知类型: {notification_type}，应为 'email' 或 'feishu'")
        
        query = """
            INSERT INTO module_subscribers 
            (module_name, subscriber_name, notification_type, notification_address, is_active)
            VALUES (?, ?, ?, ?, 1)
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (module_name, subscriber_name, notification_type, notification_address))
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()
    
    def update_subscriber(
        self,
        subscriber_id: int,
        subscriber_name: Optional[str] = None,
        notification_type: Optional[str] = None,
        notification_address: Optional[str] = None,
        is_active: Optional[bool] = None
    ) -> None:
        """更新订阅者信息
        
        Args:
            subscriber_id: 订阅者 ID
            subscriber_name: 订阅者姓名（可选）
            notification_type: 通知类型（可选）
            notification_address: 通知地址（可选）
            is_active: 是否活跃（可选）
            
        Raises:
            ValueError: 如果通知类型无效
        """
        if notification_type and notification_type not in ["email", "feishu"]:
            raise ValueError(f"无效的通知类型: {notification_type}，应为 'email' 或 'feishu'")
        
        updates = []
        params = []
        
        if subscriber_name is not None:
            updates.append("subscriber_name = ?")
            params.append(subscriber_name)
        
        if notification_type is not None:
            updates.append("notification_type = ?")
            params.append(notification_type)
        
        if notification_address is not None:
            updates.append("notification_address = ?")
            params.append(notification_address)
        
        if is_active is not None:
            updates.append("is_active = ?")
            params.append(int(is_active))
        
        if not updates:
            return  # 没有要更新的字段
        
        params.append(subscriber_id)
        query = f"UPDATE module_subscribers SET {', '.join(updates)} WHERE id = ?"
        
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, params)
            conn.commit()
        finally:
            conn.close()
    
    def delete_subscriber(self, subscriber_id: int) -> None:
        """删除订阅者
        
        Args:
            subscriber_id: 订阅者 ID
        """
        query = "DELETE FROM module_subscribers WHERE id = ?"
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (subscriber_id,))
            conn.commit()
        finally:
            conn.close()
    
   
