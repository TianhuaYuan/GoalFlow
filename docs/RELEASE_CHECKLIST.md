# Release checklist

- [ ] 从空目录按 README 启动 desktop
- [ ] 设置 `CORTEX_AUTH_SECRET` 并验证 web_private 拒绝默认 secret
- [ ] 备份数据库、资料和配置，恢复到隔离目录
- [ ] 验证 workspace 之间不能读取或修改数据
- [ ] 验证 Provider URL、上传类型、大小和路径安全
- [ ] 验证 event/evidence/state/proposal/task 全链路
- [ ] 验证重复请求、SSE 重连、worker 重启和 DB busy
- [ ] 运行评测集、单元测试、端到端测试、构建和依赖扫描
- [ ] 检查日志不包含 API key、密码和完整用户资料
- [ ] 最终提交前排除 `.runtime-logs/` 和 `tsconfig.*.tsbuildinfo`
