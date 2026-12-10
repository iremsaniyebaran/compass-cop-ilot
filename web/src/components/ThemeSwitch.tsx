// One button that flips the whole app between the classic dark look and the Elia look (feature 22).
import { readTheme, toggleTheme } from '../api/theme.ts'

export default function ThemeSwitch({ className = 'btn small' }: { className?: string }) {
  const elia = readTheme() === 'elia'
  return (
    <button type="button" className={`${className} theme-switch`} onClick={toggleTheme}
      title={elia ? 'Back to the classic dark look' : 'Light look in Elia colours'}>
      {elia ? 'Classic look' : 'Elia look'}
    </button>
  )
}
