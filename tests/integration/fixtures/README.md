# 测试数据说明

本目录包含集成测试使用的测试数据。

## 文件说明

### swagger_2_0_sample.json

Swagger 2.0 格式的测试数据，包含：

1. **特殊结构测试**:
   - `in: body` 参数（Swagger 2.0 特有）
   - `R«object»` 和 `R«string»` 泛型响应（包含特殊字符）
   - `$ref` 引用解析

2. **测试场景**:
   - AI报告管理分类
   - POST /PH/aiReport/generate 接口
   - POST /PH/aiReport/callBack 接口

3. **关键验证点**:
   - body 参数的 schema 引用解析
   - 泛型响应的 data 字段类型识别
   - 嵌套的 $ref 引用（如 FollowupQuestionnaireAIReportMsg -> QuestionnaireDto）

## 使用方式

测试文件通过 `load_swagger_data()` 函数加载此数据。
