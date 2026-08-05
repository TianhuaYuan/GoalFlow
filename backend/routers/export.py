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
from services.obsidian_exporter import (
    GitUnavailableError,
    generate_vault,
    git_commit_baseline,
    git_commit_export,
    git_init_if_needed,
    vault_restore,
    vault_stage_diff,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/export")


def _zip_dir(src: Path, zip_path: Path) -> Path:
    # 排除 .git（git diff 审批维护的基线仓库，不应打进用户 zip）
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for file in src.rglob("*"):
            if file.is_file() and ".git" not in file.parts:
                zf.write(file, file.relative_to(src))
    return zip_path


@router.post("/obsidian/preview")
async def preview_obsidian(db: AsyncSession = Depends(get_db), tier: str = "full"):
    """生成预览 diff：基线存档 → 重新生成 → git add → 返回 staged diff。

    人类在环审批（移植 obsidian-knowledge-agent 的 git diff 审批）：
    审阅返回的 diff 后再「批准并导出」（/obsidian?commit=true）或「放弃」（?commit=false）。
    vault 已写入磁盘但未 commit；git 不可用降级：跳过 diff，直接生成并返回（git_available=false）。
    """
    vault = settings.data_dir / "vault"
    vault.mkdir(parents=True, exist_ok=True)
    try:
        git_init_if_needed(vault)
        git_commit_baseline(vault)
        await generate_vault(db, tier=tier)
        diff_stat, diff = vault_stage_diff(vault)
        return {
            "diff_stat": diff_stat,
            "diff": diff,
            "tier": tier,
            "generated": True,
            "git_available": True,
        }
    except GitUnavailableError:
        await generate_vault(db, tier=tier)
        return {
            "diff_stat": "",
            "diff": "",
            "tier": tier,
            "generated": True,
            "git_available": False,
            "message": "git 不可用，已直接生成；可直接批准导出（无法展示 diff）。",
        }


@router.post("/obsidian")
async def export_obsidian(
    db: AsyncSession = Depends(get_db),
    tier: str = "full",
    commit: bool = True,
):
    """生成 Obsidian 库并打包 zip（可直接拖进 Obsidian）。

    tier：full（默认，全量重建）/ small（增量）/ capture（轻量快照）。
    commit：true（默认，保持原行为）git add + commit 正式落盘本次导出；false 先 vault_restore
    还原到基线（放弃未批准改动）再打包。git 不可用时降级：跳过 git 归档/还原，直接生成导出（不阻塞）。
    """
    vault = await generate_vault(db, tier=tier)
    try:
        git_init_if_needed(vault)
        if commit:
            git_commit_export(vault, tier)
        else:
            vault_restore(vault)
    except GitUnavailableError:
        logger.warning("git 不可用，Obsidian 导出降级跳过 git 归档/还原")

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
    """掌握度 PDF 报告（fpdf2 Table + 回退字体 + 标题/章节）。

    复用 vendor fpdf2：Table（表头/斑马纹/跨页重复表头）+ set_fallback_fonts（中英混排）。
    """
    topics = (await db.execute(select(SkillTopic).order_by(SkillTopic.name))).scalars().all()

    from fpdf import FPDF
    from fpdf.fonts import FontFace

    def add_font(pdf: FPDF, family: str, style: str, path: str) -> bool:
        if not path or not Path(path).exists():
            return False
        try:
            pdf.add_font(family, style, path)
            return True
        except Exception:  # noqa: BLE001
            return False

    pdf = FPDF()
    # 字体解析：优先「原生拉丁 TTF + CJK 回退」（set_fallback_fonts 让中文回退、拉丁走原生字体）；
    # 无原生拉丁对则 CJK 全用（拉丁字符也由 CJK 字体渲染，伪粗体保证表头可用）。
    latin_candidates = (
        (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
        (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
        (r"C:\Windows\Fonts\times.ttf", r"C:\Windows\Fonts\timesbd.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    )
    cjk_candidates = (
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\msyh.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    )

    latin_ok = False
    for reg, bold in latin_candidates:
        if add_font(pdf, "latin", "", reg):
            latin_ok = add_font(pdf, "latin", "B", bold)
            break
    cjk_path = next((c for c in cjk_candidates if add_font(pdf, "cjk", "", c)), None)

    if latin_ok and cjk_path:
        # exact_match=False：CJK 字体通常只有常规字重，粗体/斜体标题里也允许回退
        pdf.set_fallback_fonts(["cjk"], exact_match=False)
        main_family, has_cjk = "latin", True
    elif cjk_path:
        add_font(pdf, "cjk", "B", cjk_path)  # 伪粗体：同一字体注册 B 字重，表头/标题可用
        main_family, has_cjk = "cjk", True
    else:
        main_family, has_cjk = "Helvetica", False

    def zh(zh_text: str, en_text: str) -> str:
        return zh_text if has_cjk else en_text

    # ── 标题页 ──
    pdf.add_page()
    pdf.set_font(main_family, "B", 26)
    pdf.cell(0, 14, zh("掌握度报告", "Mastery Report"), align="CENTER", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(main_family, "", 12)
    pdf.set_text_color(130, 130, 130)
    pdf.cell(
        0,
        8,
        zh(f"生成日期：{date.today().isoformat()}", f"Generated on {date.today().isoformat()}"),
        align="CENTER",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_text_color(0, 0, 0)
    pdf.ln(6)
    if not topics:
        pdf.multi_cell(0, 8, zh("还没有主题，先去学习并答题吧。", "No topics yet — start learning and take quizzes."), new_x="LMARGIN", new_y="NEXT")
    else:
        pdf.cell(0, 8, zh(f"共 {len(topics)} 个主题", f"{len(topics)} topics"), align="CENTER", new_x="LMARGIN", new_y="NEXT")

    # ── 章节标题 + 掌握度表格（表头/斑马纹/跨页自动分页重复表头） ──
    pdf.add_page()
    pdf.set_font(main_family, "B", 15)
    pdf.cell(0, 10, zh("主题掌握度总览", "Mastery Overview"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font(main_family, "", 10.5)

    with pdf.table(
        first_row_as_headings=True,
        col_widths=(2.6, 0.9, 1.0, 1.5),
        cell_fill_mode="ROWS",
        cell_fill_color=(245, 245, 248),
        repeat_headings=True,
        headings_style=FontFace(emphasis="BOLD"),
        text_align="LEFT",
        padding=2,
    ) as table:
        table.row((zh("主题", "Topic"), zh("掌握度", "Mastery"), zh("状态", "Status"), zh("调整原因", "Adjust reason")))
        for t in topics:
            table.row(
                (
                    t.name,
                    f"{int(t.current_mastery * 100)}%",
                    t.status,
                    (t.adjust_reason or "").replace("\n", " ")[:80],
                )
            )

    return Response(
        content=bytes(pdf.output()),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="mastery-{date.today().isoformat()}.pdf"'},
    )
