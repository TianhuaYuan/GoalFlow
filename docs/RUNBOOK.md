# Cortex 运维手册（Runbook）

> 更新于 2026-08-13。面向本地/私有部署排障。

---

## 1. 先看健康状态

```bash
curl http://127.0.0.1:8087/api/health
```

`/api/health` 探活；无响应先查进程是否存活、端口是否被占用、日志是否有致命错误。

## 2. Agent 运行卡住 / 状态异常

- `GET /api/agent/runs` 看 run 状态机：`running / awaiting_approval / recoverable / done / failed / cancelled`。
- **stale running**：进程重启后 `recover_stale_runs()` 会把过期 lease 的 running 置 `recoverable`；确认外部副作用幂等后可 `POST /api/agent/runs/{id}/resume`。
- **awaiting_approval 卡住**：走 `/approve` 或 `/cancel`；`transition_run_status` 原子迁移防并发。
- 事件排查：`GET /api/agent/runs/{id}` 返回事件链 + 指标（event_count/latency/tokens/error_count）。

## 3. Capability Job 重试

- 表：`capability_jobs` / `capability_job_events` / `capability_invocations`。
- stale `running` job → `recoverable`（`recover_stale_jobs`，超时 15min）；确认副作用幂等后 `retry_job`。
- job 失败先看 `CapabilityJobEvent` 里的 error，再决定 retry / cancel。

## 4. SSE 断连

- 客户端断连重连用 `?after=<event_id>`（或 `Last-Event-ID`）补齐，不丢事件；服务端 tail 轮询 300ms + keepalive 15s。
- 若持续 `database is locked`：SSE 读事务未及时结束会阻塞 runner 写 lease/status，检查是否有长连接占着 SQLite 写锁。

## 5. 备份 / 迁移

- 升级 schema/依赖前备份 `CORTEX_DATA_DIR`（整个目录复制即可，SQLite 单文件 + 向量索引）。
- 字段演进走 alembic（`scripts/migrate_schema.py`）；不要手写 ALTER 绕过。

## 6. 安全红线

- 日志中不贴 Provider API key、不输出完整用户资料/答案内容。
- web_private 下 Provider URL 走 `url_policy.py` 校验（SSRF 防护），不要临时放行私网地址。
- `CORTEX_AUTH_SECRET` 变更会使已有 access token 失效（HS256 签名不匹配），refresh token 仍需数据库轮换。

## 7. 常用命令

```bash
cd backend
uv run pytest                     # 187 用例
uv run python scripts/smoke.py    # 冒烟
uv run python scripts/seed_demo.py --clear && uv run python scripts/seed_demo.py  # 重置并播种演示数据
uv run python scripts/replay_learning_events.py   # 事件回放一致性 hash
```
