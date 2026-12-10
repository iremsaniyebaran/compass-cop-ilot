// Status dot (uiSystem.md -> Bileşenler): 10 px circle in a token colour, always followed by text,
// because colour alone never carries meaning.
export type StatusColor = 'red' | 'amber' | 'green' | 'grey' | 'blue'

type Props = {
  color: StatusColor
  label: string
}

export default function StatusDot({ color, label }: Props) {
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 'var(--sp-2)' }}>
      <span
        aria-hidden="true"
        style={{
          width: 10,
          height: 10,
          borderRadius: '50%',
          background: `var(--c-${color})`,
          flex: 'none',
        }}
      />
      <span>{label}</span>
    </span>
  )
}
