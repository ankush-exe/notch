"""Small terminal-cell calligraphy intro for 栞.

The stroke centerlines are an original, normalized drawing following the
Japanese ten-stroke order for 栞 (upper 幵 component, then 木). Braille cells
provide a 2x4 dot canvas without requiring a graphics dependency.
"""

from __future__ import annotations

import math

from textual.widgets import Static


# Coordinates use a 1000 x 1000 square. Each tuple is one pen stroke.
STROKES: tuple[tuple[tuple[int, int], ...], ...] = (
    ((245, 105), (755, 105)),
    ((300, 225), (700, 225)),
    ((365, 205), (365, 470)),
    ((230, 365), (770, 365)),
    ((635, 205), (635, 470)),
    ((205, 490), (795, 490)),
    ((180, 635), (820, 635)),
    ((500, 600), (500, 900)),
    ((485, 690), (270, 870)),
    ((515, 690), (730, 870)),
)

_BRAILLE_DOTS = {
    (0, 0): 0, (0, 1): 1, (0, 2): 2, (1, 0): 3,
    (1, 1): 4, (1, 2): 5, (0, 3): 6, (1, 3): 7,
}


def _stroke_points(stroke, fraction: float):
    lengths = [math.dist(a, b) for a, b in zip(stroke, stroke[1:])]
    total = sum(lengths)
    remain = total * fraction
    points = [stroke[0]]
    for (x1, y1), (x2, y2), length in zip(stroke, stroke[1:], lengths):
        if remain >= length:
            points.append((x2, y2))
            remain -= length
            continue
        ratio = remain / length if length else 0
        points.append((round(x1 + (x2 - x1) * ratio), round(y1 + (y2 - y1) * ratio)))
        break
    return points


def braille_frame(progress: float, width: int = 20, height: int = 10) -> str:
    """Draw the first ``progress`` sub-strokes as smoothly sampled Braille."""
    cols, rows = width * 2, height * 4
    dots: set[tuple[int, int]] = set()
    cursor: tuple[int, int] | None = None
    for index, stroke in enumerate(STROKES):
        portion = max(0.0, min(1.0, progress - index))
        if portion <= 0:
            break
        # A smoothstep easing gives the brush a gentler start and finish.
        portion = portion * portion * (3 - 2 * portion)
        points = _stroke_points(stroke, portion)
        for a, b in zip(points, points[1:]):
            steps = max(1, int(math.dist(a, b) / 12))
            for step in range(steps + 1):
                ratio = step / steps
                x = round((a[0] + (b[0] - a[0]) * ratio) / 1000 * (cols - 1))
                y = round((a[1] + (b[1] - a[1]) * ratio) / 1000 * (rows - 1))
                dots.add((x, y))
                if index == int(progress) and portion < 1:
                    cursor = (x, y)
    lines = []
    for cell_y in range(height):
        line = []
        for cell_x in range(width):
            mask = 0
            for dx in range(2):
                for dy in range(4):
                    if (cell_x * 2 + dx, cell_y * 4 + dy) in dots:
                        mask |= 1 << _BRAILLE_DOTS[(dx, dy)]
            if cursor and cursor[0] // 2 == cell_x and cursor[1] // 4 == cell_y:
                line.append("◦")  # brush nib following the active stroke
            else:
                line.append(chr(0x2800 + mask))
        lines.append("".join(line).rstrip())
    return "\n".join(lines)


class CalligraphyIntro(Static):
    """Animated title card; parent app owns the timer and dismissal."""

    def render_frame(self, progress: float, phase: str) -> None:
        self.update(intro_text(progress, phase))


def intro_text(progress: float, phase: str) -> str:
    """Return the visible, staged content for one animation frame."""
    canvas = braille_frame(len(STROKES) if phase != "write" else progress)
    lines = ["", canvas]
    if phase in {"name", "tagline", "credit"}:
        lines.extend(["", "SHIORI"])
    if phase in {"tagline", "credit"}:
        lines.extend(["Your thoughts. Never lost."])
    if phase == "credit":
        lines.extend(["", "An open-source project by Ankush Thakur"])
    lines.extend(["", "Space to skip"])
    return "\n".join(lines)
