#!/usr/bin/env python3
"""Render a self-contained SVG and a 3x PNG for a GitHub profile README."""
from __future__ import annotations
import argparse
import datetime as dt
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib import font_manager
from matplotlib.offsetbox import AnnotationBbox, OffsetImage, DrawingArea
from matplotlib.patches import FancyArrowPatch, Rectangle, Circle
from sklearn.decomposition import PCA
from embed_utils import get_embeddings, DEFAULT_MODEL, REFERENCE_FOODS
from emoji_images import get_emoji_image
from update_history import instant

BG, INK, MUTED, BORDER, ACCENT = "#ffffff", "#24292f", "#57606a", "#d0d7de", "#0969da"
LOCAL = ZoneInfo("Asia/Shanghai")
FOOD_EMOJI = {"西兰花":"🥦", "豆腐":"🍙", "草莓":"🍓", "南瓜":"🎃", "苹果":"🍎", "蘑菇":"🍄", "玉米":"🌽"}
PALETTE = {"西兰花":"#4C9A5C", "豆腐":"#A7998A", "草莓":"#D24A50", "南瓜":"#E08A3E", "苹果":"#8FB03F", "蘑菇":"#9C6B43", "玉米":"#D9B33F", "樱桃":"#BF425C", "菠萝":"#D9B33F"}
# Fit on a fixed reference vocabulary, keeping old positions stable as new
# statuses arrive. These anchors are already cached; they are not history.
ANCHORS = list(REFERENCE_FOODS)


def setup_fonts():
    available = {f.name for f in font_manager.fontManager.ttflist}
    candidates = ["Noto Sans CJK SC", "Noto Sans SC", "PingFang SC", "Arial Unicode MS"]
    chosen = [f for f in candidates if f in available]
    plt.rcParams.update({"font.family":"sans-serif", "font.sans-serif":chosen + ["DejaVu Sans"],
                         "axes.unicode_minus":False, "svg.fonttype":"path", "svg.hashsalt":"talking-food",
                         "image.composite_image":False})


def bounds(entry, now):
    start = instant(entry["start"])
    end = instant(entry["end"]) if entry["end"] else now
    if entry["end"] and len(entry["end"]) == 10:
        end += dt.timedelta(days=1)  # legacy demo dates were inclusive
    return start, max(start, end)


def duration(entry, now):
    start, end = bounds(entry, now)
    return max(0, (end - start).total_seconds() / 86400)


def duration_label(days):
    return "<1d" if days < 1 else f"{int(days)}d"


def layout(history, cache, model):
    foods = list(dict.fromkeys(x["food"] for x in history))
    if not foods:
        return {}, foods
    embs = get_embeddings(list(dict.fromkeys(ANCHORS + foods)), cache, model)
    def matrix(names):
        a = np.asarray([embs[f] for f in names], dtype=float)
        norms = np.linalg.norm(a, axis=1, keepdims=True)
        if not np.all(norms > 0) or not np.all(np.isfinite(a)):
            raise ValueError("Invalid food embedding")
        return a / norms
    pca = PCA(n_components=2, svd_solver="full").fit(matrix(ANCHORS))
    return dict(zip(foods, pca.transform(matrix(foods)))), foods


def timeline(ax, history, now):
    ax.axis("off")
    intervals = [bounds(x, now) for x in history]
    first = min(s for s, _ in intervals)
    last = max(now, max(e for _, e in intervals))
    if len(history) == 1 and (last-first).total_seconds() < 60:
        ax.text(.5,.62,"First observation · " + history[0]["food"],transform=ax.transAxes,
                ha="center",fontsize=12,color=INK)
        ax.text(.5,.20,first.astimezone(LOCAL).strftime("Tracking since %Y-%m-%d %H:%M CST"),
                transform=ax.transAxes,ha="center",fontsize=9,color=MUTED)
        return
    span = max((last - first).total_seconds() / 86400, 1/1440)
    left, right = mdates.date2num(first), mdates.date2num(last)
    right = max(right, left + 1/1440)
    pad = span * .025
    ax.set_xlim(left-pad, right+pad)
    ax.set_ylim(0, 1)
    ax.add_patch(Rectangle((left, .40), right-left, .19, color="#f6f8fa", lw=0))
    for item, (start, end) in zip(history, intervals):
        a, b = mdates.date2num(start), mdates.date2num(end)
        ax.add_patch(Rectangle((a,.40), max(b-a, span*.002), .19,
                               facecolor=PALETTE.get(item["food"], "#7B6BA8"), lw=0))
        fraction = (b-a) / max(right-left, 1)
        # Short episodes still appear as a tick; avoid illegible overlapping text.
        if fraction >= .07 or len(history) == 1:
            pos = (a+b)/2 if len(history)>1 else (left+right)/2
            approximate = "~" if item.get("start_precision") == "approximate_day" else ""
            ax.text(pos, .70, approximate + duration_label(duration(item, now)), ha="center", fontsize=9, color=MUTED)
            ax.text(pos, .18, item["food"], ha="center", fontsize=10, color=INK)
            ax.text(pos, -.02, start.astimezone(LOCAL).strftime("%m.%d"),
                    ha="center", va="top", fontsize=8, color=MUTED)
    ax.text(left, .98, first.astimezone(LOCAL).strftime("%Y.%m.%d"), fontsize=9, color=MUTED, va="top")
    ax.text(right, .98, now.astimezone(LOCAL).strftime("%Y.%m.%d"), fontsize=9, color=MUTED, ha="right", va="top")
    marker = mdates.date2num(now)
    ax.plot([marker,marker], [.34,.65], color=ACCENT, lw=1.3, ls=(0,(2,2)))


