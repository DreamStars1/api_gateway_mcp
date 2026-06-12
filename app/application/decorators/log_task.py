"""任务日志装饰器。"""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from typing import Any

from app.domain.models.log_entry import LogCategory, LogStatus
from app.domain.ports.log_repository import LogRepository


def log_task(
    category: LogCategory,
    name: str,
    context_fn: Callable[..., dict[str, Any]] | None = None,
    log_repo_attr: str = "log_repo",
) -> Callable[..., Any]:
    """为类方法包装任务开始/结束日志（成功或失败）。

    从被装饰实例上读取 ``log_repo_attr`` 指定的 ``LogRepository``；若不存在或写入失败则静默跳过，
    不影响业务逻辑执行。

    Args:
        category: 日志分类。
        name: 任务名称（写入日志表）。
        context_fn: 可选，``(self, *args, **kwargs) -> dict``，生成结构化上下文。
        log_repo_attr: 实例上日志仓储属性名，默认 ``log_repo``。

    Returns:
        Callable[..., Any]: 装饰器，返回与原函数同签名的同步或异步包装函数。
    """

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        is_async = inspect.iscoroutinefunction(func)

        @functools.wraps(func)
        async def async_wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
            log_repo: LogRepository | None = getattr(self, log_repo_attr, None)
            context = context_fn(self, *args, **kwargs) if context_fn else None
            log_id: int | None = None
            if log_repo:
                try:
                    log_id = log_repo.create_log(category=category, name=name, context=context)
                except Exception:
                    log_id = None
            try:
                result = await func(self, *args, **kwargs)
                if log_repo and log_id is not None:
                    try:
                        log_repo.finish_log(log_id, LogStatus.SUCCESS)
                    except Exception:
                        pass
                return result
            except Exception as exc:
                if log_repo and log_id is not None:
                    try:
                        log_repo.finish_log(log_id, LogStatus.FAILED, error_message=str(exc))
                    except Exception:
                        pass
                raise

        @functools.wraps(func)
        def sync_wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
            log_repo: LogRepository | None = getattr(self, log_repo_attr, None)
            context = context_fn(self, *args, **kwargs) if context_fn else None
            log_id: int | None = None
            if log_repo:
                try:
                    log_id = log_repo.create_log(category=category, name=name, context=context)
                except Exception:
                    log_id = None
            try:
                result = func(self, *args, **kwargs)
                if log_repo and log_id is not None:
                    try:
                        log_repo.finish_log(log_id, LogStatus.SUCCESS)
                    except Exception:
                        pass
                return result
            except Exception as exc:
                if log_repo and log_id is not None:
                    try:
                        log_repo.finish_log(log_id, LogStatus.FAILED, error_message=str(exc))
                    except Exception:
                        pass
                raise

        return async_wrapper if is_async else sync_wrapper

    return decorator
