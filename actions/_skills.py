"""
Learned skills for computer_agent: skills/<name>/skill.json plus a small picture of every button it clicked.

A skill is saved only after a task was checked as done. It replays without asking the AI where to click: the saved
button picture is searched on screen, so a moved window still works. Delete a folder to forget that skill.
"""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from core.common_utils import project_root

SKILLS_DIR = Path(project_root()) / "skills"
CROP_W, CROP_H = 96, 48
CLICKS = ("click", "double_click", "right_click")
MATCH = 0.92


def slug(task: str) -> str:
    return re.sub(r"[^\w]+", "_", task.lower()).strip("_")[:60] or "skill"


def load_all() -> dict[str, dict]:
    found = {}
    for path in sorted(SKILLS_DIR.glob("*/skill.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("task") and isinstance(data.get("steps"), list):
                found[path.parent.name] = data
        except (OSError, ValueError):
            continue
    return found


def forget(name: str) -> bool:
    folder = SKILLS_DIR / slug(name)
    if not (folder / "skill.json").is_file():
        return False
    shutil.rmtree(folder)
    return True


def snapshot(screen, x: int, y: int):
    """(picture around the point, where the point sits inside it)."""
    left = min(max(x - CROP_W // 2, 0), screen.width - CROP_W)
    top = min(max(y - CROP_H // 2, 0), screen.height - CROP_H)
    return screen.crop((left, top, left + CROP_W, top + CROP_H)).convert("L"), [x - left, y - top]


def save(task: str, steps: list[tuple[dict, object]]) -> str:
    """steps: (action, picture or None). Returns the skill name."""
    name = slug(task)
    folder = SKILLS_DIR / name
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    out = []
    for i, (act, picture) in enumerate(steps):
        act = dict(act)
        if picture is not None:
            act["image"] = f"{i}.png"
            picture.save(folder / act["image"])
        out.append(act)
    data = {"task": task, "saved": time.strftime("%Y-%m-%d %H:%M"), "steps": out}
    (folder / "skill.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return name


def locate(screen, name: str, step: dict, width: int, height: int):
    """Where to click now, as screen pixels, or None if the button cannot be identified with confidence."""
    try:
        import cv2
        import numpy as np
        from PIL import Image

        template = np.array(Image.open(SKILLS_DIR / name / step["image"]).convert("L"))
        if template.std() < 8:                         # a plain area matches everywhere
            return None
        result = cv2.matchTemplate(np.array(screen.convert("L")), template, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(result >= MATCH)
        if not len(xs):
            return None
        dx, dy = step["offset"]
        ox, oy = step["x"] / 1000 * width, step["y"] / 1000 * height
        points = [(int(x) + dx, int(y) + dy) for x, y in zip(xs, ys)]
        best = min(points, key=lambda p: (p[0] - ox) ** 2 + (p[1] - oy) ** 2)
        spread = any(abs(p[0] - best[0]) > 10 or abs(p[1] - best[1]) > 10 for p in points)
        moved = abs(best[0] - ox) > 60 or abs(best[1] - oy) > 60
        return None if spread and moved else best       # several lookalikes and none where it used to be
    except Exception as e:
        print(f"[Skills] cannot match: {e}")
        return None
