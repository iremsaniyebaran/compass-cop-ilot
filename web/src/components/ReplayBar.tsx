// Replay bar (productContext.md -> Ortak üst çubuk): play/pause, speed 1× 10× 60× 300×, time slider, Live input.
import { hhmm } from '../api/format.ts'

const SPEEDS = [1, 10, 60, 300] as const
export type Speed = (typeof SPEEDS)[number]

type Props = {
  start: string
  end: string
  at: string
  playing: boolean
  speed: Speed
  onPlay: (playing: boolean) => void
  onSpeed: (speed: Speed) => void
  onSeek: (iso: string) => void
  liveEnabled: boolean
  onLive: () => void
}

export default function ReplayBar({ start, end, at, playing, speed, onPlay, onSpeed, onSeek, liveEnabled, onLive }: Props) {
  const s = new Date(start).getTime()
  const e = new Date(end).getTime()
  const minutes = Math.round((e - s) / 60000)
  const pos = Math.round((new Date(at).getTime() - s) / 60000)
  return (
    <footer className="replay wall-replay">
      <button type="button" className="btn" onClick={() => onPlay(!playing)} aria-label={playing ? 'Pause' : 'Play'}>
        {playing ? '❚❚' : '▶'}
      </button>
      {SPEEDS.map((x) => (
        <button key={x} type="button" className="btn small speed" aria-pressed={speed === x} onClick={() => onSpeed(x)}>
          {x}×
        </button>
      ))}
      <span className="mono dim">{hhmm(start)}</span>
      <input
        type="range"
        min={0}
        max={minutes}
        value={Math.min(Math.max(pos, 0), minutes)}
        aria-label="Scenario time"
        aria-valuetext={hhmm(at)}
        onChange={(ev) => onSeek(new Date(s + Number(ev.target.value) * 60000).toISOString())}
      />
      <span className="mono dim">{hhmm(end)}</span>
      <button
        type="button"
        className="btn small"
        disabled={!liveEnabled}
        onClick={onLive}
        title={liveEnabled ? 'Type in a new message' : 'Live input needs the API (not in mock mode)'}
      >
        Live input
      </button>
    </footer>
  )
}
