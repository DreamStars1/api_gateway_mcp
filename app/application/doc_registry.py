"""文档源与解析策略注册中心。"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.doc_parsers.base import DocParserStrategy
from app.application.doc_parsers.openapi_parser import OpenApiParser
from app.application.doc_sources.base import DocSourceStrategy
from app.application.doc_sources.openapi_json_source import OpenApiJsonSource
from app.application.doc_sources.swagger_resources_source import SwaggerResourcesSource


@dataclass
class StrategyPair:
    """策略组合。"""

    source: DocSourceStrategy
    parser: DocParserStrategy


class StrategyRegistry:
    """策略注册中心。

    当前注册：
    - doc_source_type=swagger_resources -> SwaggerResourcesSource
    - doc_source_type=openapi_json -> OpenApiJsonSource
    解析器统一使用 OpenApiParser，后续可按 doc_format/parse_profile 扩展。
    """

    def resolve(self, doc_source_type: str) -> StrategyPair:
        """按文档来源类型返回策略组合。

        Args:
            doc_source_type: 文档来源类型，例如 ``swagger_resources`` 或 ``openapi_json``。

        Returns:
            StrategyPair: 文档源策略与解析策略的组合对象。
        """
        source_type = (doc_source_type or "swagger_resources").strip().lower()
        if source_type == "openapi_json":
            return StrategyPair(source=OpenApiJsonSource(), parser=OpenApiParser())
        return StrategyPair(source=SwaggerResourcesSource(), parser=OpenApiParser())
