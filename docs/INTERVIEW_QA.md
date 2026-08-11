# 面试问答提纲

## 为什么不用一个 Supervisor 管所有事情？

Supervisor 适合编排，但不适合作为业务状态源。Cortex 将编排能力放到 Capability 层，事实进入事件和证据账本，状态可以重建。

## Event 与 CRUD 的关系？

CRUD 负责当前工作界面，事件负责可审计事实。两者不是二选一：快照提升读取性能，事件用于回放和诊断。

## 为什么需要 Outbox 和幂等？

状态写入与待发送消息同事务提交；唯一幂等键让重试、重复投递和 SSE 重连不会重复产生副作用。

## 为什么桌面端先用 SQLite？

单机 local-first 的约束下 SQLite 更易安装和备份；workspace、身份和数据库访问边界已经抽象，为 web_private 的 PostgreSQL 迁移留出路径。

## 自适应策略如何避免越权？

策略输出 proposal，不直接创建任务。只有用户确认后才发生 action，并记录 decision reason 和对应 event。

## 如何证明不是 Demo？

展示错误、重试、恢复、权限、幂等、证据回放和评测，而不是只展示一次 happy path。
