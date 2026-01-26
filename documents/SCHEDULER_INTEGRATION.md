# 定时任务集成说明

## 概述

已集成 APScheduler 定时任务调度器，实现服务发现和变更检测的自动执行。

## 实现位置

- **主入口**: `app/main.py`
- **监控服务**: `app/application/services/monitor_service.py`
- **配置**: `app/infrastructure/config.py`

## 定时任务

### 1. 服务发现任务

- **任务名称**: `service_discovery`
- **执行间隔**: 每 15 分钟（可配置）
- **功能**: 访问 `/swagger-resources` 获取 API Group 列表，并同步到数据库
- **实现**: `MonitorService.run_service_discovery()`

### 2. 变更检测任务

- **任务名称**: `change_detection`
- **执行间隔**: 每 15 分钟（可配置）
- **功能**: 遍历所有活跃模块，检测变更并发送通知
- **实现**: `MonitorService.run_change_detection()`

## 配置

### 环境变量

在 `.env` 文件中配置：

```env
# 服务发现间隔（分钟）
SERVICE_DISCOVERY_INTERVAL_MINUTES=15

# 变更检测间隔（分钟）
CHANGE_DETECTION_INTERVAL_MINUTES=15
```

### 默认值

- `SERVICE_DISCOVERY_INTERVAL_MINUTES`: 15
- `CHANGE_DETECTION_INTERVAL_MINUTES`: 15

## 启动流程

1. **初始化调度器**: 创建 `BackgroundScheduler` 实例（使用独立线程）
2. **添加任务**: 添加服务发现和变更检测任务
3. **启动调度器**: 调用 `scheduler.start()`
4. **启动 MCP 服务器**: 调用 `mcp.run()`（阻塞主线程）
5. **优雅关闭**: 收到停止信号时关闭调度器

**注意**: 使用 `BackgroundScheduler` 而不是 `AsyncIOScheduler`，因为：
- `BackgroundScheduler` 使用独立线程，不依赖异步事件循环
- 适合在 Web 服务/Docker 容器中运行，不会干扰主服务的事件循环
- 异步任务通过 `asyncio.run()` 在独立线程中执行

## 日志输出

启动时会输出：

```
[定时任务] 调度器已启动
[定时任务] 服务发现：每 15 分钟执行一次
[定时任务] 变更检测：每 15 分钟执行一次
```

执行任务时会输出：

```
[定时任务] 服务发现完成
[定时任务] 变更检测完成: 检查了 5 个模块，发现 2 个变更
```

## 错误处理

- 任务执行失败不会影响其他任务
- 错误信息会输出到控制台
- 调度器会继续运行，下次间隔时间会再次执行

## 注意事项

1. **调度器类型**: 使用 `BackgroundScheduler`（独立线程），不依赖异步事件循环
2. **异步任务**: 任务函数内部使用异步，通过 `asyncio.run()` 在独立线程中执行
3. **资源管理**: 每次执行任务时创建新的 `MonitorService` 实例
4. **数据库连接**: 使用 `DatabaseRepository` 管理数据库连接
5. **通知服务**: 需要配置 SMTP 或飞书 Webhook 才能发送通知
6. **线程安全**: `BackgroundScheduler` 在独立线程中运行，不会阻塞主线程

## 测试

### 手动测试

启动应用后，等待 15 分钟观察定时任务是否执行。

### 快速测试

临时修改配置，将间隔时间改为 1 分钟：

```env
SERVICE_DISCOVERY_INTERVAL_MINUTES=1
CHANGE_DETECTION_INTERVAL_MINUTES=1
```

## 故障排除

### 问题：定时任务不执行

**可能原因**:
1. 调度器未正确启动
2. 配置的间隔时间过长
3. 异步任务执行失败

**解决方案**:
1. 检查日志输出，确认调度器已启动
2. 检查配置是否正确
3. 查看错误日志

### 问题：任务执行失败

**可能原因**:
1. 数据库连接失败
2. Swagger 服务不可访问
3. 配置错误

**解决方案**:
1. 检查数据库文件是否存在
2. 检查 Swagger 服务是否可访问
3. 检查配置是否正确
