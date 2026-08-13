import { Component, type ErrorInfo, type ReactNode } from 'react'

interface Props { children: ReactNode }
interface State { hasError: boolean; message: string }

/** 渲染异常兜底：避免单个页面崩溃导致整个工作台白屏。 */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, message: '' }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message || '页面渲染出错' }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('ErrorBoundary caught:', error, info.componentStack)
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="product-error" role="alert">
          <span>页面渲染出错：{this.state.message}</span>
          <button className="btn btn--sm btn--ghost" onClick={() => { this.setState({ hasError: false, message: '' }) }}>重试</button>
        </div>
      )
    }
    return this.props.children
  }
}
