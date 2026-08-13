> **状态：已归档（2026-08-13）**。本文为历史决策/过程文档，保留供演进上下文参考；当前实现以 `docs/ARCHITECTURE.md` 与最新源码为准。

# 前端 UI 改造方案：对齐 Open WebUI

> 目标：把 `career-coach-agent` 的前端视觉/交互语言改造到与 Open WebUI（v0.11.0）一致。
> 决策（已与用户确认）：保留 React 19 + Vite 6 + TypeScript；引入 Tailwind CSS v4；主题支持暗色优先 + 亮色 + 跟随系统（+ 可选 OLED/高对比）。

---

## 1. 目标设计系统规格（取自 Open WebUI 实证）

| 维度 | Open WebUI 实测值 | 本项目的落地方式 |
|---|---|---|
| 灰度色阶 | OKLCH 中性灰，含 `gray-850 = oklch(0.27 0 0)` ≈ `#2b2b2b`、`gray-950` ≈ `#0d0d0d` | Tailwind v4 `@theme` 定义同款 OKLCH 灰阶 |
| 强调色 | 仅表单控件蓝（聚焦环、复选框 `blue-500/600`），其余全中性灰 | 保留现有 `--primary` 蓝用于聚焦/选中态，避免一次性断链 |
| 字体 | Inter（含 Vazirmatn RTL 回退） | 引入 Inter 变量字体 |
| 圆角 | 气泡 `rounded-3xl`、模态 `rounded-4xl`、卡片/输入/按钮 `rounded-lg/xl` | 统一半径 token |
| 分割线 | `0.5px` 极细（`border-gray-850/30`）做层次，非重阴影 | 全局细分割线规范 |
| 动效 | 统一 `flyAndScale`（y:-8, start:0.95, dur:200, cubicOut）入场 | React 侧封装同款过渡 |
| 主题 | class 策略 + 首屏前内联脚本注入（防 FOUC），支持 system/light/oled-dark/her + 高对比 | class 策略 + index.html 内联防闪烁脚本 |
| 滚动条 | 0.45rem 圆头、hover 才显 | 同款细化 |

**关键文件参考（Open WebUI）**：`src/tailwind.css`（令牌真相源）、`src/app.html`（防闪烁注入）、`src/lib/components/common/Modal.svelte` + `src/lib/utils/transitions/index.ts`（动效范式）。

---

## 2. 执行路线（分阶段，每阶段可独立验证、可回滚）

### Phase 1 — 设计系统地基（首个可执行块）
1. **装 Tailwind v4**：`@tailwindcss/vite` + `@tailwindcss/postcss`，在 `vite.config.ts` 接入插件。
2. **令牌文件** `src/styles/tokens.css`：`@theme` 定义 OKLCH 灰度 + 品牌变量（保留 `--primary` 蓝以兼容过渡期）。
3. **全局样式** `src/styles/app.css`：Inter 字体、`@layer base`、滚动条细化、`:focus-visible` 环、`.markdown-prose` 排版类。
4. **过渡库** `src/lib/transitions.ts`：`flyAndScale` 的 React 实现（建议 framer-motion 或纯 CSS keyframes）。
5. **主题引擎** `ThemeProvider`（Context）+ `localStorage` 持久化 + `index.html` 首屏内联脚本（防闪烁），支持 `dark / light / system / oled`。
6. **基础组件库**（对齐 OWUI 视觉）：`Button`、`Modal`、`Dropdown`、`Tooltip`、`Switch`、`Spinner`。
7. 在 `App.tsx` 接通 `ThemeProvider`，验证暗/亮切换无闪烁。

### Phase 2 — App Shell 重构
1. 侧边栏：窄图标栏 + 可拖拽主栏 + `0.5px` 细分割线；移动端遮罩抽屉。
2. 主区：聊天优先布局，约束最大宽度（`max-w-[58rem]` 等）。
3. 顶栏 / 右面板：改用 OWUI 极简中性语言，弱化现有蓝色主色。

### Phase 3 — 聊天体验对齐
1. `ChatBox` 气泡：`rounded-3xl` + `gray-850`、左右对齐、流式 `shimmer` 占位。
2. 消息 Markdown：`prose dark:prose-invert`，正文 `0.9375rem` leading-relaxed。
3. 输入区：对齐 OWUI `MessageInput`（多模态 / 命令 / @）。
4. 所有弹层统一 `flyAndScale`。

### Phase 4 — 12 页逐页换肤
逐页把 `App.css` 残留样式替换为 Tailwind 类；修复硬编码色（`recharts` 的 `#2563eb`、`xyflow/SkillGraph` 的 `#ef4444/#22c55e/#2563eb/#888`、`brand` 渐变 `#a78bfa`）改用 CSS 变量；清理散落内联 `style`。
页面清单：Dashboard / AgentStudio / Roadmap / Tasks / Quiz / Revision / Feynman / Materials / SkillGraph / Insights / Export / Settings。

### Phase 5 — 打磨
空状态 / 加载态完备化、a11y（focus-trap、skip-link、高对比模式）、响应式断点（768）、图标统一（替换为 OWUI 风格或 lucide）、修复缺失的 `vite.svg` favicon。

---

## 3. 风险与注意
- `App.css`（1647 行）需**逐步废弃**：每个 Phase 迁移一部分、验证一部分，不可一次性删除，避免回归。
- 图表/图谱组件内硬编码色**必须**改为 CSS 变量，否则换肤不彻底。
- 当前 `.light` 主题虽已写好但是死代码，Phase 1 主题引擎需把它真正接通。
- 现有 `App.tsx` 与 `Dashboard` 重复 fetch 同一接口，迁移时可顺手引入 TanStack Query（可选，非必须）。
- 建议每阶段小步提交，便于回滚。

## 4. 待确认项
- **品牌名**：代码内为 "Cortex"，仓库名为 `career-coach-agent`。是否改为「职业教练 / Career Coach」对齐仓库名？（不影响 Phase 1，可后定）

## 5. 建议起点
先只做 **Phase 1**，交付一个「能暗/亮/系统切换、基础组件库就绪、无首屏闪烁」的地基，再逐页推进 Phase 2–5。
