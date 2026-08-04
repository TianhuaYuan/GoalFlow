"""导出（/api/export）：Obsidian 库 / 备份 zip / 掌握度 CSV+PDF。

数据主权核心：一键带走全部数据。
"""

from __future__ import annotations

import csv
import io
import logging
import shutil
import zipfile
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, Response
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.database import get_db
from models.blindspot import BlindspotProfile
from models.incentive import FocusSession
from models.quiz import QuizAttempt
from models.skill import SkillTopic
from models.target import LearningPlan, LearningTask
from services.obsidian_exporter import generate_vault

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/export")


def _zip_dir(src: Path, zip_path: Path) -> Path:
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for file in src.rglob("*"):
            if file.is_file():
                zf.write(file, file.relative_to(src))
    return zip_path


@router.post("/obsidian")
async def export_obsidian(db: AsyncSession = Depends(get_db)):
    """生成 Obsidian 库并打包 zip（可直接拖进 Obsidian）。"""
    vault = await generate_vault(db)
    exports = settings.data_dir / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    zip_path = exports / f"cortex-vault-{date.today().isoformat()}.zip"
    _zip_dir(vault, zip_path)
    return FileResponse(zip_path, media_type="application/zip", filename=zip_path.name)


@router.post("/backup")
async def export_backup():
    """一键备份整个数据目录（config/data/knowledge/vault/exports…）。"""
    exports = settings.data_dir / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    zip_path = exports / f"cortex-backup-{date.today().isoformat()}.zip"
    # 排除 exports 自身（避免递归）
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for sub in ("config", "data", "knowledge", "uploads", "vault", "logs"):
            src = settings.data_dir / sub
            if not src.exists():
                continue
            for file in src.rglob("*"):
                if file.is_file():
                    zf.write(file, Path(sub) / file.relative_to(src))
    return FileResponse(zip_path, media_type="application/zip", filename=zip_path.name)


@router.get("/mastery.csv")
async def export_mastery_csv(db: AsyncSession = Depends(get_db)):
    """掌握度 CSV 导出。"""
    topics = (await db.execute(select(SkillTopic).order_by(SkillTopic.name))).scalars().all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["topic", "mastery", "status", "adjust_reason", "updated_at"])
    for t in topics:
        writer.writerow([t.name, round(t.current_mastery, 3), t.status, t.adjust_reason])
    content = buf.getvalue()
    return Response(
        content=content.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="mastery-{date.today().isoformat()}.csv"'},
    )


@router.get("/mastery.md")
async def export_mastery_md(db: AsyncSession = Depends(get_db)):
    """掌握度 markdown（Obsidian 双链格式）导出。"""
    topics = (await db.execute(select(SkillTopic).order_by(SkillTopic.name))).scalars().all()
    lines = ["# 掌握度总览", "", "| 主题 | 掌握度 | 状态 |", "|---|---|---|"]
    for t in topics:
        lines.append(f"| [[{t.name}]] | {int(t.current_mastery * 100)}% | {t.status} |")
    content = "\n".join(lines) + "\n"
    return Response(
        content=content.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="mastery-{date.today().isoformat()}.md"'},
    )


@router.get("/growth.md")
async def export_growth_evidence(db: AsyncSession = Depends(get_db)):
    """成长证据报告：目标/里程碑/掌握度/盲区改善/激励，一份可交付的 markdown。"""
    plans = (await db.execute(select(LearningPlan))).scalars().all()
    topics = (await db.execute(select(SkillTopic).order_by(SkillTopic.current_mastery.desc()))).scalars().all()
    blindspots = (await db.execute(select(BlindspotProfile).order_by(BlindspotProfile.severity.desc()))).scalars().all()
    tasks_done = (await db.execute(select(func.count()).select_from(LearningTask).where(LearningTask.status == "done"))).scalar_one()
    attempts = (await db.execute(select(func.count()).select_from(QuizAttempt))).scalar_one()
    correct = (await db.execute(select(func.count()).select_from(QuizAttempt).where(QuizAttempt.is_correct == True))).scalar_one()  # noqa: E712
    focus = (await db.execute(select(func.sum(FocusSession.duration_seconds)).select_from(FocusSession))).scalar_one() or 0

    lines = [
        "# 学习成长证据",
        "",
        f"> 生成时间：{date.today().isoformat()} ｜ 本地生成，数据主权归你所有",
        "",
        "## 一、学习投入",
        f"- 完成任务：**{tasks_done}** 项",
        f"- 自测作答：**{attempts}** 次（正确率 {round(correct / attempts * 100) if attempts else 0}%）",
        f"- 专注时间：**{focus // 60}** 分钟",
        f"- 学习路线：**{len(plans)}** 条",
        "",
        "## 二、能力掌握度（top 5）",
        "",
    ]
    for t in topics[:5]:
        lines.append(f"- **{t.name}**：{int(t.current_mastery * 100)}%（{t.status}）")
    lines += ["", "## 三、认知盲区（已识别）", ""]
    if blindspots:
        for b in blindspots[:5]:
            lines.append(f"- {b.title}（严重度 {b.severity}，{len(b.evidence or [])} 条证据）")
    else:
        lines.append("_暂无_")
    lines += ["", "## 四、说明", "本报告由 Cortex 本地生成，可作为成长过程的阶段证据。"]
    content = "\n".join(lines) + "\n"
    return Response(
        content=content.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="growth-{date.today().isoformat()}.md"'},
    )


@router.get("/mastery.pdf")
async def export_mastery_pdf(db: AsyncSession = Depends(get_db)):
    """掌握度 PDF 报告（fpdf2；尝试加载系统中文字体）。"""
    topics = (await db.execute(select(SkillTopic).order_by(SkillTopic.name))).scalars().all()

    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    # 中文字体：Windows 黑体，缺失则退回拉丁（中文显示为方块）
    font_added = False
    for cand in (r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\msyh.ttc", "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"):
        if Path(cand).exists():
            try:
                pdf.add_font("cjk", "", cand)
                font_added = True
                break
            except Exception:  # noqa: BLE001
                continue
    pdf.set_font("cjk", "", 16) if font_added else pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "Mastery Report" if not font_added else "掌握度报告", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("cjk", "", 11) if font_added else pdf.set_font("Helvetica", "", 11)
    for t in topics:
        name = t.name if font_added else "Topic"
        pdf.cell(0, 8, f"{name}  {int(t.current_mastery*100)}%  ({t.status})", new_x="LMARGIN", new_y="NEXT")

    return Response(
        content=bytes(pdf.output()),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="mastery-{date.today().isoformat()}.pdf"'},
    )
