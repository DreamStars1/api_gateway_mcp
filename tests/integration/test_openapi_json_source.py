"""OpenAPI JSON 文档源集成测试。"""

import json
import os
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

import pytest
import respx
from app.application.use_cases.peek_module_apis import PeekModuleApisUseCase
from app.infrastructure.adapters.database_repo import DatabaseRepository
from app.infrastructure.adapters.service_discovery import ServiceDiscovery
from httpx import Response

FIXTURES_DIR = Path(__file__).parent / "fixtures"
OPENAPI_3_1_SAMPLE = FIXTURES_DIR / "openapi_3_1_sample.json"


def load_openapi_sample() -> dict[str, Any]:
    """加载 OpenAPI 3.1 示例文档。"""
    with open(OPENAPI_3_1_SAMPLE, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def temp_db_path():
    """创建临时 SQLite 数据库。"""
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    DatabaseRepository(db_path=db_path)
    yield db_path
    if os.path.exists(db_path):
        os.remove(db_path)


@pytest.mark.asyncio
@respx.mock
async def test_peek_module_apis_supports_openapi_json():
    """验证 openapi_json 模式可解析 FastAPI 文档。"""
    openapi_url = "http://localhost:8099/openapi.json"
    sample = load_openapi_sample()

    # PeekModuleApisUseCase 在非 Docker 下会将 openapi_url 中的 localhost 规范为 127.0.0.1
    respx.get("http://127.0.0.1:8099/openapi.json").mock(
        return_value=Response(
            200,
            json=sample,
            headers={"Content-Type": "application/json"},
        )
    )

    use_case = PeekModuleApisUseCase(
        base_url="http://localhost:8099",
        doc_source_type="openapi_json",
        openapi_url=openapi_url,
        default_module_name="fastapi-demo",
    )

    api_list = await use_case.execute(module_name="fastapi-demo", cleaned=True)
    assert len(api_list) == 3
    paths = {api["path"] for api in api_list}
    assert "/health" in paths
    assert "/generatePatientFileSummary" in paths
    assert "/request/{serial_no}/status" in paths


@pytest.mark.asyncio
async def test_service_discovery_supports_openapi_json(temp_db_path: str):
    """验证 openapi_json 模式下服务发现可产出默认模块。"""
    db_repo = DatabaseRepository(db_path=temp_db_path)
    discovery = ServiceDiscovery(base_url="http://localhost:8099", db_repo=db_repo)
    discovery.configure_source(
        doc_source_type="openapi_json",
        openapi_url="http://localhost:8099/openapi.json",
        default_module_name="fastapi-demo",
    )

    await discovery.discover_and_sync()

    conn = sqlite3.connect(temp_db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT name, is_active, manual_control FROM api_modules")
    rows = cursor.fetchall()
    conn.close()

    assert len(rows) == 1
    assert rows[0][0] == "fastapi-demo"
    assert rows[0][1] == 1
    assert rows[0][2] == 0
