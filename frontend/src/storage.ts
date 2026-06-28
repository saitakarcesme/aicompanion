export function readStorage(key: string, fallback = ''): string {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return fallback
    return window.localStorage.getItem(key) ?? fallback
  } catch {
    return fallback
  }
}

export function writeStorage(key: string, value: string): void {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return
    window.localStorage.setItem(key, value)
  } catch {
    // Storage can be blocked in some browser/privacy contexts. AURA should still boot.
  }
}

export function removeStorage(key: string): void {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return
    window.localStorage.removeItem(key)
  } catch {
    // Ignore blocked storage; runtime defaults remain usable.
  }
}
