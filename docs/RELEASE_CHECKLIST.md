# Cortex 发布检查清单

> 更新于 2026-08-13。

---

## 发布前逐项检查

1. **空目录启动**：清空 `CORTEX_DATA_DIR` 后按 README 启动 desktop，自动建目录 + local owner，`/api/health` 通过。
2. **web_private 安全**：设置 `CORTEX_AUTH_SECRET`；验证不设/默认值启动即报错；白名单外路径 401。
3. **备份/恢复**：备份整个 `CORTEX_DATA_DIR` 到隔离目录，恢复后数据完整。
4. **数据隔离**：web_private 下两个 workspace 互不可见；token 内 workspace_id 生效。
5. **输入安全**：Provider URL 校验（web_private SSRF）；上传类型白名单（PDF/TXT/MD）+ 10MB 上限 + 路径安全。
6. **核心链路**：quiz → evidence → state → proposal → task 全链路；plan_generate → PlanGate 审批 → active。
7. **可靠性**：重复请求幂等；SSE 断连重连（`?after=`）；worker 重启 stale job→recoverable；DB busy 不挂起。
8. **自动化**：`uv run pytest` 187 全绿；前端 typecheck / build / vitest 通过。
9. **日志与密钥**：确认日志不含 API key / 密码 / 完整用户资料。
10. **提交卫生**：排除 `.runtime-logs/` 与 `tsconfig.*.tsbuildinfo`；`.gitignore` 覆盖敏感文件。

## 回滚路径

- 升级前备份 `CORTEX_DATA_DIR`；schema 演进走 alembic，禁止破坏性迁移。
- 前端构建 `emptyOutDir:false`（避免 safe-delete 拦截）；必要时保留上一版 dist。

## 发布后

- 冷启动无 console error；14 页面逐一打开；移动端 390×844 无横向溢出。
