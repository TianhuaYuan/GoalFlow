> **状态：已归档（2026-08-13）**。本文为历史决策/过程文档，保留供演进上下文参考；当前实现以 `docs/ARCHITECTURE.md` 与最新源码为准。

# ADR-003：正式部署模式与身份边界

- Status: accepted
- Date: 2026-08-11

## Decision

Cortex 支持两种正式运行模式，共享一套领域代码：

### Desktop

- SQLite + WAL。
- 本地文件与 ChromaDB。
- 首次启动自动创建 Local Owner 和默认 Workspace。
- 只允许 loopback 访问；不能把 desktop 默认配置直接暴露到公网。

### Private Web

- Email/Password + access token/rotating refresh token。
- User、Workspace、Membership、Repository scope 强制隔离。
- PostgreSQL 为推荐数据库；本地文件 volume 为默认对象存储。
- 关闭公开注册，通过 owner invite 加入。

## Security rules

- Password 使用 Argon2id；refresh token 只保存 hash。
- Provider key 使用加密 envelope 或环境 secret，响应不返回明文。
- Provider URL 做 scheme、DNS、loopback、RFC1918、link-local、metadata 和 DNS rebinding 防护。
- Export、Backup、Delete 和 Provider Test 需要权限、审计和幂等键。
