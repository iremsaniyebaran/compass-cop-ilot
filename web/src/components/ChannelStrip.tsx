// Channel strip (uiSystem.md -> Kanal şeridi): dot + name per channel; down: red and "Teams down N min".
import { channelName } from '../api/format.ts'
import type { ChannelHealth } from '../api/types.ts'
import StatusDot from './StatusDot.tsx'

const COLOR = { online: 'green', late: 'amber', down: 'red' } as const

type Props = { channels: Record<string, ChannelHealth>; downMinutes?: Record<string, number> }

export default function ChannelStrip({ channels, downMinutes = {} }: Props) {
  return (
    <div className="channels" aria-label="Channel health">
      {Object.entries(channels).map(([name, health]) => (
        <span key={name} className={health === 'down' ? 'down' : undefined} title={`${channelName(name)}: ${health}`}>
          <StatusDot
            color={COLOR[health]}
            label={
              health === 'down'
                ? `${channelName(name)} down${downMinutes[name] ? ` ${downMinutes[name]} min` : ''}`
                : health === 'late'
                  ? `${channelName(name)} late`
                  : channelName(name)
            }
          />
        </span>
      ))}
    </div>
  )
}
