"""Agent 编排公共工具（复制自 cr-agent backend/core/common.py 与 api/reviews.py，按 Cortex 适配）。

- `_sse_event` / `_is_user_node`：复制自 cr-agent api/reviews.py（SSE 事件流协议，~1KB 填充刷缓冲区）
- `extract_json_array`：复制自 cr-agent core/common.py（LLM 输出 JSON 数组提取）
"""
import json
import re

# ── SSE 事件构造（精简自 cr-agent api/reviews.py _sse_event）────────────────

def _sse_event(event: str, data: dict) -> str:
    """构造一条 SSE 事件（event: 行 + data: 行），填充到 ~1KB 触发浏览器缓冲区刷出。

    填充作为 SSE 注释行（: ...）塞在事件体内，避免破坏 `\\n\\n` 事件边界。
    """
    payload = json.dumps(data, ensure_ascii=False)
    body = f"event: {event}\ndata: {payload}\n"
    need = 1024 - len(body) - 2  # ": \n\n" = 4, but body already has \n, so 3
    if need > 0:
        body += ": " + " " * need + "\n\n"
    else:
        body += "\n"
    return body


def _is_user_node(name: str) -> bool:
    """判断 langgraph 事件节点名是否为业务节点（排除框架根图 / 内部下划线节点）。"""
    if not name:
        return False
    if name == "LangGraph":
        return False
    if name.startswith("_"):
        return False
    return True


# ── JSON 数组提取（复制自 cr-agent core/common.py extract_json_array）────────

def extract_json_array(text: str) -> list:
    """从 LLM 文本提取 JSON 数组。

    LLM 常把 JSON 包在 ```json ... ``` 或夹杂解释文字里，不能直接 json.loads 整个文本。
    先剥掉 markdown 代码围栏（```json / ```），然后用正则抓第一个 '[' 到最后一个 ']'。
    若找不到数组，尝试抓单个对象 {…} 当单元素数组。
    若都找不到，匹配「无问题」关键词 → 返回空数组。
    全部失败抛 ValueError。
    """
    # 先剥掉 markdown 代码围栏 ```json ... ```
    text = re.sub(r"```(?:json)?\s*\n?", "", text)

    # 尝试 JSON 数组
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, list):
                return data
        except json.JSONDecodeError:
            pass

    # 尝试单个 JSON 对象 → 当单元素数组
    obj_match = re.search(r"\{.*\}", text, re.DOTALL)
    if obj_match:
        try:
            obj = json.loads(obj_match.group(0))
            if isinstance(obj, dict):
                return [obj]
        except json.JSONDecodeError:
            pass

    # 尝试匹配「无问题」关键词
    no_issue = re.search(
        r"没[有找到发现]|未[发现找到]|no\s*(issue|problem|finding)s?|nothing\s*(to\s*)?report|clean|all\s*good",
        text, re.IGNORECASE,
    )
    if no_issue:
        return []

    raise ValueError("响应中找不到 JSON 数组")
