"""文档解析策略抽象。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class DocParserStrategy(ABC):
    """文档解析策略抽象基类。

    该接口定义“原始 OpenAPI/Swagger 文档 -> 统一 API 列表”的转换契约。
    不同解析实现可在不改变调用方的前提下替换。
    """

    @abstractmethod
    def extract_api_list(self, swagger_doc: dict[str, Any]) -> list[dict[str, Any]]:
        """从文档提取统一 API 列表。

        Args:
            swagger_doc: 原始 OpenAPI/Swagger 文档 JSON 对象。

        Returns:
            List[Dict[str, Any]]: 统一结构的 API 列表。每个元素通常包含
                `path`、`method`、`summary` 等字段。

        Raises:
            NotImplementedError: 子类未实现该方法时抛出。
        """
        raise NotImplementedError
