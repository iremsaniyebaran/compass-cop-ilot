// Look of the whole app (feature 22): 'classic' = the dark crisis-room theme (default, unchanged), 'elia' = light,
// Elia colours (option D). Kept in localStorage; ?theme=elia or ?theme=classic in any URL sets it.
export type Theme = 'classic' | 'elia'
const KEY = 'copilot.theme'

export function readTheme(): Theme {
  const asked = new URLSearchParams(location.search).get('theme')
  if (asked === 'elia' || asked === 'classic') localStorage.setItem(KEY, asked)
  return localStorage.getItem(KEY) === 'elia' ? 'elia' : 'classic'
}

export function applyTheme(): Theme {
  const t = readTheme()
  document.documentElement.dataset.theme = t
  return t
}

/** Switch and reload: the map picks its basemap when it starts. */
export function toggleTheme(): void {
  localStorage.setItem(KEY, readTheme() === 'elia' ? 'classic' : 'elia')
  const url = new URL(location.href)
  url.searchParams.delete('theme')
  location.replace(url.toString())
}
