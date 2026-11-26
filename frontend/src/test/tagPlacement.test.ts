import { describe, expect, it } from 'vitest'
import { tagRect, pickTagSpot, preferFor, type Rect, type TagSpot } from '../lib/tagPlacement'

const label: Rect = { x: 100, y: 100, w: 60, h: 20 }
const tag = { w: 50, h: 18 }
const bounds: Rect = { x: 0, y: 0, w: 1000, h: 800 }

describe('tagRect', () => {
  it('above: centred horizontally, gap above top', () => {
    const r = tagRect(label, tag, 'above', 4)
    expect(r.x).toBe(label.x + label.w / 2 - tag.w / 2) // 105
    expect(r.y).toBe(label.y - 4 - tag.h) // 78
    expect(r.w).toBe(tag.w)
    expect(r.h).toBe(tag.h)
  })

  it('below: centred horizontally, gap below bottom', () => {
    const r = tagRect(label, tag, 'below', 4)
    expect(r.x).toBe(label.x + label.w / 2 - tag.w / 2) // 105
    expect(r.y).toBe(label.y + label.h + 4) // 124
    expect(r.w).toBe(tag.w)
    expect(r.h).toBe(tag.h)
  })

  it('left: centred vertically, gap+2 outside left edge', () => {
    const r = tagRect(label, tag, 'left', 4)
    expect(r.x).toBe(label.x - (4 + 2) - tag.w) // 44
    expect(r.y).toBe(label.y + label.h / 2 - tag.h / 2) // 101
    expect(r.w).toBe(tag.w)
    expect(r.h).toBe(tag.h)
  })

  it('right: centred vertically, gap+2 outside right edge', () => {
    const r = tagRect(label, tag, 'right', 4)
    expect(r.x).toBe(label.x + label.w + (4 + 2)) // 166
    expect(r.y).toBe(label.y + label.h / 2 - tag.h / 2) // 101
    expect(r.w).toBe(tag.w)
    expect(r.h).toBe(tag.h)
  })

  it('uses default gap of 4', () => {
    const withDefault = tagRect(label, tag, 'below')
    const explicit = tagRect(label, tag, 'below', 4)
    expect(withDefault).toEqual(explicit)
  })
})

describe('pickTagSpot', () => {
  it('returns the first preferred spot when all are free', () => {
    const result = pickTagSpot(label, tag, [], bounds, ['below', 'right', 'left', 'above'])
    expect(result).toBe('below')
  })

  it('skips a spot blocked by an obstacle and picks next free spot', () => {
    // Block the 'below' spot with an obstacle that overlaps it
    const belowRect = tagRect(label, tag, 'below')
    const obstacle: Rect = { x: belowRect.x, y: belowRect.y, w: belowRect.w, h: belowRect.h }
    const result = pickTagSpot(label, tag, [obstacle], bounds, ['below', 'right', 'left', 'above'])
    expect(result).toBe('right')
  })

  it('skips a spot that leaves the bounds', () => {
    // Label is near the right edge so 'right' goes out of bounds
    const edgeLabel: Rect = { x: 960, y: 100, w: 60, h: 20 }
    const result = pickTagSpot(edgeLabel, tag, [], bounds, ['right', 'left', 'below', 'above'])
    expect(result).toBe('left')
  })

  it('falls back to least-overlap spot when all are blocked', () => {
    // Build obstacles covering below (large overlap) and right (smaller overlap)
    const belowRect = tagRect(label, tag, 'below')
    const rightRect = tagRect(label, tag, 'right')
    const aboveRect = tagRect(label, tag, 'above')
    const leftRect = tagRect(label, tag, 'left')
    // Obstacle covering full below, full above, full left, only partial right
    const bigObstacle: Rect = {
      x: belowRect.x - 1,
      y: belowRect.y - 1,
      w: belowRect.w + 2,
      h: belowRect.h + 2,
    }
    const bigAbove: Rect = {
      x: aboveRect.x - 1,
      y: aboveRect.y - 1,
      w: aboveRect.w + 2,
      h: aboveRect.h + 2,
    }
    const bigLeft: Rect = {
      x: leftRect.x - 1,
      y: leftRect.y - 1,
      w: leftRect.w + 2,
      h: leftRect.h + 2,
    }
    const smallRight: Rect = { x: rightRect.x, y: rightRect.y, w: 5, h: rightRect.h }
    const result = pickTagSpot(label, tag, [bigObstacle, bigAbove, bigLeft, smallRight], bounds, [
      'below',
      'right',
      'left',
      'above',
    ])
    // 'right' has smallest overlap (only 5 * tag.h), all others have full coverage
    expect(result).toBe('right')
  })

  it('ties: returns the earlier spot in prefer', () => {
    // Block below, right, left, and above each with the same 1px overlap so all spots tie.
    // 'below' is earliest in the prefer list so it should win.
    const belowRect = tagRect(label, tag, 'below')
    const rightRect = tagRect(label, tag, 'right')
    const leftRect = tagRect(label, tag, 'left')
    const aboveRect = tagRect(label, tag, 'above')
    const obs1: Rect = { x: belowRect.x, y: belowRect.y, w: 1, h: 1 }
    const obs2: Rect = { x: rightRect.x, y: rightRect.y, w: 1, h: 1 }
    const obs3: Rect = { x: leftRect.x, y: leftRect.y, w: 1, h: 1 }
    const obs4: Rect = { x: aboveRect.x, y: aboveRect.y, w: 1, h: 1 }
    const result = pickTagSpot(label, tag, [obs1, obs2, obs3, obs4], bounds, [
      'below',
      'right',
      'left',
      'above',
    ])
    // All spots have overlap=1; 'below' is earliest in prefer
    expect(result).toBe('below')
  })
})

describe('preferFor', () => {
  it('n → above first', () => {
    expect(preferFor('n')[0]).toBe('above')
  })

  it('ne → above first', () => {
    expect(preferFor('ne')[0]).toBe('above')
  })

  it('s → below first', () => {
    expect(preferFor('s')[0]).toBe('below')
  })

  it('e → below first', () => {
    expect(preferFor('e')[0]).toBe('below')
  })

  it('nw → above first', () => {
    expect(preferFor('nw')[0]).toBe('above')
  })

  it('sw → below first', () => {
    expect(preferFor('sw')[0]).toBe('below')
  })
})
