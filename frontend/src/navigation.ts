// Where the visitor has been, so that "Înapoi" returns there and finds the page
// as it was left. Everything is kept in the browser's own history entries: the
// browser's back button behaves the same, and a reload loses nothing.

import { useCallback, useLayoutEffect, useState, type RefObject } from 'react'

type Entry = {
  // unique for each visit of a page
  id: string
  // pages of this site visited before this one in the tab
  depth: number
  // what the page was showing, by name (see useKept)
  kept: Record<string, unknown>
}

function read(): Entry | null {
  const state = window.history.state as Partial<Entry> | null
  return state?.id !== undefined && state.depth !== undefined ? (state as Entry) : null
}

function write(entry: Entry) {
  window.history.replaceState(entry, '')
  current = entry
  currentHash = window.location.hash
}

function newEntry(depth: number): Entry {
  return { id: `${Date.now()}-${Math.random()}`, depth, kept: {} }
}

let current: Entry = read() ?? newEntry(0)
let currentHash = window.location.hash
write(current)

// Fires for links, the back and forward buttons and typed addresses, before the
// `hashchange` that renders the new page.
window.addEventListener('popstate', () => {
  const visited = read()
  if (visited) write(visited)
  // a link to the page already open: the browser clears its entry, keep it
  else if (window.location.hash === currentHash) write(current)
  else write(newEntry(current.depth + 1))
})

// Goes to the previous page of this site; false if there is none, e.g. when the
// page was opened from a link in a message.
export function goBack(): boolean {
  if (current.depth === 0) return false
  window.history.back()
  return true
}

// useState whose value is still there when the visitor comes back to the page.
export function useKept<T>(name: string, initial: T): [T, (value: T) => void] {
  const [value, setValue] = useState<T>(() => (name in current.kept ? (current.kept[name] as T) : initial))
  const set = useCallback(
    (next: T) => {
      setValue(next)
      write({ ...current, kept: { ...current.kept, [name]: next } })
    },
    [name],
  )
  return [value, set]
}

// --- scroll position ---

const positions = new Map<string, number>()

// Called when `main` shows another page: a new one starts at the top, one
// visited before returns to where it was. Its data may still be loading, so it
// waits (a few seconds at most) for the page to be tall enough. Returns the
// clean-up function.
function followScroll(main: HTMLElement): () => void {
  const id = current.id
  const target = positions.get(id) ?? 0
  let restoring = target > 0
  const observer = new ResizeObserver(restore)

  function stop() {
    restoring = false
    observer.disconnect()
  }
  function restore() {
    main.scrollTo(0, target)
    if (main.scrollTop >= target - 1) stop()
  }
  function onScroll() {
    if (!restoring && current.id === id) positions.set(id, main.scrollTop)
  }

  main.scrollTo(0, target)
  if (restoring) {
    for (const child of main.children) observer.observe(child)
    restore()
  }
  const timer = setTimeout(stop, 5000)
  main.addEventListener('scroll', onScroll)
  // the visitor scrolls first: leave the page to them
  for (const event of ['wheel', 'touchstart', 'keydown'] as const) main.addEventListener(event, stop, { passive: true })
  return () => {
    stop()
    clearTimeout(timer)
    main.removeEventListener('scroll', onScroll)
    for (const event of ['wheel', 'touchstart', 'keydown'] as const) main.removeEventListener(event, stop)
  }
}

export function useKeptScroll(main: RefObject<HTMLElement | null>, hash: string) {
  useLayoutEffect(() => (main.current ? followScroll(main.current) : undefined), [main, hash])
}
