import type { Transition, Variants } from 'framer-motion'

// 对齐 Open WebUI 的统一弹层动效：上浮 + 缩放
export const flyAndScale: Variants = {
  initial: { opacity: 0, y: -8, scale: 0.95 },
  animate: { opacity: 1, y: 0, scale: 1 },
  exit: { opacity: 0, y: -8, scale: 0.95 },
}

export const flyAndScaleTransition: Transition = {
  duration: 0.2,
  ease: [0.16, 1, 0.3, 1],
}
