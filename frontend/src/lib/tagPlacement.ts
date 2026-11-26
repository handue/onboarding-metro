export type Rect = { x: number; y: number; w: number; h: number }
export type TagSpot = 'above' | 'below' | 'left' | 'right'

/** Returns the bounding rect of the tag placed at the given spot relative to the label rect. */
export function tagRect(label: Rect, tag: { w: number; h: number }, spot: TagSpot, gap = 4): Rect {
  switch (spot) {
    case 'above':
      return {
        x: label.x + label.w / 2 - tag.w / 2,
        y: label.y - gap - tag.h,
        w: tag.w,
        h: tag.h,
      }
    case 'below':
      return {
        x: label.x + label.w / 2 - tag.w / 2,
        y: label.y + label.h + gap,
        w: tag.w,
        h: tag.h,
      }
    case 'left':
      return {
        x: label.x - (gap + 2) - tag.w,
        y: label.y + label.h / 2 - tag.h / 2,
        w: tag.w,
        h: tag.h,
      }
    case 'right':
      return {
        x: label.x + label.w + (gap + 2),
        y: label.y + label.h / 2 - tag.h / 2,
        w: tag.w,
        h: tag.h,
      }
  }
}

/** Returns true if two rects overlap (touching edges is not overlap). */
function overlaps(a: Rect, b: Rect): boolean {
  return a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y
}

/** Returns true if rect a is fully inside rect b. */
function insideBounds(a: Rect, b: Rect): boolean {
  return a.x >= b.x && a.y >= b.y && a.x + a.w <= b.x + b.w && a.y + a.h <= b.y + b.h
}

/** Returns the total overlap area between rect a and an array of obstacle rects. */
function totalOverlap(a: Rect, obstacles: Rect[]): number {
  let total = 0
  for (const ob of obstacles) {
    if (!overlaps(a, ob)) continue
    const ix = Math.min(a.x + a.w, ob.x + ob.w) - Math.max(a.x, ob.x)
    const iy = Math.min(a.y + a.h, ob.y + ob.h) - Math.max(a.y, ob.y)
    total += Math.max(0, ix) * Math.max(0, iy)
  }
  return total
}

/**
 * Picks the best spot for the tag from the given preference list.
 * Returns the first spot that is inside bounds and overlaps no obstacle.
 * If none is free, returns the spot with the smallest total overlap area
 * (ties broken by earlier position in prefer).
 */
export function pickTagSpot(
  label: Rect,
  tag: { w: number; h: number },
  obstacles: Rect[],
  bounds: Rect,
  prefer: TagSpot[],
): TagSpot {
  let bestSpot = prefer[0]
  let bestOverlap = Infinity

  for (const spot of prefer) {
    const r = tagRect(label, tag, spot)
    if (!insideBounds(r, bounds)) continue
    const ov = totalOverlap(r, obstacles)
    if (ov === 0) return spot
    if (ov < bestOverlap) {
      bestOverlap = ov
      bestSpot = spot
    }
  }

  // If no spot was inside bounds, compare all spots by overlap (ignoring bounds constraint)
  if (bestOverlap === Infinity) {
    for (const spot of prefer) {
      const r = tagRect(label, tag, spot)
      const ov = totalOverlap(r, obstacles)
      if (ov < bestOverlap) {
        bestOverlap = ov
        bestSpot = spot
      }
    }
  }

  return bestSpot
}

/**
 * Returns the preferred tag placement order for a given station side.
 * Sides n/ne/nw prefer above first; all others prefer below first.
 */
export function preferFor(side: string): TagSpot[] {
  if (side === 'n' || side === 'ne' || side === 'nw') {
    return ['above', 'right', 'left', 'below']
  }
  return ['below', 'right', 'left', 'above']
}
