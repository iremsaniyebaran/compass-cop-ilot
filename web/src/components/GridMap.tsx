// Grid map (uiSystem.md -> Harita, techContext.md -> MapLibre). A dark basemap (OpenFreeMap, OpenStreetMap data,
// free, no key) when the network allows it; with no network the same map falls back to a plain background, so it
// still works offline. Under the scenario's assets the whole Elia grid is drawn faintly for context. One pin or line
// per asset, colour = status; unknown status is a small hollow ring so the known ones stand out. Names on the map
// for assets with a known status, every name on hover. Click selects the table row.
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
// Vite 8 (Rolldown): point MapLibre at its bundled worker (MapLibre docs -> Installation -> Vite)
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { useEffect, useRef } from 'react'
import { useData } from '../api/source.tsx'
import type { GeoJson } from '../api/types.ts'
import StatusDot from './StatusDot.tsx'

maplibregl.setWorkerUrl(workerUrl)

// read when a map starts (not at import: the theme is set after the modules load); Elia look = light basemap
const basemap = () => `https://tiles.openfreemap.org/styles/${document.documentElement.dataset.theme === 'elia' ? 'positron' : 'dark'}`
const STATUS_TEXT: Record<string, string> = { out: 'Out', partial: 'Partial', in_service: 'In service', unknown: 'Status unknown', field: 'Reported from the field' }

type Props = {
  geo: GeoJson
  status: Record<string, string>
  selected: string | null
  /** set when the asset was picked in the table: fly there and centre it (n changes on every pick) */
  focus?: { id: string | null; n: number }
  onSelect: (assetId: string) => void
}

const css = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim()

function withStatus(geo: GeoJson, status: Record<string, string>): GeoJson {
  return {
    ...geo,
    features: geo.features.map((f) => ({ ...f, properties: { ...f.properties, status: status[f.properties.asset_id] ?? 'unknown' } })),
  }
}

/** The online basemap if it answers within 2.5 s, else a plain background (offline, blackout, no Wi-Fi). */
async function pickStyle(): Promise<{ style: string | maplibregl.StyleSpecification; labels: boolean }> {
  const offline: maplibregl.StyleSpecification = {
    version: 8, sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': css('--bg') } }],
  }
  try {
    const ctrl = new AbortController()
    const timer = setTimeout(() => ctrl.abort(), 2500)
    const url = basemap()
    const res = await fetch(url, { signal: ctrl.signal })
    clearTimeout(timer)
    if (res.ok) return { style: url, labels: true }
  } catch {
    // offline: fall through
  }
  return { style: offline, labels: false }
}

