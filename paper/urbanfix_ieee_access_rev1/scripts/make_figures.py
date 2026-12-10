"""Draw the revised paper's result figures from the committed result files.

    ai_service/.venv/bin/python paper/urbanfix_ieee_access_rev1/scripts/make_figures.py [--examples]

Run build_paper_data.py first (it writes latex/generated/sweep.json and geography.json).

Writes latex/figs/:
  fig_tau.pdf      validation sweep of tau per category, with the chosen tau (A4)
  fig_geo.pdf      share of valid pothole complaints flagged per country, with and
                   without Indian training photos (A11)
  fig_curves.pdf   validation mAP50 per epoch of the deployed models (from
                   ai_model/results/train/curves/*.csv)
  fig_errors.jpg   the error-analysis sheets of the deployed models (A6), one row per category, lettered
  fig05.pdf        every reachable questionnaire score per weight profile, read from
                   backend/constants/questionnaires.js and backend/utils/urgency.js (needs Node.js)
  fig10.jpg        (only with --examples) one detection per category on a test
                   photo, next to three app screens of the submitted Fig. 10. Needs the datasets in
                   ai_model/data/ and the weights in ai_model/weights/. The photo
                   is chosen by rule, not by eye: among the category's valid test
                   photos that pass its tau, the one whose s* is the median.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
AI = REPO / "ai_model"
LATEX = Path(__file__).resolve().parents[1] / "latex"
GEN = LATEX / "generated"
FIGS = LATEX / "figs"
OLD_FIG10 = REPO / "paper" / "urbanfix_ieee_access" / "latex" / "figs" / "fig10.jpg"

DEPLOYED = {"pothole": "pothole_india__yolov8n__s0", "litter": "garbage_litter__yolov8n__s0",
            "graffiti": "graffiti__yolov8n__s0"}
TITLE = {"pothole": "Pothole", "litter": "Litter", "graffiti": "Graffiti"}
INK, RED, GOLD, GREY = "#1F3A5F", "#B23A48", "#C98B12", "#8A94A6"

plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
                     "font.size": 8, "axes.spines.top": False, "axes.spines.right": False,
                     "pdf.fonttype": 42, "axes.linewidth": 0.6})


def fig_tau() -> None:
    data = json.loads((GEN / "sweep.json").read_text())
    fig, axes = plt.subplots(1, 3, figsize=(7.16, 2.0), sharey=True)
    for ax, (cat, d) in zip(axes, data.items()):
        sw = d["sweep"]
        t = [r["tau"] for r in sw]
        ax.plot(t, [100 * r["false_flag"]["rate"] for r in sw], color=INK, lw=1.2, label="valid complaints flagged")
        ax.plot(t, [100 * r["false_pass_wrong"]["rate"] for r in sw], color=RED, lw=1.2, ls="--",
                label="wrong-category complaints passed")
        ax.plot(t, [100 * r["false_pass_unrelated"]["rate"] for r in sw], color=GOLD, lw=1.2, ls=":",
                label="unrelated complaints passed")
        ax.axhline(20, color=GREY, lw=0.6)
        ax.axvline(d["tau"], color=INK, lw=0.6, ls="-.")
        ax.text(d["tau"] - 0.02, 96, f"$\\tau_k$={d['tau']:.2f}", ha="right", va="top", fontsize=7)
        ax.set_title(TITLE[cat], fontsize=8)
        ax.set_xlabel(r"$\tau$")
        ax.set_xlim(0, 0.92)
        ax.set_ylim(0, 100)
    axes[0].set_ylabel("% of validation complaints")
    axes[0].legend(loc="center left", fontsize=6.5, frameon=False, bbox_to_anchor=(0.0, 0.42))
    fig.tight_layout(pad=0.4)
    fig.savefig(FIGS / "fig_tau.pdf")
    plt.close(fig)


def fig_geo() -> None:
    d = json.loads((GEN / "geography.json").read_text())
    label = {"Japan": "Japan", "Czech": "Czech Rep.", "China_MotorBike": "China\n(motorbike)", "India": "India"}
    fig, ax = plt.subplots(figsize=(3.5, 2.1))
    w = 0.38
    for i, c in enumerate(d["countries"]):
        for j, (key, col, lab) in enumerate((("no_india", GREY, "trained without India"),
                                            ("with_india", INK, "trained with India (deployed)"))):
            r = d[key][c]
            x = i + (j - 0.5) * w
            ax.bar(x, 100 * r["rate"], w * 0.92, color=col, label=lab if i == 0 else None)
            ax.errorbar(x, 100 * r["rate"], yerr=[[100 * (r["rate"] - r["ci95"][0])], [100 * (r["ci95"][1] - r["rate"])]],
                        color="black", lw=0.6, capsize=1.5)
    ax.set_xticks(range(len(d["countries"])),
                  [f"{label[c]}\nn = {d['with_india'][c]['n']}" for c in d["countries"]], fontsize=6.5)
    ax.set_ylabel("Valid complaints flagged (%)")
    ax.set_ylim(0, 100)
    ax.legend(fontsize=6.5, frameon=False, loc="upper left")
    fig.tight_layout(pad=0.4)
    fig.savefig(FIGS / "fig_geo.pdf")
    plt.close(fig)


def fig_curves() -> None:
    fig, ax = plt.subplots(figsize=(3.5, 1.9))
    for (cat, tag), col in zip(DEPLOYED.items(), (INK, GOLD, RED)):
        rows = list(csv.DictReader((AI / "results" / "train" / "curves" / f"{tag}.csv").open()))
        best = json.loads((AI / "results" / "train" / f"{tag}.json").read_text())["best_epoch"]
        e = [int(r["epoch"]) for r in rows]
        v = [float(r["metrics/mAP50(B)"]) for r in rows]
        ax.plot(e, v, color=col, lw=1.1, label=TITLE[cat])
        ax.plot(best, v[e.index(best)], "o", color=col, ms=3)
    ax.set_xlabel("Epoch (cap: 40)")
    ax.set_ylabel("Validation box mAP50")
    ax.set_ylim(0, 0.8)
    ax.legend(fontsize=6.5, frameon=False, loc="lower right")
    fig.tight_layout(pad=0.4)
    fig.savefig(FIGS / "fig_curves.pdf")
    plt.close(fig)


def fig_scores() -> None:
    import itertools
    import subprocess

    js = (
        "const q=await import('./constants/questionnaires.js');const c=await import('./constants/categories.js');"
        "const u=await import('./utils/urgency.js');"
        "console.log(JSON.stringify({cats:c.CATEGORIES,w:Object.fromEntries(c.CATEGORIES.map(k=>[k,"
        "q.CATEGORY_QUESTIONNAIRES[k].map(x=>x.weight)])),hi:u.HIGH_THRESHOLD,mid:u.MEDIUM_THRESHOLD}))"
    )
    d = json.loads(subprocess.run(["node", "--input-type=module", "-e", js], cwd=REPO / "backend",
                                  capture_output=True, text=True, check=True).stdout)
    short = {"Pothole / Road Damage": "pothole", "Garbage / Litter": "litter", "Graffiti": "graffiti"}
    profiles: dict[tuple, list[str]] = {}
    for cat in d["cats"]:
        profiles.setdefault(tuple(d["w"][cat]), []).append(short.get(cat, cat))
    fig, ax = plt.subplots(figsize=(3.5, 1.25))
    ax.axvspan(0, d["mid"], color="#E3F1EA")
    ax.axvspan(d["mid"], d["hi"], color="#F3EBDD")
    ax.axvspan(d["hi"], 1, color="#F6E3E6")
    for x, lab in ((d["mid"] / 2, "Standard"), ((d["mid"] + d["hi"]) / 2, "Medium"), ((d["hi"] + 1) / 2, "High")):
        ax.text(x, len(profiles) + 0.15, lab, ha="center", fontsize=7, weight="bold")
    for i, (w, cats) in enumerate(sorted(profiles.items(), reverse=True)):
        y = len(profiles) - 1 - i + 0.5
        scores = sorted({sum(wi * yi for wi, yi in zip(w, ys)) / sum(w) for ys in itertools.product((0, 1), repeat=len(w))})
        ax.plot(scores, [y] * len(scores), "o", color=(INK, "#13747D")[i % 2], ms=3.5)
        ax.text(-0.02, y, f"{', '.join(cats)}\nw = ({', '.join(map(str, w))})", ha="right", va="center", fontsize=6.5)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, len(profiles) + 0.5)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("Questionnaire score $U$ (Eq. 2)")
    fig.tight_layout(pad=0.3)
    fig.savefig(FIGS / "fig05.pdf")
    plt.close(fig)


def fig_errors() -> None:
    """Stack the error sheets of the deployed models: one row per category, tiles lettered (a) to (l)."""
    from PIL import Image, ImageDraw, ImageFont

    sheets = [("pothole_india", "Pothole"), ("garbage_litter", "Litter"), ("graffiti", "Graffiti")]
    ims = [Image.open(AI / "results" / "figures" / f"errors_{f}.jpg").convert("RGB") for f, _ in sheets]
    serif = sans = None
    for p in ("/System/Library/Fonts/Supplemental/Times New Roman.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"):
        if Path(p).exists():
            serif = ImageFont.truetype(p, 30)
            break
    for p in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if Path(p).exists():
            sans = ImageFont.truetype(p, 22)
            break
    pad, head, gap = 44, 40, 8
    w = ims[0].width
    tile = ims[0].height  # sheets are one row of square tiles
    n = w // tile
    out = Image.new("RGB", (w + pad, head + sum(i.height for i in ims) + gap * (len(ims) - 1)), "white")
    d = ImageDraw.Draw(out)
    half = n // 2 * tile
    d.text((pad + half // 2, head // 2), "Flagged: valid photos, lowest s*", fill=(30, 130, 50), font=sans, anchor="mm")
    d.text((pad + half + half // 2, head // 2), "Passed: invalid photos, highest s*", fill=(190, 30, 30), font=sans, anchor="mm")
    y = head
    letter = iter("abcdefghijkl")
    for im, (_, lab) in zip(ims, sheets):
        out.paste(im, (pad, y))
        txt = Image.new("RGB", (im.height, pad), "white")
        ImageDraw.Draw(txt).text((im.height // 2, pad // 2), lab, fill="black", font=serif, anchor="mm")
        out.paste(txt.rotate(90, expand=True), (0, y))
        for k in range(n):
            x0 = pad + k * tile + 4
            d.rectangle((x0, y + 2, x0 + 38, y + 30), fill="white")
            d.text((x0 + 19, y + 16), f"({next(letter)})", fill="black", font=sans, anchor="mm")
        y += im.height + gap
    d.line((pad + half, 4, pad + half, out.height - 4), fill=(150, 150, 150), width=2)
    out.save(FIGS / "fig_errors.jpg", quality=90)


def fig_examples() -> None:
    import statistics

    from PIL import Image, ImageDraw, ImageFont
    from ultralytics import YOLO

    weights = {"pothole": "pothole_road_damage_model.pt", "litter": "garbage_litter_model.pt",
               "graffiti": "graffiti_model.pt"}
    tiles = []
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 34)
    H = 470
    record = {}
    for cat, tag in DEPLOYED.items():
        scores = json.loads((AI / "results" / "scores" / f"{tag}.json").read_text())
        tau = json.loads((AI / "results" / "complaints" / f"{tag}.json").read_text())["tau"]
        passing = sorted([r for r in scores["sets"]["test"] if r["positive"] and r["max_conf"] >= tau],
                         key=lambda r: (r["max_conf"], r["file"]))
        med = statistics.median_low([r["max_conf"] for r in passing])
        pick = next(r for r in passing if r["max_conf"] == med)
        res = YOLO(str(AI / "weights" / weights[cat])).predict(str(AI / pick["file"]), conf=tau, imgsz=640,
                                                               device="cpu", verbose=False)[0]
        im = Image.open(AI / pick["file"]).convert("RGB")
        over = Image.new("RGBA", im.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(over)
        lw = max(4, im.size[0] // 160)
        if res.masks is not None:
            for poly in res.masks.xy:
                if len(poly) > 2:
                    d.polygon([tuple(p) for p in poly], fill=(178, 58, 72, 110))
        for box, conf in zip(res.boxes.xyxy.tolist(), res.boxes.conf.tolist()):
            d.rectangle(box, outline=(201, 139, 18, 255), width=lw)
            d.text((box[0] + lw, box[1] + lw), f"{conf:.2f}", fill=(201, 139, 18, 255),
                   font=ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", max(28, im.size[0] // 22)))
        im = Image.alpha_composite(im.convert("RGBA"), over).convert("RGB")
        im = im.resize((round(im.width * H / im.height), H))
        tiles.append(im)
        record[cat] = {"file": pick["file"], "s_star": pick["max_conf"], "tau": tau}
    old = Image.open(OLD_FIG10).convert("RGB")
    # Screens (e)-(g) of the submitted Fig. 10. The submitted research-profile screen is
    # left out: its wording ("anonymised") predates the revision.
    left = round(old.width * 0.6175)
    screens = old.crop((left, 0, left + round((old.width - left) * 0.75), round(old.height * 0.86)))
    screens = screens.resize((round(screens.width * H / screens.height), H))
    gap = 14
    width = sum(t.width for t in tiles) + screens.width + gap * len(tiles)
    sheet = Image.new("RGB", (width, H + 60), "white")
    x = 0
    labels = [f"({chr(97 + i)}) {TITLE[c]} {record[c]['s_star']:.2f}" for i, c in enumerate(DEPLOYED)]
    draw = ImageDraw.Draw(sheet)
    for t, lab in zip(tiles, labels):
        sheet.paste(t, (x, 0))
        draw.text((x + t.width // 2, H + 30), lab, fill="black", font=font, anchor="mm")
        x += t.width + gap
    sheet.paste(screens, (x, 0))
    sw = screens.width / 3
    for i, lab in enumerate(("Report", "Registry", "Triage")):
        draw.text((x + sw * (i + 0.5), H + 30), f"({chr(100 + i)}) {lab}", fill="black", font=font, anchor="mm")
    sheet.save(FIGS / "fig10.jpg", quality=92)
    (GEN / "fig10_sources.json").write_text(json.dumps(record, indent=1))


def fig_graphical_abstract() -> None:
    """Graphical abstract of the revision: the closed complaint loop with AI-assisted photo triage,
    and the complaint-level screening results at tau_k.

    Built from fig10.jpg (run with --examples first), the complaint result files and the
    geography numbers in latex/generated/numbers.tex (run build_paper_data.py first).
    """
    import re

    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
    from PIL import Image

    FONT = "DejaVu Sans"
    sheet = Image.open(FIGS / "fig10.jpg").convert("RGB")
    H = 470  # panel height used by fig_examples
    src = json.loads((GEN / "fig10_sources.json").read_text())
    widths = []
    for cat in DEPLOYED:
        im = Image.open(AI / src[cat]["file"])
        widths.append(round(im.width * H / im.height))
    dets, x = {}, 0
    for cat, w in zip(DEPLOYED, widths):
        dets[cat] = sheet.crop((x, 0, x + w, H))
        x += w + 14
    x0 = sum(widths) + 14 * 3
    sw = (sheet.width - x0) / 3
    report, registry, triage = (sheet.crop((round(x0 + i * sw), 0, round(x0 + (i + 1) * sw), H)) for i in range(3))

    fig = plt.figure(figsize=(6.6, 2.95), dpi=200)
    fig.text(0.015, 0.93, "UrbanFix: a closed-loop civic complaint platform with AI-assisted photo triage",
             fontsize=9.5, family=FONT, weight="bold", color=INK)

    def image(im, x, y, h):
        w = h * im.width / im.height * 2.95 / 6.6
        ax = fig.add_axes([x, y, w, h])
        ax.imshow(im)
        ax.set_axis_off()
        return w

    def arrow(x1, x2, y=0.55):
        fig.add_artist(FancyArrowPatch((x1, y), (x2, y), transform=fig.transFigure, arrowstyle="-|>",
                                       mutation_scale=7, lw=0.8, color=INK))

    def label(x, title, sub, col=INK):
        fig.text(x, 0.29, title, ha="center", fontsize=6.6, family=FONT, weight="bold", color=col)
        fig.text(x, 0.245, sub, ha="center", va="top", fontsize=5.6, family=FONT, color="#333333", linespacing=1.15)

    top, h = 0.35, 0.45
    x, gap, centres = 0.015, 0.026, []
    w = image(report, x, top, h)
    label(x + w / 2, "1 Report", "no account,\nemail code")
    centres.append(x + w / 2)
    arrow(x + w + 0.003, x + w + gap - 0.003)
    x += w + gap
    # AI screening: the three deployed models, stacked
    hh = (h - 0.02) / 3
    ws = [hh * im.width / im.height * 2.95 / 6.6 for im in dets.values()]
    wmax = max(ws)
    for k, (cat, im) in enumerate(dets.items()):
        image(im, x + (wmax - ws[k]) / 2, top + h - (k + 1) * hh - k * 0.01, hh)
    fig.add_artist(FancyBboxPatch((x - 0.004, top - 0.01), wmax + 0.008, h + 0.02, transform=fig.transFigure,
                                  boxstyle="round,pad=0,rounding_size=0.008", fill=False, ec="#13747D", lw=0.8))
    label(x + wmax / 2, "2 AI screening", "YOLOv8n per\ncategory; if\n$s^*<\\tau_k$: flag,\nnever reject",
          "#13747D")
    arrow(x + wmax + 0.006, x + wmax + gap - 0.003)
    x += wmax + gap
    w = image(triage, x, top, h)
    label(x + w / 2, "3 Triage", "supervisor\ndecides;\ntraceable\nurgency")
    arrow(x + w + 0.003, x + w + gap - 0.003)
    x += w + gap
    bw = 0.085
    fig.add_artist(FancyBboxPatch((x, top + 0.07), bw, h - 0.14, transform=fig.transFigure,
                                  boxstyle="round,pad=0,rounding_size=0.01", fc="#F3EBDD", ec=GOLD, lw=0.8))
    fig.text(x + bw / 2, top + h / 2, "ward-level\nassignment\n\nrepair with\nphoto proof\n\nreceipt on\nclosure",
             ha="center", va="center", fontsize=5.6, family=FONT, color="#333333", linespacing=1.1)
    label(x + bw / 2, "4 Repair", "workflow\nenforced on\nthe server")
    arrow(x + bw + 0.003, x + bw + gap - 0.003)
    x += bw + gap
    w = image(registry, x, top, h)
    label(x + w / 2, "5 Publish", "registry\nwithout filer\nidentity")
    centres.append(x + w / 2)
    xr = x + w
    # loop back: the citizen follows the same record from filing to closure
    yl = top + h + 0.035
    fig.add_artist(FancyArrowPatch((centres[1], top + h + 0.005), (centres[1], yl), transform=fig.transFigure,
                                   arrowstyle="-", lw=0.7, color=GREY, ls="--"))
    fig.add_artist(FancyArrowPatch((centres[1], yl), (centres[0], yl), transform=fig.transFigure,
                                   arrowstyle="-", lw=0.7, color=GREY, ls="--"))
    fig.add_artist(FancyArrowPatch((centres[0], yl), (centres[0], top + h + 0.005), transform=fig.transFigure,
                                   arrowstyle="-|>", mutation_scale=6, lw=0.7, color=GREY))
    fig.text((centres[0] + centres[1]) / 2, yl + 0.012, "closed loop: the citizen tracks the same record to closure",
             ha="center", fontsize=5.8, family=FONT, color=GREY, style="italic", backgroundcolor="white")

    # Results: complaint-level screening at tau_k, from the complaint result files
    ax = fig.add_axes([xr + 0.085, 0.33, 0.975 - xr - 0.085, 0.44])
    cats = list(DEPLOYED)
    rows = [json.loads((AI / "results" / "complaints" / f"{DEPLOYED[c]}.json").read_text()) for c in cats]
    series = [("valid_false_flag", "valid complaints flagged", "#13747D"),
              ("unrelated_false_pass", "unrelated complaints passed", RED)]
    bh = 0.36
    for j, (key, lab, col) in enumerate(series):
        ys = [len(cats) - 1 - i + (0.2 if j == 0 else -0.2) for i in range(len(cats))]
        v = [100 * r["test"][key]["rate"] for r in rows]
        lo = [vi - 100 * r["test"][key]["ci95"][0] for vi, r in zip(v, rows)]
        hi = [100 * r["test"][key]["ci95"][1] - vi for vi, r in zip(v, rows)]
        ax.barh(ys, v, xerr=[lo, hi], height=bh, color=col, label=lab, error_kw={"lw": 0.5, "capsize": 1.5})
        for yi, vi, hii in zip(ys, v, hi):
            ax.text(vi + hii + 1.5, yi, f"{vi:.1f} %", va="center", fontsize=5.6, family=FONT)
    ax.set_yticks(range(len(cats))[::-1], [f"{TITLE[c]}\n$\\tau$ = {r['tau']}" for c, r in zip(cats, rows)],
                  fontsize=6, family=FONT)
    ax.set_xlim(0, 60)
    ax.tick_params(axis="x", labelsize=5.5, length=2)
    ax.set_xlabel("% of synthetic complaints (95 % CI)", fontsize=5.6, family=FONT)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.legend(prop={"family": FONT, "size": 5.4}, frameon=False, loc="lower right", bbox_to_anchor=(1.0, 1.0),
              handlelength=1, borderaxespad=0.2)
    fig.text(xr + 0.035, 0.885, "Screening at $\\tau_k$, test photos", fontsize=7, family=FONT, weight="bold", color=INK)
    nums = dict(re.findall(r"\\newcommand\{\\(\w+)\}\{([^}]*)\}", (GEN / "numbers.tex").read_text()))
    fig.text(xr + 0.035, 0.14, f"Indian road photos added to training: valid Indian pothole complaints flagged "
             f"{nums['nGeoIndiaFlagNo']} % \u2192 {nums['nGeoIndiaFlagWith']} %", fontsize=5.6, family=FONT,
             color="#333333", wrap=True)
    fig.text(0.015, 0.03, "Research data: pseudonymised, quarter-level, classes smaller than five withheld.   "
             "Open source: code, weights, splits and results in release v1.0.1.",
             fontsize=6, family=FONT, color="#333333")
    out = LATEX.parent / "graphical_abstract"
    out.mkdir(exist_ok=True)
    fig.savefig(out / "gagraphic.png", dpi=200)
    fig.savefig(out / "gagraphic.jpg", dpi=100, pil_kwargs={"quality": 92})
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--examples", action="store_true", help="also redraw fig10 (needs datasets and weights)")
    args = ap.parse_args()
    fig_tau()
    fig_geo()
    fig_curves()
    fig_errors()
    fig_scores()
    if args.examples:
        fig_examples()
    if (GEN / "fig10_sources.json").exists():
        fig_graphical_abstract()
    print("figures written to", FIGS)


if __name__ == "__main__":
    main()
