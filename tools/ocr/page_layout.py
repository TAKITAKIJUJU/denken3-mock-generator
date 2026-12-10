"""Image-based first-pass layout proposals for scanned engineering pages."""

import cv2
import numpy as np


def ink_mask(gray):
    block = max(21, (min(gray.shape) // 24) | 1)
    return cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                 cv2.THRESH_BINARY_INV, block, 17)


def character_scale(ink):
    _, _, stats, _ = cv2.connectedComponentsWithStats(ink)
    height, width = ink.shape
    glyphs = [h for _, _, w, h, area in stats[1:]
              if height*.004 < h < height*.024 and 2 <= w <= width*.035 and 9 < area < 1600]
    return int(np.clip(np.median(glyphs) if glyphs else height / 100, 6, 42))


def column_layout(ink, scale):
    """Estimate a sustained central gutter with text on both sides."""
    h, w = ink.shape
    core = ink[h//9:9*h//10, w//14:13*w//14].copy()
    # Remove tall thin separators; retain body text and short strokes.
    rules = cv2.morphologyEx(core, cv2.MORPH_OPEN, np.ones((scale * 10, 1), np.uint8))
    core[rules > 0] = 0
    row_load = (core > 0).sum(axis=1)
    active = (row_load >= scale * 3) & (row_load < core.shape[1] * .55)
    if active.sum() < scale * 6:
        return None
    central = (int(w*.44) - w//14, int(w*.56) - w//14)
    histogram = (core[active] > 0).mean(axis=0)
    gutter_width = max(5, scale // 2)
    scores = np.convolve(histogram, np.ones(gutter_width) / gutter_width, mode="same")
    split = central[0] + int(np.argmin(scores[slice(*central)]))
    left = (core[:, :split-gutter_width] > 0).sum(axis=1) > scale
    right = (core[:, split+gutter_width:] > 0).sum(axis=1) > scale
    simultaneous = active & left & right
    coverage = (np.flatnonzero(simultaneous)[-1] - np.flatnonzero(simultaneous)[0]
                if simultaneous.any() else 0)
    if scores[split] <= .032 and simultaneous.sum() >= scale*8 and coverage >= h*.34:
        return split + w//14
    return None


def figure_candidates(ink, scale, split=None):
    """Group long strokes at multiple angles, returning boxes without classifying them."""
    h, w = ink.shape
    edges = cv2.Canny(ink, 45, 150)
    edges[:, :w//23] = edges[:, -w//23:] = 0
    lines = cv2.HoughLinesP(edges, 1, np.pi/180, threshold=max(18, scale*2),
                            minLineLength=max(22, int(scale*2.7)), maxLineGap=max(4, scale//2))
    if lines is None:
        return []
    strokes = np.zeros_like(ink)
    sloped = np.zeros_like(ink)
    # Locate ruled title/metadata bands near the beginning of a page.
    top_rules = sorted((int(y1)+int(y2))//2 for x1, y1, x2, y2 in lines[:, 0, :]
                       if abs(x2-x1) > w*.45 and abs(y2-y1) < scale
                       and (y1+y2)/2 < h*.24)
    header_end = 0
    if top_rules and top_rules[0] < h*.15:
        neighbors = [y for y in top_rules if y - top_rules[0] < h*.18]
        if neighbors[-1] - neighbors[0] > 2*scale:
            header_end = min(h//4, neighbors[-1]+scale)
    for x1, y1, x2, y2 in lines[:, 0, :]:
        dx, dy = abs(x2-x1), abs(y2-y1)
        if max(y1, y2) < header_end or min(y1, y2) < h*.04:
            continue
        if dx < scale and (dy > h*.52 or min(x1, x2) < w*.08 or
                           max(x1, x2) > w*.92 or (split is not None and abs(x1-split) < scale)):
            continue
        if dy < scale and max(y1, y2) > h*.94:
            continue
        a, b = (int(x1), int(y1)), (int(x2), int(y2))
        cv2.line(strokes, a, b, 255, 2)
        if dy >= scale*2.5:
            cv2.line(sloped, a, b, 255, 2)
    kernel = np.ones((max(5, int(scale*1.6)|1), max(5, int(scale*2.8)|1)), np.uint8)
    bounds = (0, w) if split is None else (0, split, w)
    boxes = []
    for left, right in zip(bounds, bounds[1:]):
        grouped = cv2.dilate(strokes[:, left:right], kernel)
        _, _, stats, _ = cv2.connectedComponentsWithStats(grouped)
        for x, y, bw, bh, _ in stats[1:]:
            x += left
            if bw < max(45, scale*5) or bh < max(35, scale*4) or bh > h*.65:
                continue
            if np.count_nonzero(sloped[y:y+bh, x:x+bw]) < scale*5:
                continue
            # Dense ruled material at the page top is usually a heading or metadata
            # table. Sparse figure-only continuations should still reach review.
            if y < h*.13 and bw > w*.30 and np.count_nonzero(ink[y:y+bh, x:x+bw]) > bw*bh*.095:
                continue
            boxes.append([int(x), int(y), int(x+bw), int(y+bh)])
    return sorted(boxes, key=lambda b: (b[1], b[0]))


def propose(gray):
    ink = ink_mask(gray)
    scale = character_scale(ink)
    split = column_layout(ink, scale)
    return {"columns": 1 if split is None else 2, "gutter_x": split, "glyph_height": scale,
            "figure_candidates": figure_candidates(ink, scale, split)}
