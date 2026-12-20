export interface TNode {
  id: string
  label: string
  sub?: string
  children: TNode[]
  flags?: string[]
}

export interface Placed {
  node: TNode
  x: number
  y: number
  parent?: Placed
}

// Simple tidy layout: leaves get consecutive x; a parent sits over its children.
export function layoutTree(root: TNode): { placed: Placed[]; width: number; depth: number } {
  const placed: Placed[] = []
  let next = 0
  let depth = 0
  const walk = (n: TNode, d: number, parent?: Placed): Placed => {
    depth = Math.max(depth, d)
    const me: Placed = { node: n, x: 0, y: d, parent }
    placed.push(me)
    if (!n.children.length) {
      me.x = next++
    } else {
      const kids = n.children.map((c) => walk(c, d + 1, me))
      me.x = (kids[0].x + kids[kids.length - 1].x) / 2
    }
    return me
  }
  walk(root, 0)
  return { placed, width: Math.max(1, next), depth }
}
