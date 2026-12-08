"""Error analysis figure (A6): valid photos the model flags and unrelated photos it passes.

    python scripts/error_examples.py --tag pothole__yolov8n__s0 [--n 2]

One row of 2n tiles. Left: the n test photos that show the defect but get the
lowest confidence s* (they would be flagged at tau_k). Right: the n
wrong-category or unrelated test photos with the highest s* (they would pass at
tau_k), with the detection that made them pass drawn in red. On the flagged
photos the labelled defect (ground truth) is drawn in green. tau_k comes from
complaint_eval.py.

Only photos whose licence lets the figure be published under CC BY are
candidates: RDD2022, TACO and STORM photos (CC BY 4.0) and COCO photos under
CC BY 2.0, "no known copyright restrictions" or US Government work. COCO photos
under non-commercial, no-derivatives or share-alike licences are skipped, so the
passed photos shown are the highest-scoring reusable ones. The .json lists the
photos shown and, under "passed_skipped_licence", every skipped photo that
scored higher than the last one shown, with its COCO id and licence, so the
reader can look it up.

Output: results/figures/errors_<category>.jpg (+ .json with sources and licences)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from ultralytics import RTDETR, YOLO

from build_yolo_sets import labels_for

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
TILE = 300
# COCO licence ids (instances_val2017.json "licenses"): 4 Attribution,
# 7 No known copyright restrictions, 8 United States Government Work.
COCO_REUSABLE = {4, 7, 8}
COCO_LICENCE = {1: "CC BY-NC-SA 2.0", 2: "CC BY-NC 2.0", 3: "CC BY-NC-ND 2.0", 4: "CC BY 2.0",
                5: "CC BY-SA 2.0", 6: "CC BY-ND 2.0", 7: "no known copyright restrictions",
                8: "US Government work"}


def font(size: int):
    for name in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if Path(name).exists():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default()


def tile(path: Path, caption: str, box=None, truth=()) -> Image.Image:
    im = Image.open(path).convert("RGB")
    d = ImageDraw.Draw(im)
    lw = max(3, im.size[0] // 150)
    W, H = im.size
    for cx, cy, w, h in truth:
        d.rectangle([(cx - w / 2) * W, (cy - h / 2) * H, (cx + w / 2) * W, (cy + h / 2) * H], outline=(30, 170, 60), width=lw)
    if box is not None:
        d.rectangle(box, outline=(220, 30, 30), width=lw)
    im.thumbnail((TILE, TILE - 30))
    t = Image.new("RGB", (TILE, TILE), "white")
    t.paste(im, ((TILE - im.size[0]) // 2, 0))
    ImageDraw.Draw(t).text((6, TILE - 26), caption, fill="black", font=font(15))
    return t


def source(file: str, coco: dict) -> dict:
    """Dataset and licence of one photo, from its path."""
    if "coco_val2017" in file:
        c = coco[file]
        return {"dataset": "COCO 2017 val", "coco_id": c["coco_id"], "licence": COCO_LICENCE[c["license"]],
                "drawn": c["license"] in COCO_REUSABLE}
    name = "RDD2022" if "rdd2022" in file else "TACO" if "taco_" in file else "STORM graffiti" if "graffiti" in file else "unknown"
    return {"dataset": name, "licence": "CC BY 4.0" if name != "unknown" else "unknown", "drawn": name != "unknown"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--n", type=int, default=2, help="photos per side")
    args = ap.parse_args()
    sc = json.loads((RESULTS / "scores" / f"{args.tag}.json").read_text())
    tau = json.loads((RESULTS / "complaints" / f"{args.tag}.json").read_text())["tau"]
    run = json.loads((RESULTS / "train" / f"{args.tag}.json").read_text())
    model = (RTDETR if run["model"].startswith("rtdetr") else YOLO)(str(ROOT / run["weights"]))

    coco = {i["file"]: i for i in json.loads((ROOT / "splits" / "negatives" / "coco_val2017.json").read_text())["images"]}
    pos = [r for r in sc["sets"]["test"] if r["positive"]]
    negs = [dict(r, kind="unrelated") for r in sc["sets"]["coco"]
            if not (sc["category"] == "garbage_litter" and r.get("litter_like"))]
    for k, rows in sc["sets"].items():
        if k.startswith("other:"):
            negs += [dict(r, kind=k.split(":")[1].replace("garbage_litter", "litter")) for r in rows]
    for r in pos + negs:
        r["source"] = source(r["file"], coco)

    valid = sorted([r for r in pos if r["source"]["drawn"]], key=lambda r: r["max_conf"])[:args.n]
    ranked = sorted(negs, key=lambda r: -r["max_conf"])
    passed = [r for r in ranked if r["source"]["drawn"]][:args.n]
    skipped = [r for r in ranked if not r["source"]["drawn"] and r["max_conf"] >= passed[-1]["max_conf"]]

    split = {i["file"]: i for i in json.loads((ROOT / "splits" / f"{args.tag.split('__')[0]}.json").read_text())["splits"]["test"]}
    truth = {r["file"]: [[float(v) for v in line.split()[1:]] for line in labels_for(split[r["file"]], "detect")]
             for r in valid}
    tiles = [tile(ROOT / r["file"], f"valid, s*={r['max_conf']:.2f} < tau={tau}", truth=truth[r["file"]]) for r in valid]
    for r in passed:
        res = model.predict(str(ROOT / r["file"]), conf=0.001, imgsz=640, device="cpu", verbose=False)[0]
        box = None
        if res.boxes is not None and len(res.boxes):
            box = [round(v) for v in res.boxes.xyxy[int(res.boxes.conf.argmax())].tolist()]
        tiles.append(tile(ROOT / r["file"], f"{r['kind']}, s*={r['max_conf']:.2f} {'>=' if r['max_conf'] >= tau else '<'} tau={tau}", box))
    sheet = Image.new("RGB", (TILE * len(tiles), TILE), "white")
    for k, t in enumerate(tiles):
        sheet.paste(t, (k * TILE, 0))
    out = RESULTS / "figures" / f"errors_{sc['category']}.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=90)
    (out.with_suffix(".json")).write_text(json.dumps({
        "tag": args.tag, "tau": tau, "flagged_valid": [{"file": r["file"], "s_star": r["max_conf"], "labelled_boxes": len(truth[r["file"]]),
                           "source": r["source"]} for r in valid],
        "passed_negative": [{"file": r["file"], "kind": r["kind"], "s_star": r["max_conf"], "source": r["source"]}
                            for r in passed],
        "passed_skipped_licence": [{"file": r["file"], "kind": r["kind"], "s_star": r["max_conf"], "source": r["source"]}
                                   for r in skipped]}, indent=1))
    print("wrote", out)


if __name__ == "__main__":
    main()
