#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""可视化 Git 仓库的提交时间分布。

统计维度：
  1. 月度提交趋势
  2. 一天中的小时分布（0-23 时）
  3. 星期分布（周一 ~ 周日）
  4. 星期 x 小时热力图
  5. 作者提交排行（Top N）

用法示例：
    python git_commit_time_distribution.py
    python git_commit_time_distribution.py --all
    python git_commit_time_distribution.py --since "2024-01-01" --show
    python git_commit_time_distribution.py --repo D:/code/proj --output stats.png
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np
from matplotlib import font_manager

WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
FIELD_SEP = "\x1f"  # git pretty format 的自定义分隔符，避免提交信息里含分隔符导致解析错乱


# --------------------------------------------------------------------------- #
# 环境 / 数据收集
# --------------------------------------------------------------------------- #
def setup_fonts() -> None:
    """让 matplotlib 能正常显示中文与负号。"""
    preferred = [
        "Microsoft YaHei",
        "SimHei",
        "Noto Sans CJK SC",
        "Source Han Sans SC",
        "WenQuanYi Micro Hei",
        "PingFang SC",
    ]
    installed = {f.name for f in font_manager.fontManager.ttflist}
    available = [name for name in preferred if name in installed]
    matplotlib.rcParams["font.sans-serif"] = available + list(matplotlib.rcParams["font.sans-serif"])
    matplotlib.rcParams["axes.unicode_minus"] = False
    if not available:
        print("警告：未找到中文字体，图表中的中文可能显示为方块。", file=sys.stderr)


def run_git(args: list[str], repo: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(repo),
            capture_output=True,
            check=True,
        )
    except FileNotFoundError:
        sys.exit("错误：未找到 git 命令，请确认已安装 Git 并已加入 PATH。")
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", "replace").strip()
        sys.exit(f"错误：git 执行失败。\n  {' '.join(args)}\n  {detail}")
    return proc.stdout.decode("utf-8", "replace")


def collect_commits(repo: Path, all_branches: bool, since: str | None) -> list[dict]:
    """返回 [{sha, author, dt(本地时区 aware datetime), subject}, ...]"""
    fmt = FIELD_SEP.join(["%H", "%an", "%ai", "%s"])
    args = ["log", f"--pretty=format:{fmt}"]
    if all_branches:
        args.append("--all")
    if since:
        args.append(f"--since={since}")

    commits: list[dict] = []
    for line in run_git(args, repo).splitlines():
        if not line.strip():
            continue
        parts = line.split(FIELD_SEP)
        if len(parts) < 4:
            continue
        sha, author, date_str = parts[0], parts[1], parts[2]
        subject = FIELD_SEP.join(parts[3:])
        try:
            # %ai 形如 "2024-01-02 03:04:05 +0800"，先解析再转到本机时区
            dt = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S %z").astimezone()
        except ValueError:
            continue
        commits.append({"sha": sha, "author": author, "dt": dt, "subject": subject})
    return commits


# --------------------------------------------------------------------------- #
# 绘图
# --------------------------------------------------------------------------- #
def _bar_with_labels(ax, x, values, color, xlabels, rotate=0, integer_axis=True):
    bars = ax.bar(x, values, color=color, edgecolor="white", linewidth=0.6)
    top = max(values) if len(values) else 0
    for bar, value in zip(bars, values):
        if value <= 0:
            continue
        ax.annotate(
            f"{int(value)}",
            xy=(bar.get_x() + bar.get_width() / 2, bar.get_height()),
            xytext=(0, 2),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=8,
            color="#333333",
        )
    ax.set_xticks(x)
    ax.set_xticklabels(xlabels, rotation=rotate, ha="right" if rotate else "center", fontsize=9)
    ax.set_ylim(0, top * 1.18 if top else 1)
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    ax.set_axisbelow(True)
    if integer_axis:
        ax.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True))


