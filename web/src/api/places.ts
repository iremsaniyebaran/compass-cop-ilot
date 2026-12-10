// Incidents opened in the app (a field team: "pylon down near Nevele") get a point on the map where they are:
// the phone's GPS or a town named in the text (align/incidents.py _location). Added to the scenario's GeoJSON
// with status "field", so the map, its hover card and "fly to" treat them like any asset.
import type { GeoJson, Incident } from './types.ts'

export function withIncidents(geo: GeoJson, incidents: Incident[] | undefined): GeoJson {
  const have = new Set(geo.features.map((f) => f.properties.asset_id))
  const extra = (incidents ?? [])
    .filter((i) => i.location && !have.has(i.asset_ids[0]))
    .map((i) => ({
      type: 'Feature' as const,
      geometry: { type: 'Point' as const, coordinates: [i.location!.lon, i.location!.lat] as [number, number] },
      properties: {
        asset_id: i.asset_ids[0],
        name: `${i.checklist.label.replace(/\s*\([^)]*\)/g, '')} · ${i.location!.source === 'gps' ? i.location!.label : `near ${i.location!.label}`}`,
        kv: null,
        status: 'field',
      },
    }))
  return extra.length ? { ...geo, features: [...geo.features, ...extra] } : geo
}
