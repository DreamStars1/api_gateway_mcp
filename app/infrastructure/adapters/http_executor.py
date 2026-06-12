"""HTTP 执行器实现（含通用执行器与日志客户端）。"""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import urlparse

import httpx

from app.domain.models import ApiResult
from app.domain.models.log_entry import LogCategory, LogStatus
from app.domain.ports.api_executor import ApiExecutor
from app.domain.ports.log_repository import LogRepository


class HttpxApiExecutor(ApiExecutor):
    """基于 ``httpx`` 的通用 API 执行器。"""

    def __init__(
        self,
        base_url: str,
        auth_token: str | None = None,
        auth_header: str = "Authorization",
        auth_prefix: str = "Bearer",
        connect_timeout: int = 10,
        read_timeout: int = 30,
        max_response_size: int = 50000,
    ) -> None:
        """初始化执行器与单次请求超时、鉴权头及响应体截断策略。

        Args:
            base_url: API 根地址（尾部 ``/`` 会被去掉）。
            auth_token: 可选令牌；若提供且请求头中未显式带鉴权头，则自动附加。
            auth_header: 鉴权头名称。
            auth_prefix: 令牌前缀，如 ``Bearer``。
            connect_timeout: 连接超时秒数。
            read_timeout: 读超时秒数（同时用作写超时）。
            max_response_size: 非 JSON 响应时正文最大保留长度，超出截断。
        """
        self.base_url = base_url.rstrip("/")
        self.auth_token = auth_token
        self.auth_header = auth_header
        self.auth_prefix = auth_prefix
        self.max_response_size = max_response_size
        self.timeout = httpx.Timeout(connect=connect_timeout, read=read_timeout, write=read_timeout)

    async def execute(
        self,
        method: str,
        url: str,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        body: Any | None = None,
    ) -> ApiResult:
        """执行一次 HTTP 请求并封装为 :class:`~app.domain.models.ApiResult`。

        Args:
            method: HTTP 方法。
            url: 完整 URL（通常已由上层拼好）。
            headers: 额外请求头。
            params: 查询参数。
            body: JSON 请求体（将按 ``json=`` 发送）。

        Returns:
            ApiResult: 成功时含状态码与解析后的 body；异常时 ``error`` 为错误信息，HTTP 状态码为 500。
        """
        request_headers = dict(headers or {})
        if self.auth_token and self.auth_header not in request_headers:
            request_headers[self.auth_header] = f"{self.auth_prefix} {self.auth_token}".strip()

        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.request(
                    method=method.upper(),
                    url=url,
                    headers=request_headers,
                    params=params,
                    json=body,
                )

            elapsed_ms = (time.perf_counter() - start) * 1000
            content_type = response.headers.get("content-type", "")
            if "application/json" in content_type:
                response_body: Any = response.json()
            else:
                text = response.text
                if len(text) > self.max_response_size:
                    text = text[: self.max_response_size] + "...(truncated)"
                response_body = text

            return ApiResult(
                status_code=response.status_code,
                headers=dict(response.headers),
                body=response_body,
                error=None,
                execution_time_ms=elapsed_ms,
            )
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000
            return ApiResult(
                status_code=500,
                headers={},
                body=None,
                error=str(exc),
                execution_time_ms=elapsed_ms,
            )


class LoggingHttpClient:
    """带结构化日志记录的异步 HTTP 客户端。"""

    def __init__(
        self,
        log_repo: LogRepository | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        """初始化可选带结构化任务日志的异步 HTTP 客户端。

        Args:
            log_repo: 若提供，则每次请求创建/结束一条 ``HTTP_REQUEST`` 类日志。
            client: 可选复用的 ``httpx.AsyncClient``；默认新建一个。
        """
        self._log_repo = log_repo
        self._client = client or httpx.AsyncClient()

    async def request(
        self,
        method: str,
        url: str,
        *,
        name: str | None = None,
        extra_context: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> httpx.Response:
        """发送异步请求并在成功/失败时更新任务日志。

        Args:
            method: HTTP 方法。
            url: 请求 URL。
            name: 写入日志的任务名，默认取 URL 路径。
            extra_context: 合并进日志上下文的额外字段。
            **kwargs: 透传给 ``httpx.AsyncClient.request``。

        Returns:
            httpx.Response: 成功时的响应对象。

        Raises:
            Exception: 底层请求失败时原样抛出（此前会将日志标为失败）。
        """
        log_name = name or urlparse(url).path or url
        context: dict[str, Any] = {"method": method.upper(), "url": url}
        if extra_context:
            context.update(extra_context)

        log_id: int | None = None
        if self._log_repo:
            try:
                log_id = self._log_repo.create_log(
                    category=LogCategory.HTTP_REQUEST,
                    name=log_name,
                    context=context,
                )
            except Exception:
                log_id = None

        try:
            response = await self._client.request(method=method, url=url, **kwargs)
            if self._log_repo and log_id is not None:
                try:
                    self._log_repo.finish_log(
                        log_id,
                        LogStatus.SUCCESS,
                        summary=f"{response.status_code} {response.reason_phrase}",
                    )
                except Exception:
                    pass
            return response
        except Exception as exc:
            if self._log_repo and log_id is not None:
                try:
                    self._log_repo.finish_log(log_id, LogStatus.FAILED, error_message=str(exc))
                except Exception:
                    pass
            raise

    async def get(self, url: str, **kwargs: Any) -> httpx.Response:
        """发送 GET 请求。

        Args:
            url: 请求 URL。
            **kwargs: 透传给 :meth:`request`。

        Returns:
            httpx.Response: HTTP 响应。
        """
        return await self.request("GET", url, **kwargs)

    async def post(self, url: str, **kwargs: Any) -> httpx.Response:
        """发送 POST 请求。

        Args:
            url: 请求 URL。
            **kwargs: 透传给 :meth:`request`。

        Returns:
            httpx.Response: HTTP 响应。
        """
        return await self.request("POST", url, **kwargs)

    async def aclose(self) -> None:
        """关闭内部 client。"""
        await self._client.aclose()

    async def __aenter__(self) -> "LoggingHttpClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.aclose()
