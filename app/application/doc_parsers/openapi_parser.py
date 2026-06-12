"""OpenAPI/Swagger 通用解析策略。"""

from __future__ import annotations

from typing import Any

from app.application.doc_parsers.base import DocParserStrategy


class OpenApiParser(DocParserStrategy):
    """提取 API 列表的通用解析器。"""

    def extract_api_list(self, swagger_doc: dict[str, Any]) -> list[dict[str, Any]]:
        """提取 API 列表。

        兼容 OpenAPI 与 Swagger 的常见结构，支持 path-level parameters
        与 operation-level parameters 合并（去重采用 name + in）。

        Args:
            swagger_doc: 原始文档 JSON。

        Returns:
            List[Dict[str, Any]]: 统一 API 列表。
        """
        api_list: list[dict[str, Any]] = []
        paths = swagger_doc.get("paths", {})
        if not isinstance(paths, dict):
            return api_list

        for path, path_item in paths.items():
            if not isinstance(path_item, dict):
                continue

            path_level_parameters = path_item.get("parameters", [])
            if not isinstance(path_level_parameters, list):
                path_level_parameters = []

            for method in ["get", "post", "put", "delete", "patch", "head", "options", "trace"]:
                if method not in path_item:
                    continue

                method_item = path_item[method]
                if not isinstance(method_item, dict):
                    continue

                operation_parameters = method_item.get("parameters", [])
                if not isinstance(operation_parameters, list):
                    operation_parameters = []
                merged_parameters = self._merge_parameters(
                    path_level_parameters, operation_parameters
                )

                api_def = {
                    "path": path,
                    "method": method.upper(),
                    "summary": method_item.get("summary", ""),
                    "description": method_item.get("description", ""),
                    "tags": method_item.get("tags", []),
                    "operationId": method_item.get("operationId", ""),
                    "parameters": merged_parameters,
                    "responses": method_item.get("responses", {}),
                }

                request_body = method_item.get("requestBody")
                if request_body:
                    api_def["requestBody"] = request_body

                api_list.append(api_def)

        api_list.sort(key=lambda x: (x["path"], x["method"]))
        return api_list

    @staticmethod
    def _merge_parameters(
        path_level: list[dict[str, Any]], operation_level: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """合并 path 与 operation 层参数。"""
        result = list(path_level)
        key_map = {(p.get("name"), p.get("in")): i for i, p in enumerate(result)}

        for param in operation_level:
            key = (param.get("name"), param.get("in"))
            if key in key_map:
                result[key_map[key]] = param
            else:
                key_map[key] = len(result)
                result.append(param)

        return result
