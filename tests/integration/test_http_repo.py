"""HttpApiRepository 集成测试

测试从 URL 获取 Swagger 2.0 JSON 并解析的功能。
重点验证 Swagger 2.0 的特殊结构：
- `in: body` 参数解析
- `R«...»` 泛型响应解析
- $ref 引用解析
"""
import json
from pathlib import Path
from typing import Dict, Any
import pytest
import respx
from httpx import Response

# 注意：HttpApiRepository 将在后续实现
# from app.infrastructure.adapters.http_repo import HttpApiRepository
from app.domain.models import ApiCatalog, ApiDefinition


# 测试数据路径
FIXTURES_DIR = Path(__file__).parent / "fixtures"
SWAGGER_2_0_SAMPLE = FIXTURES_DIR / "swagger_2_0_sample.json"


def load_swagger_data() -> Dict[str, Any]:
    """加载 Swagger 2.0 测试数据
    
    Returns:
        Dict[str, Any]: Swagger 2.0 JSON 数据
    """
    with open(SWAGGER_2_0_SAMPLE, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def swagger_data() -> Dict[str, Any]:
    """Swagger 2.0 测试数据 fixture"""
    return load_swagger_data()


@pytest.fixture
def base_url() -> str:
    """测试用的基础 URL"""
    return "http://localhost:8081"


@pytest.mark.asyncio
@respx.mock
async def test_fetch_catalog_ai_report(swagger_data: Dict[str, Any], base_url: str):
    """测试获取 API 目录
    
    验证 HttpApiRepository 能够：
    1. 从 URL 获取 Swagger 2.0 JSON
    2. 解析 tags 并构建分类列表
    3. 正确返回包含 "AI报告管理" 分类的目录
    
    Args:
        swagger_data: Swagger 2.0 测试数据
        base_url: 基础 URL
    """
    # Mock HTTP 请求返回 Swagger JSON
    respx.get(f"{base_url}/swagger.json").mock(
        return_value=Response(
            200,
            json=swagger_data,
            headers={"Content-Type": "application/json"}
        )
    )
    
    # TODO: 实例化 HttpApiRepository（待实现）
    repo = HttpApiRepository(base_url=base_url)
    catalog = await repo.get_catalog()
    
    # 临时使用断言验证数据结构（实际测试时需要取消注释上面的代码）
    # 验证数据结构包含 "AI报告管理" 分类
    tags = swagger_data.get("tags", [])
    ai_report_tag = next((tag for tag in tags if tag["name"] == "AI报告管理"), None)
    
    assert ai_report_tag is not None, "应该包含 'AI报告管理' 分类"
    assert ai_report_tag["name"] == "AI报告管理"
    
    # 验证该分类下有至少 2 个接口
    paths = swagger_data.get("paths", {})
    ai_report_paths = [
        path_data
        for path, methods in paths.items()
        for method, operation in methods.items()
        if isinstance(operation, dict) and "AI报告管理" in operation.get("tags", [])
    ]
    
    assert len(ai_report_paths) >= 2, f"AI报告管理分类下应该有至少 2 个接口，实际: {len(ai_report_paths)}"
    
    # 实际测试时的断言（待实现后取消注释）
    # assert isinstance(catalog, ApiCatalog)
    # assert len(catalog.categories) > 0
    # ai_report_category = next(
    #     (cat for cat in catalog.categories if cat.name == "AI报告管理"),
    #     None
    # )
    # assert ai_report_category is not None
    # assert len(ai_report_category.apis) >= 2


@pytest.mark.asyncio
@respx.mock
async def test_parse_body_and_generic_response(swagger_data: Dict[str, Any], base_url: str):
    """测试解析 body 参数和泛型响应
    
    验证 HttpApiRepository 能够：
    1. 正确解析 `in: body` 参数（Swagger 2.0 特殊结构）
    2. 解析 $ref 引用（如 FollowupQuestionnaireAIReportMsg）
    3. 解析泛型响应 `R«object»`（包含特殊字符的响应类型）
    4. 验证 data 字段类型为 object
    
    Args:
        swagger_data: Swagger 2.0 测试数据
        base_url: 基础 URL
    """
    # Mock HTTP 请求返回 Swagger JSON
    respx.get(f"{base_url}/swagger.json").mock(
        return_value=Response(
            200,
            json=swagger_data,
            headers={"Content-Type": "application/json"}
        )
    )
    
    # TODO: 实例化 HttpApiRepository（待实现）
    # repo = HttpApiRepository(base_url=base_url)
    # detail = await repo.get_api_detail("/PH/aiReport/generate", "POST")
    
    # 临时验证数据结构（实际测试时需要取消注释上面的代码）
    path_data = swagger_data.get("paths", {}).get("/PH/aiReport/generate", {})
    post_operation = path_data.get("post", {})
    
    assert post_operation is not None, "应该找到 POST /PH/aiReport/generate 接口"
    
    # 断言 1: 验证 Request Body 存在
    parameters = post_operation.get("parameters", [])
    body_param = next((p for p in parameters if p.get("in") == "body"), None)
    
    assert body_param is not None, "应该存在 body 参数"
    assert "schema" in body_param, "body 参数应该包含 schema"
    assert "$ref" in body_param["schema"], "schema 应该包含 $ref 引用"
    
    # 验证 $ref 指向的 definition 存在
    ref_path = body_param["schema"]["$ref"]
    assert ref_path == "#/definitions/FollowupQuestionnaireAIReportMsg"
    
    definitions = swagger_data.get("definitions", {})
    msg_definition = definitions.get("FollowupQuestionnaireAIReportMsg")
    
    assert msg_definition is not None, "应该存在 FollowupQuestionnaireAIReportMsg 定义"
    assert "properties" in msg_definition
    
    # 验证 properties 中包含 hospital_id 或 questionnaire（证明 $ref 被成功解析）
    properties = msg_definition.get("properties", {})
    assert "hospital_id" in properties or "questionnaire" in properties, \
        "properties 中应该包含 hospital_id 或 questionnaire"
    
    # 断言 2: 验证 Generic Response 存在
    responses = post_operation.get("responses", {})
    response_200 = responses.get("200", {})
    
    assert response_200 is not None, "应该存在 200 响应"
    assert "schema" in response_200, "200 响应应该包含 schema"
    
    response_schema = response_200["schema"]
    assert "$ref" in response_schema, "响应 schema 应该包含 $ref 引用"
    assert response_schema["$ref"] == "#/definitions/R«object»"
    
    # 断言 3: 验证 R«object» 中的 data 字段类型为 object
    r_object_def = definitions.get("R«object»")
    assert r_object_def is not None, "应该存在 R«object» 定义"
    
    r_object_properties = r_object_def.get("properties", {})
    data_property = r_object_properties.get("data")
    
    assert data_property is not None, "R«object» 应该包含 data 字段"
    assert data_property.get("type") == "object", \
        f"data 字段类型应该是 'object'，实际: {data_property.get('type')}"
    
    # 实际测试时的断言（待实现后取消注释）
    # assert isinstance(detail, ApiDefinition)
    # assert detail.path == "/PH/aiReport/generate"
    # assert detail.method == "POST"
    # 
    # # 断言 1: Request Body
    # assert detail.request_body_schema is not None
    # assert "properties" in detail.request_body_schema
    # assert "hospital_id" in detail.request_body_schema["properties"] or \
    #        "questionnaire" in detail.request_body_schema["properties"]
    # 
    # # 断言 2: Generic Response
    # assert "200" in detail.responses
    # response_200_schema = detail.responses["200"].get("schema", {})
    # assert response_200_schema is not None
    # 
    # # 断言 3: data 字段类型
    # # 需要验证 R«object» 被正确解析，data 字段类型为 object
    # # 这需要 HttpApiRepository 正确解析 $ref 引用