def plot(commits: list[dict], out_path: Path, title: str, top_authors: int) -> dict:
    dts = [c["dt"] for c in commits]
    hours = np.array([d.hour for d in dts])
    dows = np.array([d.weekday() for d in dts])

    # 月度统计
    month_counter = Counter(d.strftime("%Y-%m") for d in dts)
    months = sorted(month_counter)
    month_values = [month_counter[m] for m in months]
    month_labels = [m if len(months) <= 18 else m if m.endswith(("-01", "-07")) else "" for m in months]

    hour_values = [int((hours == h).sum()) for h in range(24)]
    dow_values = [int((dows == d).sum()) for d in range(7)]

    # 星期 x 小时热力图
    heat = np.zeros((7, 24), dtype=int)
    for dow, hour in zip(dows, hours):
        heat[dow, hour] += 1

    author_counter = Counter(c["author"] for c in commits).most_common(top_authors)
    authors = [a for a, _ in author_counter][::-1]
    author_values = [n for _, n in author_counter][::-1]

    fig = plt.figure(figsize=(16, 11), constrained_layout=True)
    fig.suptitle(title, fontsize=15, fontweight="bold")
    gs = fig.add_gridspec(3, 2)
    ax_month = fig.add_subplot(gs[0, :])
    ax_hour = fig.add_subplot(gs[1, 0])
    ax_dow = fig.add_subplot(gs[1, 1])
    ax_heat = fig.add_subplot(gs[2, 0])
    ax_author = fig.add_subplot(gs[2, 1])

    # 1) 月度趋势
    x = np.arange(len(months))
    bars = ax_month.bar(x, month_values, color="#4C8BF5", edgecolor="white", linewidth=0.6)
    if len(months) <= 24:
        for bar, value in zip(bars, month_values):
            ax_month.annotate(
                f"{value}",
                xy=(bar.get_x() + bar.get_width() / 2, bar.get_height()),
                xytext=(0, 2),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=8,
                color="#333333",
            )
    ax_month.set_xticks(x)
    ax_month.set_xticklabels(month_labels, rotation=45 if len(months) > 6 else 0, ha="right" if len(months) > 6 else "center")
    ax_month.set_title("月度提交趋势", fontsize=11)
    ax_month.set_ylabel("提交次数")
    ax_month.grid(axis="y", linestyle=":", alpha=0.5)
    ax_month.set_axisbelow(True)
    ax_month.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True))
    ax_month.set_xlim(-0.6, len(months) - 0.4 if len(months) > 0 else 1)

    # 2) 小时分布
    xh = np.arange(24)
    _bar_with_labels(ax_hour, xh, hour_values, "#F2A65A", [f"{h:02d}" for h in range(24)])
    ax_hour.set_title("一天中的提交分布（本地时间）", fontsize=11)
    ax_hour.set_xlabel("小时")
    ax_hour.set_ylabel("提交次数")
    ax_hour.axvspan(-0.5, 5.5, color="#8E8E8E", alpha=0.08, zorder=0)  # 凌晨时段

    # 3) 星期分布
    xd = np.arange(7)
    dow_colors = ["#7B9E89"] * 5 + ["#C9A227", "#C9A227"]
    _bar_with_labels(ax_dow, xd, dow_values, "#000000", WEEKDAYS)
    for bar, color in zip(ax_dow.patches, dow_colors):
        bar.set_color(color)
    ax_dow.set_title("按星期分布", fontsize=11)
    ax_dow.set_ylabel("提交次数")

    # 4) 热力图
    im = ax_heat.imshow(heat, aspect="auto", cmap="YlOrRd")
    ax_heat.set_xticks(range(24))
    ax_heat.set_xticklabels([f"{h:02d}" for h in range(24)], fontsize=7)
    ax_heat.set_yticks(range(7))
    ax_heat.set_yticklabels(WEEKDAYS)
    ax_heat.set_xlabel("小时")
    ax_heat.set_title("星期 x 小时 提交热力图", fontsize=11)
    vmax = heat.max() if heat.size else 0
    for r in range(7):
        for c in range(24):
            value = heat[r, c]
            if value == 0:
                continue
            ax_heat.text(
                c, r, str(value), ha="center", va="center", fontsize=7,
                color="white" if vmax and value > vmax * 0.6 else "#333333",
            )
    fig.colorbar(im, ax=ax_heat, fraction=0.03, pad=0.015)

    # 5) 作者排行
    if authors:
        ax_author.barh(np.arange(len(authors)), author_values, color="#6C8EBF", edgecolor="white")
        ax_author.set_yticks(np.arange(len(authors)))
        ax_author.set_yticklabels(authors, fontsize=9)
        max_v = max(author_values)
        for i, value in enumerate(author_values):
            ax_author.text(value, i, f" {value}", va="center", fontsize=8, color="#333333")
        ax_author.set_xlim(0, max_v * 1.15)
        ax_author.grid(axis="x", linestyle=":", alpha=0.5)
        ax_author.set_axisbelow(True)
        ax_author.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True))
        ax_author.set_title(f"作者提交排行（Top {len(authors)}）", fontsize=11)
        ax_author.set_xlabel("提交次数")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=150, bbox_inches="tight")

    # 控制台摘要（在绘图后计算，避免影响画布）
    summary = {
        "total": len(commits),
        "first": min(dts) if dts else None,
        "last": max(dts) if dts else None,
        "peak_month": month_counter.most_common(1)[0] if month_counter else None,
        "peak_hour": int(np.argmax(hour_values)) if hour_values else 0,
        "peak_hour_count": max(hour_values) if hour_values else 0,
        "peak_dow": int(np.argmax(dow_values)) if dow_values else 0,
        "peak_dow_count": max(dow_values) if dow_values else 0,
        "authors": author_counter[::-1],
        "weekend_ratio": float(dow_values[5] + dow_values[6]) / len(commits) if commits else 0.0,
        "workhour_ratio": float(sum(hour_values[9:19])) / len(commits) if commits else 0.0,
        "fig": fig,
    }
    return summary


