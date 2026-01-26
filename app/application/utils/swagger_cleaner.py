"""Swagger 数据清洗工具

用于清洗 Swagger/OpenAPI 数据，去掉噪音，只保留 LLM 需要的关键信息：
- 成功响应（200）的数据结构
- 必要的参数定义
- 去掉通用错误（201、401、404等）
"""
from typing import Dict, Any, List, Optional


# 通用错误状态码（需要过滤掉）
COMMON_ERROR_CODES = {"201", "401", "403", "404", "500", "default"}

# 成功状态码（需要保留，只保留 200）
SUCCESS_CODES = {"200"}

# 业务错误状态码（需要保留，如 400）
BUSINESS_ERROR_CODES = {"400", "422"}


def clean_swagger_response(responses: Dict[str, Any]) -> Dict[str, Any]:
    """清洗响应定义
    
    只保留成功响应（200）和业务错误（400等），去掉通用错误（201、401、404等）。
    
    Args:
        responses: 原始响应定义字典，key 为状态码（字符串），value 为响应定义
        
    Returns:
        Dict[str, Any]: 清洗后的响应定义，只包含成功响应（200）和业务错误
    """
    cleaned = {}
    
    for status_code, response_def in responses.items():
        # 跳过通用错误
        if status_code in COMMON_ERROR_CODES:
            continue
        
        # 保留成功响应和业务错误
        if status_code in SUCCESS_CODES or status_code in BUSINESS_ERROR_CODES:
            # 简化响应定义，只保留关键信息
            cleaned_response = {}
            
            # 保留 description（如果有）
            if "description" in response_def:
                cleaned_response["description"] = response_def["description"]
            
            # 保留 content/schema（响应数据结构）
            if "content" in response_def:
                cleaned_response["content"] = response_def["content"]
            elif "schema" in response_def:
                # Swagger 2.0 格式
                cleaned_response["schema"] = response_def["schema"]
            
            if cleaned_response:
                cleaned[status_code] = cleaned_response
    
    return cleaned


def clean_parameter(param: Dict[str, Any]) -> Dict[str, Any]:
    """清洗单个参数定义
    
    只保留 LLM 需要的核心字段：name, in, required, type, schema, description
    
    Args:
        param: 原始参数定义
        
    Returns:
        Dict[str, Any]: 清洗后的参数定义
    """
    cleaned = {}
    
    # 保留核心字段
    core_fields = ["name", "in", "required", "type", "schema", "description", "enum"]
    
    for field in core_fields:
        if field in param:
            cleaned[field] = param[field]
    
    # 特殊处理：如果 schema 存在，简化 schema 中的冗余信息
    if "schema" in cleaned and isinstance(cleaned["schema"], dict):
        schema = cleaned["schema"]
        # 只保留 schema 的核心字段
        schema_core_fields = [
            "type", "format", "items", "properties", "required", 
            "enum", "default", "example", "$ref", "allOf", "oneOf", "anyOf"
        ]
        cleaned_schema = {}
        for field in schema_core_fields:
            if field in schema:
                cleaned_schema[field] = schema[field]
        cleaned["schema"] = cleaned_schema if cleaned_schema else schema
    
    return cleaned


def clean_parameters(parameters: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """清洗参数列表
    
    Args:
        parameters: 原始参数列表
        
    Returns:
        List[Dict[str, Any]]: 清洗后的参数列表
    """
    return [clean_parameter(param) for param in parameters]


def clean_request_body(request_body: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """清洗请求体定义
    
    Args:
        request_body: 原始请求体定义
        
    Returns:
        Optional[Dict[str, Any]]: 清洗后的请求体定义
    """
    if not request_body:
        return None
    
    cleaned = {}
    
    # 保留 description
    if "description" in request_body:
        cleaned["description"] = request_body["description"]
    
    # 保留 content（OpenAPI 3.0）
    if "content" in request_body:
        cleaned["content"] = request_body["content"]
    
    # 保留 required
    if "required" in request_body:
        cleaned["required"] = request_body["required"]
    
    return cleaned if cleaned else None


def clean_api_definition(api: Dict[str, Any]) -> Dict[str, Any]:
    """清洗单个 API 定义
    
    清洗 API 定义，去掉噪音，只保留 LLM 需要的核心信息。
    同时处理 Swagger 2.0 的 `in: body` 参数，将其转换为更清晰的格式。
    
    Args:
        api: 原始 API 定义，包含 path, method, summary, parameters, responses 等
        
    Returns:
        Dict[str, Any]: 清洗后的 API 定义
    """
    cleaned = {
        "path": api.get("path", ""),
        "method": api.get("method", ""),
        "summary": api.get("summary", ""),
    }
    
    # 保留 description（如果有）
    if api.get("description"):
        cleaned["description"] = api["description"]
    
    # 保留 tags（如果有）
    if api.get("tags"):
        cleaned["tags"] = api["tags"]
    
    # 保留 operationId（如果有）
    if api.get("operationId"):
        cleaned["operationId"] = api["operationId"]
    
    # 处理参数和请求体
    if "parameters" in api and api["parameters"]:
        parameters = api["parameters"]
        
        # 检查是否有 Swagger 2.0 的 body 参数（in: body）
        body_params = [p for p in parameters if p.get("in") == "body"]
        other_params = [p for p in parameters if p.get("in") != "body"]
        
        # 清洗非 body 参数
        if other_params:
            cleaned["parameters"] = clean_parameters(other_params)
        
        # 如果有 body 参数，转换为 requestBody 格式（更清晰）
        if body_params:
            # 取第一个 body 参数（Swagger 2.0 通常只有一个 body 参数）
            body_param = body_params[0]
            request_body = {
                "description": body_param.get("description", ""),
                "required": body_param.get("required", False),
            }
            
            # 转换 schema（Swagger 2.0 -> OpenAPI 3.0 格式）
            if "schema" in body_param:
                # 转换为 OpenAPI 3.0 的 content 格式
                request_body["content"] = {
                    "application/json": {
                        "schema": body_param["schema"]
                    }
                }
            
            cleaned_body = clean_request_body(request_body)
            if cleaned_body:
                cleaned["requestBody"] = cleaned_body
    
    # 清洗请求体（OpenAPI 3.0，如果存在）
    if "requestBody" in api:
        cleaned_body = clean_request_body(api["requestBody"])
        if cleaned_body:
            cleaned["requestBody"] = cleaned_body
    
    # 清洗响应
    if "responses" in api and api["responses"]:
        cleaned["responses"] = clean_swagger_response(api["responses"])
    
    return cleaned


def clean_api_list(api_list: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """清洗 API 列表
    
    Args:
        api_list: 原始 API 列表
        
    Returns:
        List[Dict[str, Any]]: 清洗后的 API 列表
    """
    return [clean_api_definition(api) for api in api_list]