def trajectory(ax, coords, history, now):
    ax.axis("off")
    foods = list(coords)
    values = np.asarray(list(coords.values()))
    center = (values.max(axis=0)+values.min(axis=0))/2
    span = max(float(np.ptp(values[:,0])), float(np.ptp(values[:,1])), .35)
    ax.set_xlim(center[0]-span*.85, center[0]+span*.85)
    ax.set_ylim(center[1]-span*.80, center[1]+span*.80)
    ax.set_aspect("equal")
    current = history[-1]["food"] if history[-1]["end"] is None else None
    totals = {f:sum(duration(e,now) for e in history if e["food"]==f) for f in foods}
    latest = {e["food"]: e for e in history}
    sizes = {f:46 for f in foods}
    transitions = [(a["food"],b["food"]) for a,b in zip(history, history[1:])]
    counts = {}
    step_labels = []
    for i,(a,b) in enumerate(transitions, 1):
        if a == b:  # emoji/message changes stay at the same semantic node
            continue
        pair = (a,b)
        repeat = counts.get(pair, 0)
        counts[pair] = repeat+1
        rad = .18 + repeat*.16
        ax.add_patch(FancyArrowPatch(coords[a],coords[b],connectionstyle=f"arc3,rad={rad}",
                     arrowstyle="-|>",mutation_scale=13,lw=1.6,
                     color="#9aa6b2",alpha=.55+.45*i/max(len(transitions),1),
                     shrinkA=32,shrinkB=34,zorder=1))
        delta = coords[b]-coords[a]
        midpoint = (coords[a]+coords[b])/2 + rad*.5*np.array([delta[1],-delta[0]])
        step_labels.append(ax.text(*midpoint,str(i),ha="center",va="center",fontsize=9,color=MUTED,zorder=2,
                bbox={"facecolor":BG,"edgecolor":"none","pad":1}))
    # Finalize equal-aspect transform before collision checks in screen space.
    ax.figure.canvas.draw()
    displays = {f:ax.transData.transform(coords[f]) for f in foods}
    offsets = {f:np.zeros(2) for f in foods}
    # Displace only artwork when nodes are close; faint leaders preserve exact
    # semantic positions. Labels are included in the collision envelope.
    for _ in range(100):
        moved = False
        for i,a in enumerate(foods):
            for b in foods[i+1:]:
                delta = displays[b]+offsets[b]-displays[a]-offsets[a]
                overlap = np.array([105.,135.]) - np.abs(delta)
                if np.all(overlap > 0):
                    axis = int(np.argmin(overlap))
                    push = np.zeros(2)
                    push[axis] = (1 if delta[axis]>=0 else -1)*overlap[axis]*.51
                    offsets[a] -= push
                    offsets[b] += push
                    moved = True
        if not moved:
            break
    for f in foods:
        point = coords[f]
        offset = offsets[f]*72/ax.figure.dpi
        if np.linalg.norm(offset)>2:
            ax.annotate("",xy=point,xytext=offset,textcoords="offset points",
                        arrowprops={"arrowstyle":"-", "color":BORDER,"lw":.8}, zorder=2)
        disc = DrawingArea(66,66,0,0)
        disc.add_artist(Circle((33,33),32,facecolor=BG,edgecolor=ACCENT if f==current else BG,lw=1.8))
        ax.add_artist(AnnotationBbox(disc,point,xybox=offset,boxcoords="offset points",frameon=False,zorder=3))
        entry = latest[f]
        # Missing emoji in real data stays missing. Food guesses are demo only.
        value = entry.get("emoji") if "emoji" in entry else FOOD_EMOJI.get(f)
        art = get_emoji_image(value) if value else None
        if art is not None:
            image = OffsetImage(np.asarray(art), zoom=sizes[f]/art.width, interpolation="lanczos", resample=True)
            ax.add_artist(AnnotationBbox(image,point,xybox=offset,boxcoords="offset points",frameon=False,zorder=4))
        else:
            ax.annotate("●",xy=point,xytext=offset,textcoords="offset points",ha="center",va="center",
                        fontsize=30,color=PALETTE.get(f,ACCENT),zorder=4)
        ax.annotate(f,xy=point,xytext=offset+np.array([0,-36]),textcoords="offset points",ha="center",va="top",
                    fontsize=11,color=INK,fontweight="bold" if f==current else "normal",zorder=5,
                    bbox={"facecolor":BG,"edgecolor":"none","pad":.5})
        approximate = "~" if any(e.get("start_precision") == "approximate_day" for e in history if e["food"] == f) else ""
        label = approximate + duration_label(totals[f]) + (" · now" if f==current else " total")
        ax.annotate(label,xy=point,xytext=offset+np.array([0,-51]),textcoords="offset points",ha="center",va="top",
                    fontsize=8.5,color=ACCENT if f==current else MUTED,zorder=5,
                    bbox={"facecolor":BG,"edgecolor":"none","pad":.5})

    # Keep transition numbers clear of the food names and duration captions.
    ax.figure.canvas.draw()
    renderer = ax.figure.canvas.get_renderer()
    captions = [text.get_window_extent(renderer).expanded(1.1,1.2)
                for text in ax.texts if text not in step_labels and text.get_text()]
    for label in step_labels:
        origin = ax.transData.transform(label.get_position())
        for shift in (0,12,-12,24,-24,36,-36,48,-48):
            label.set_position(ax.transData.inverted().transform(origin + [shift,0]))
            box = label.get_window_extent(renderer)
            if not any(box.overlaps(caption) for caption in captions):
                break


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--history",required=True)
    ap.add_argument("--embeddings-cache",default="data/food_embeddings.json")
    ap.add_argument("--out-svg",required=True)
    ap.add_argument("--out-png")
    ap.add_argument("--model",default=DEFAULT_MODEL)
    ap.add_argument("--today")
    ap.add_argument("--demo",action="store_true")
    args=ap.parse_args()
    now=instant(args.today) if args.today else dt.datetime.now(dt.timezone.utc)
    history=json.loads(Path(args.history).read_text())
    setup_fonts()
    fig=plt.figure(figsize=(10,5.2 if len(set(e["food"] for e in history))<=1 else 8.2),dpi=100,facecolor=BG)
    fig.text(.05,.95,"MyStatusTrajectory",fontsize=19,color=INK,fontweight="bold")
    is_demo = args.demo or "demo" in Path(args.history).name
    subtitle = "DEMO · synthetic history" if is_demo else "GitHub status history · updated " + now.astimezone(LOCAL).strftime("%Y-%m-%d %H:%M CST")
    fig.text(.05,.912,subtitle,fontsize=9,color=MUTED)
    if history:
        fig.text(.05,.858,"STATUS TIMELINE",fontsize=9,color=MUTED,fontweight="bold")
        timeline(fig.add_axes([.05,.68,.90,.145]),history,now)
        fig.text(.05,.635,"SEMANTIC TRAJECTORY",fontsize=9,color=MUTED,fontweight="bold")
        fig.text(.95,.635,"arrows = status order · ring = current",fontsize=8.5,color=MUTED,ha="right")
        coords,foods=layout(history,args.embeddings_cache,args.model)
        trajectory(fig.add_axes([.05,.10,.90,.49]),coords,history,now)
        if len(foods)==1:
            fig.text(.50,.08,"The next food starts the journey.",ha="center",fontsize=10,color=MUTED)
    else:
        fig.text(.5,.48,"Waiting for a talking-food status",ha="center",fontsize=16,color=INK)
    for name,fmt in [(args.out_svg,"svg"),(args.out_png,"png")]:
        if name:
            Path(name).parent.mkdir(parents=True,exist_ok=True)
            fig.savefig(name,format=fmt,dpi=300,facecolor=BG,metadata={"Date":None} if fmt=="svg" else None)
            if fmt == "svg":
                path = Path(name)
                path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")
            print(f"[render] {name}")
    plt.close(fig)


if __name__=="__main__":
    main()