# --------------------------------------------------------------------------- #
# 入口
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="可视化当前 Git 仓库的提交时间分布",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--repo", default=".", help="Git 仓库路径")
    parser.add_argument("--all", action="store_true", help="包含所有分支的提交")
    parser.add_argument("--since", default=None, help="只统计该时间之后的提交，如 2024-01-01")
    parser.add_argument("--output", default="git_commit_time_distribution.png", help="输出图片路径")
    parser.add_argument("--top", type=int, default=10, help="作者排行展示数量")
    parser.add_argument("--show", action="store_true", help="保存后弹窗显示图表")
    args = parser.parse_args(argv)

    setup_fonts()

    repo = Path(args.repo).resolve()
    if not repo.is_dir():
        sys.exit(f"错误：目录不存在：{repo}")
    try:
        subprocess.run(
            ["git", "rev-parse", "--git-dir"],
            cwd=str(repo), capture_output=True, check=True,
        )
    except FileNotFoundError:
        sys.exit("错误：未找到 git 命令，请确认已安装 Git 并已加入 PATH。")
    except subprocess.CalledProcessError:
        sys.exit(f"错误：{repo} 不是 Git 仓库。")

    commits = collect_commits(repo, args.all, args.since)
    if not commits:
        sys.exit("错误：没有可统计的提交记录。")

    scope = "所有分支" if args.all else "当前分支"
    title = f"{repo.name} 提交时间分布（{scope}，共 {len(commits)} 次提交）"
    out_path = Path(args.output)
    if not out_path.is_absolute():
        out_path = repo / out_path

    summary = plot(commits, out_path, title, max(1, args.top))

    print(f"仓库      : {repo}")
    print(f"统计范围  : {scope}, 共 {summary['total']} 次提交")
    print(f"时间区间  : {summary['first']:%Y-%m-%d %H:%M} ~ {summary['last']:%Y-%m-%d %H:%M}")
    if summary["peak_month"]:
        print(f"最忙月份  : {summary['peak_month'][0]}（{summary['peak_month'][1]} 次）")
    print(f"最忙时段  : {summary['peak_hour']:02d}:00 - {summary['peak_hour']:02d}:59（{summary['peak_hour_count']} 次）")
    print(f"最忙星期  : {WEEKDAYS[summary['peak_dow']]}（{summary['peak_dow_count']} 次）")
    print(f"工作时间比: {summary['workhour_ratio']:.1%}（09:00-18:59）")
    print(f"周末占比  : {summary['weekend_ratio']:.1%}")
    print("作者排行  :")
    for author, count in summary["authors"]:
        print(f"    {count:>4}  {author}")
    print(f"图片已保存: {out_path}")

    if args.show:
        plt.show()
    else:
        plt.close(summary["fig"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
