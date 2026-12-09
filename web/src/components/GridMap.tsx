// Grid map (uiSystem.md -> Harita, techContext.md -> MapLibre): no base tiles (works offline), one pin or
// line per asset, colour = status, selected asset = blue ring. Click selects the table row.
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
// Vite 8 (Rolldown): point MapLibre at its bundled worker (MapLibre docs -> Installation -> Vite)
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { useEffect, useRef } from 'react'
import type { GeoJson } from '../api/types.ts'
import StatusDot from './StatusDot.tsx'

maplibregl.setWorkerUrl(workerUrl)

type Props = {
  geo: GeoJson
  status: Record<string, string>
  selected: string | null
  onSelect: (assetId: string) => void
}

const css = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim()

function withStatus(geo: GeoJson, status: Record<string, string>): GeoJson {
  return {
    ...geo,
    features: geo.features.map((f) => ({ ...f, properties: { ...f.properties, status: status[f.properties.asset_id] ?? 'unknown' } })),
  }
}

export default function GridMap({ geo, status, selected, onSelect }: Props) {
  const box = useRef<HTMLDivElement | null>(null)
  const map = useRef<maplibregl.Map | null>(null)
  const ready = useRef(false)
  const pending = useRef<(() => void)[]>([])
  const fitTo = useRef<maplibregl.LngLatBounds | null>(null)
  const whenReady = (fn: () => void) => (ready.current ? fn() : pending.current.push(fn))
  const pick = useRef(onSelect)
  useEffect(() => {
    pick.current = onSelect
  }, [onSelect])

  useEffect(() => {
    if (!box.current) return
    const color = ['match', ['get', 'status'], 'out', css('--c-red'), 'partial', css('--c-amber'),
      'in_service', css('--c-green'), css('--c-grey')] as unknown as string
    const m = new maplibregl.Map({
      container: box.current,
      style: { version: 8, sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': css('--bg') } }] },
      attributionControl: false,
      center: [4.4, 50.8],
      zoom: 6.5,
    })
    m.on('load', () => {
      m.addSource('assets', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      const isLine = ['==', ['geometry-type'], 'LineString'] as maplibregl.FilterSpecification
      const isPoint = ['==', ['geometry-type'], 'Point'] as maplibregl.FilterSpecification
      const width = ['case', ['>=', ['coalesce', ['get', 'kv'], 0], 380], 3, ['>=', ['coalesce', ['get', 'kv'], 0], 220], 2, 1]
      m.addLayer({ id: 'sel-line', type: 'line', source: 'assets', filter: ['all', isLine, ['==', ['get', 'asset_id'], '']] as unknown as maplibregl.FilterSpecification,
        paint: { 'line-color': css('--c-blue'), 'line-width': 9, 'line-opacity': 0.6 } })
      m.addLayer({ id: 'lines', type: 'line', source: 'assets', filter: isLine,
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': color, 'line-width': width as unknown as number } })
      m.addLayer({ id: 'points', type: 'circle', source: 'assets', filter: isPoint,
        paint: { 'circle-color': color, 'circle-radius': 6, 'circle-stroke-color': css('--bg'), 'circle-stroke-width': 1 } })
      m.addLayer({ id: 'sel-point', type: 'circle', source: 'assets', filter: ['all', isPoint, ['==', ['get', 'asset_id'], '']] as unknown as maplibregl.FilterSpecification,
        paint: { 'circle-color': 'rgba(0,0,0,0)', 'circle-radius': 10, 'circle-stroke-color': css('--c-blue'), 'circle-stroke-width': 2 } })
      for (const layer of ['lines', 'points']) {
        m.on('click', layer, (e: maplibregl.MapMouseEvent & { features?: maplibregl.MapGeoJSONFeature[] }) => {
          const id = e.features?.[0]?.properties?.asset_id
          if (typeof id === 'string') pick.current(id)
        })
        m.on('mouseenter', layer, () => (m.getCanvas().style.cursor = 'pointer'))
        m.on('mouseleave', layer, () => (m.getCanvas().style.cursor = ''))
      }
      ready.current = true
      for (const fn of pending.current.splice(0)) fn()
    })
    map.current = m
    // the panel's size follows the grid layout, not the window: resize and refit when it changes
    const observer = new ResizeObserver(() => {
      m.resize()
      if (fitTo.current && ready.current) m.fitBounds(fitTo.current, { padding: 32, maxZoom: 10, duration: 0 })
    })
    observer.observe(box.current)
    return () => {
      observer.disconnect()
      ready.current = false
      pending.current = []
      m.remove()
      map.current = null
    }
  }, [])

  // data + status
  useEffect(() => {
    const m = map.current
    if (!m) return
    const apply = () => {
      ;(m.getSource('assets') as maplibregl.GeoJSONSource | undefined)?.setData(withStatus(geo, status) as never)
    }
    whenReady(apply)
  }, [geo, status])

  // fit to the scenario's assets once they arrive
  useEffect(() => {
    const m = map.current
    if (!m || geo.features.length === 0) return
    const b = new maplibregl.LngLatBounds()
    for (const f of geo.features) {
      if (f.geometry.type === 'Point') b.extend(f.geometry.coordinates)
      else for (const c of f.geometry.coordinates) b.extend(c)
    }
    fitTo.current = b
    const fit = () => m.fitBounds(b, { padding: 32, maxZoom: 10, duration: 0 })
    whenReady(fit)
  }, [geo])

  // selection ring
  useEffect(() => {
    const m = map.current
    if (!m) return
    const apply = () => {
      for (const [layer, type] of [['sel-line', 'LineString'], ['sel-point', 'Point']] as const) {
        m.setFilter(layer, ['all', ['==', ['geometry-type'], type], ['==', ['get', 'asset_id'], selected ?? '']] as unknown as maplibregl.FilterSpecification)
      }
    }
    whenReady(apply)
  }, [selected])

  return (
    <div className="panel map" aria-label="Grid map">
      <div ref={box} className="map-canvas" />
      <div className="map-legend" aria-hidden="true">
        <StatusDot color="red" label="Out" />
        <StatusDot color="amber" label="Partial" />
        <StatusDot color="green" label="In service" />
        <StatusDot color="grey" label="Unknown" />
      </div>
    </div>
  )
}