export default function GridMap({ geo, status, selected, focus, onSelect }: Props) {
  const source = useData()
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
    const container = box.current
    let cancelled = false
    let observer: ResizeObserver | null = null
    pickStyle().then(({ style, labels }) => {
      if (cancelled) return
      const color = ['match', ['get', 'status'], 'out', css('--c-red'), 'partial', css('--c-amber'),
        'in_service', css('--c-green'), 'field', css('--c-blue'), css('--c-grey')] as unknown as string
      const known = ['!=', ['get', 'status'], 'unknown'] as unknown as maplibregl.FilterSpecification
      const m = new maplibregl.Map({
        container, style, center: [4.45, 50.6], zoom: 6.6, minZoom: 5.5, maxZoom: 13,
        attributionControl: { compact: true },
      })
      m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
      const hover = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 10, className: 'map-popup' })
      m.on('load', () => {
        // context: the whole grid, faint (thicker for higher voltage)
        m.addSource('grid', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
        const kvWidth = (base: number) => ['interpolate', ['linear'], ['coalesce', ['get', 'kv'], 150], 110, base, 380, base * 2.2]
        m.addLayer({ id: 'grid-lines', type: 'line', source: 'grid', filter: ['==', ['geometry-type'], 'LineString'],
          paint: { 'line-color': '#5b6b85', 'line-opacity': 0.35, 'line-width': kvWidth(0.5) as unknown as number } })
        m.addLayer({ id: 'grid-stations', type: 'circle', source: 'grid', filter: ['==', ['geometry-type'], 'Point'], minzoom: 7.5,
          paint: { 'circle-color': '#5b6b85', 'circle-opacity': 0.5, 'circle-radius': 1.5 } })
        source.grid?.().then((g) => (m.getSource('grid') as maplibregl.GeoJSONSource | undefined)?.setData(g as never), () => undefined)

        // the scenario's assets
        m.addSource('assets', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
        const isLine = ['==', ['geometry-type'], 'LineString'] as maplibregl.FilterSpecification
        const isPoint = ['==', ['geometry-type'], 'Point'] as maplibregl.FilterSpecification
        const width = ['case', ['>=', ['coalesce', ['get', 'kv'], 0], 380], 4, ['>=', ['coalesce', ['get', 'kv'], 0], 220], 3, 2.5]
        m.addLayer({ id: 'sel-line', type: 'line', source: 'assets', filter: ['all', isLine, ['==', ['get', 'asset_id'], '']] as unknown as maplibregl.FilterSpecification,
          paint: { 'line-color': css('--c-blue'), 'line-width': 12, 'line-opacity': 0.5 } })
        m.addLayer({ id: 'line-glow', type: 'line', source: 'assets', filter: ['all', isLine, known] as unknown as maplibregl.FilterSpecification,
          layout: { 'line-cap': 'round', 'line-join': 'round' },
          paint: { 'line-color': color, 'line-width': 10, 'line-opacity': 0.25, 'line-blur': 4 } })
        m.addLayer({ id: 'lines', type: 'line', source: 'assets', filter: isLine,
          layout: { 'line-cap': 'round', 'line-join': 'round' },
          paint: { 'line-color': color, 'line-width': width as unknown as number } })
        // an invisible, wider line under the cursor: a 3-4 px line is hard to hit with a mouse or a finger
        m.addLayer({ id: 'lines-hit', type: 'line', source: 'assets', filter: isLine,
          layout: { 'line-cap': 'round', 'line-join': 'round' },
          paint: { 'line-color': '#000000', 'line-width': 16, 'line-opacity': 0 } })
        m.addLayer({ id: 'points-unknown', type: 'circle', source: 'assets',
          filter: ['all', isPoint, ['==', ['get', 'status'], 'unknown']] as unknown as maplibregl.FilterSpecification,
          paint: { 'circle-color': css('--bg'), 'circle-radius': 4.5, 'circle-stroke-color': css('--c-grey'), 'circle-stroke-width': 2 } })
        m.addLayer({ id: 'points', type: 'circle', source: 'assets', filter: ['all', isPoint, known] as unknown as maplibregl.FilterSpecification,
          paint: { 'circle-color': color, 'circle-radius': 7, 'circle-stroke-color': '#ffffff', 'circle-stroke-width': 1.5 } })
        m.addLayer({ id: 'sel-point', type: 'circle', source: 'assets', filter: ['all', isPoint, ['==', ['get', 'asset_id'], '']] as unknown as maplibregl.FilterSpecification,
          paint: { 'circle-color': 'rgba(0,0,0,0)', 'circle-radius': 12, 'circle-stroke-color': css('--c-blue'), 'circle-stroke-width': 2.5 } })
        if (labels) {   // the basemap brings the font; offline the names come on hover only
          m.addLayer({ id: 'labels', type: 'symbol', source: 'assets', filter: known,
            layout: { 'text-field': ['coalesce', ['get', 'name'], ['get', 'asset_id']], 'text-font': ['Noto Sans Regular'],
              'text-size': 11, 'text-offset': [0, 1.2], 'text-anchor': 'top', 'text-max-width': 12,
              'symbol-placement': 'point', 'text-optional': true },
            paint: { 'text-color': css('--map-label'), 'text-halo-color': css('--map-halo'), 'text-halo-width': 1.5 } })
        }
        for (const layer of ['lines-hit', 'points', 'points-unknown']) {
          m.on('click', layer, (e: maplibregl.MapMouseEvent & { features?: maplibregl.MapGeoJSONFeature[] }) => {
            const id = e.features?.[0]?.properties?.asset_id
            if (typeof id === 'string') pick.current(id)
          })
          m.on('mousemove', layer, (e: maplibregl.MapMouseEvent & { features?: maplibregl.MapGeoJSONFeature[] }) => {
            const p = e.features?.[0]?.properties
            if (!p) return
            m.getCanvas().style.cursor = 'pointer'
            const el = document.createElement('div')
            const name = document.createElement('strong')
            name.textContent = String(p.name ?? p.asset_id)
            const state = document.createElement('div')
            state.textContent = `${p.asset_id} · ${STATUS_TEXT[String(p.status)] ?? String(p.status)}`
            el.append(name, state)
            hover.setLngLat(e.lngLat).setDOMContent(el).addTo(m)
          })
          m.on('mouseleave', layer, () => {
            m.getCanvas().style.cursor = ''
            hover.remove()
          })
        }
        ready.current = true
        for (const fn of pending.current.splice(0)) fn()
      })
      map.current = m
      // the panel's size follows the grid layout, not the window: resize and refit when it changes
      observer = new ResizeObserver(() => {
        m.resize()
        if (fitTo.current && ready.current) m.fitBounds(fitTo.current, { padding: 40, maxZoom: 9, duration: 0 })
      })
      observer.observe(container)
    })
    return () => {
      cancelled = true
      observer?.disconnect()
      ready.current = false
      pending.current = []
      map.current?.remove()
      map.current = null
    }
  }, [source])

  // data + status
  useEffect(() => {
    whenReady(() => {
      ;(map.current?.getSource('assets') as maplibregl.GeoJSONSource | undefined)?.setData(withStatus(geo, status) as never)
    })
  }, [geo, status])

  // fit to the scenario's assets once they arrive (again only when the set of features changes, e.g. a field
  // team opened an incident somewhere new: a fresh snapshot with the same features must not move the view)
  const fitKey = useRef('')
  useEffect(() => {
    if (geo.features.length === 0) return
    const key = geo.features.map((f) => f.properties.asset_id).join('|')
    if (key === fitKey.current) return
    fitKey.current = key
    const b = new maplibregl.LngLatBounds()
    for (const f of geo.features) {
      if (f.geometry.type === 'Point') b.extend(f.geometry.coordinates)
      else for (const c of f.geometry.coordinates) b.extend(c)
    }
    fitTo.current = b
    whenReady(() => map.current?.fitBounds(b, { padding: 40, maxZoom: 9, duration: 0 }))
  }, [geo])

  // picked in the table: a smooth flight that centres the asset (a line fits the view, a station zooms in)
  const geoNow = useRef(geo)
  useEffect(() => {
    geoNow.current = geo
  }, [geo])
  useEffect(() => {
    if (!focus?.id) return
    const f = geoNow.current.features.find((x) => x.properties.asset_id === focus.id)
    if (!f) return
    whenReady(() => {
      const m = map.current
      if (!m) return
      if (f.geometry.type === 'Point') {
        m.flyTo({ center: f.geometry.coordinates, zoom: Math.min(Math.max(m.getZoom(), 9.5), 11), speed: 0.9, curve: 1.4 })
      } else {
        const b = new maplibregl.LngLatBounds()
        for (const c of f.geometry.coordinates) b.extend(c)
        m.fitBounds(b, { padding: 70, maxZoom: 10.5, duration: 1400 })
      }
    })
  }, [focus]) // only a new pick moves the map

  // selection ring
  useEffect(() => {
    whenReady(() => {
      const m = map.current
      if (!m) return
      for (const [layer, type] of [['sel-line', 'LineString'], ['sel-point', 'Point']] as const) {
        m.setFilter(layer, ['all', ['==', ['geometry-type'], type], ['==', ['get', 'asset_id'], selected ?? '']] as unknown as maplibregl.FilterSpecification)
      }
    })
  }, [selected])

  return (
    <div className="panel map" aria-label="Grid map">
      <div ref={box} className="map-canvas" />
      <div className="map-legend" aria-hidden="true">
        <StatusDot color="red" label="Out" />
        <StatusDot color="amber" label="Partial" />
        <StatusDot color="green" label="In service" />
        <StatusDot color="grey" label="Unknown" />
        <StatusDot color="blue" label="From the field" />
        <span className="map-legend-grid">Elia grid</span>
      </div>
    </div>
  )
}
