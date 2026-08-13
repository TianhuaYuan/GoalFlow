> **状态：已归档（2026-08-13）**。本文为历史决策/过程文档，保留供演进上下文参考；当前实现以 `docs/ARCHITECTURE.md` 与最新源码为准。

# UI 改造 · 最终定稿方案（已锁定）

> 目标：前端视觉/交互对齐 Open WebUI（v0.11.0）。本方案为最终锁定版，所有维度已确认，执行按 Phase 1→5 推进，每阶段可独立验证、可回滚。

## 一、已锁定决策（全维度）

| 维度 | 决策 |
|---|---|
| 框架（基线） | 保留 React 19 + Vite 6 + TypeScript |
| 样式（基线） | Tailwind CSS v4（`@tailwindcss/vite`） |
| 主题（基线） | 暗色优先 + 亮色 + 跟随系统 + OLED 纯黑（class 策略 + 首屏防闪烁） |
| D1 配色 | 全中性灰 OKLCH 色阶 + 仅表单控件蓝（focus / checkbox） |
| D2 布局 | OWUI 式：窄图标栏 + 可拖拽主侧栏 + 主区（聊天优先） |
| D3 组件 | Radix UI 原语 + 自封装（无障碍就绪，非纯自研） |
| D4 动效 | framer-motion（统一 `flyAndScale` 等入场/过渡） |
| D5 字体 | Inter（变量字体） |
| D6 图标 | lucide-react（细线风，对齐 OWUI） |
| D7 品牌 | `Cortex` → 「职业教练 / Career Coach」 |
| D8 聊天 | 复刻 OWUI 气泡（`rounded-3xl` + `gray-850` + 流式 shimmer） |

## 二、设计令牌规格（对齐 Open WebUI）

- **灰度 OKLCH**：`gray-50 … gray-950`，含 `gray-850 = oklch(0.27 0 0)` ≈ `#2b2b2b`、`gray-950` ≈ `#0d0d0d`（在 `src/styles/tokens.css` 的 `@theme` 中定义）。
- **强调色**：`blue-500/600` 仅用于输入框聚焦环与复选框选中态；其余全中性灰。
- **圆角**：气泡 `rounded-3xl`、模态 `rounded-4xl`、卡片/输入/按钮 `rounded-lg / rounded-xl`。
- **分割线**：`0.5px` 极细（`border-gray-850/30`）做层次，非重阴影。
- **字体**：Inter；正文 `0.9375rem` / `leading-relaxed`。
- **动效**：`flyAndScale`（y:-8, start:0.95, dur:200, cubicOut）。
- **滚动条**：`0.45rem` 圆头、hover 才显。

## 三、新增依赖

- `tailwindcss@4` + `@tailwindcss/vite`
- `@radix-ui/react-{dialog,dropdown-menu,tooltip,switch,checkbox,popover,slot,scroll-area,separator,...}`
- `framer-motion`
- `lucide-react`
- `@fontsource-variable/inter`（或自托管 woff2）

## 四、执行路线（分阶段）

### Phase 1 — 设计系统地基
1. `vite.config.ts` 接入 `@tailwindcss/vite`。
2. `src/styles/tokens.css`：`@theme` 定义 OKLCH 灰阶 + 品牌变量（保留 `--primary` 蓝以兼容过渡期）。
3. `src/styles/app.css`：Inter 字体、`@layer base`、滚动条细化、`:focus-visible` 环、`.markdown-prose`（prose dark:prose-invert）。
4. `src/theme/ThemeProvider.tsx`：Context + `localStorage` 持久化，支持 `dark/light/system/oled`；`index.html` 内联防闪烁脚本 + `<meta name="theme-color">`。
5. `src/lib/transitions.ts`：`flyAndScale` 的 framer-motion 封装。
6. `src/components/ui/`：`Button / Modal / Dropdown / Tooltip / Switch / Spinner`（基于 Radix 原语自封装）。
7. `App.tsx` 接通 `ThemeProvider`，验证暗/亮/系统切换无闪烁。

### Phase 2 — App Shell 重构
- 窄图标栏 + 可拖拽主侧栏（Radix Slot + 拖拽交互）+ `0.5px` 细分割线；移动端遮罩抽屉。
- 主区聊天优先，约束 `max-width`。
- 顶栏 / 右工作台：可折叠右面板保留并入主区或置于侧栏（按 D2 选 OWUI 栏，右面板作为可折叠区块）。

### Phase 3 — 聊天体验
- `ChatBox` 气泡：`rounded-3xl` + `gray-850`、左右对齐、流式 `shimmer` 占位。
- 消息 Markdown：`prose dark:prose-invert`。
- 输入区对齐 OWUI（多模态 / 命令 / @）。
- 所有弹层统一 `flyAndScale`。

### Phase 4 — 十二页换肤
- 逐页把 `App.css` 残留样式替换为 Tailwind 类。
- 修硬编码色：`recharts` `#2563eb`、`xyflow/SkillGraph` `#ef4444/#22c55e/#2563eb/#888`、`brand` 渐变 `#a78bfa` → 改为 CSS 变量。
- 清理散落内联 `style`。
- 页面清单：Dashboard / AgentStudio / Roadmap / Tasks / Quiz / Revision / Feynman / Materials / SkillGraph / Insights / Export / Settings。

### Phase 5 — 打磨
- 空状态 / 加载态完备化；a11y（focus-trap、skip-link、高对比模式）；响应式断点（768）；图标统一 lucide-react；修复缺失的 `vite.svg` favicon。

## 五、品牌重命名范围
- 代码与文案 `Cortex` → 「职业教练 / Career Coach」：`main.tsx`、`index.html` `<title>`、`App.tsx` 品牌区及可见文案。
- 仓库名 `career-coach-agent` 不变。

## 六、风险与注意
- `App.css`（1647 行）逐步废弃：每 Phase 迁移一部分、验证一部分，不可一次性删除，避免回归。
- `recharts` / `xyflow` 硬编码色**必须**改为 CSS 变量，否则换肤不彻底。
- 现有 `.light` 死代码由 Phase 1 主题引擎真正接通。
- `App.tsx` 与 `Dashboard` 重复 fetch 同一接口，可在迁移时顺手引入 TanStack Query（可选）。
- 建议每阶段小步提交，便于回滚。
