/**
 * Leaflet + OpenStreetMap map — replaces the SVG-only implementation.
 * Uses react-leaflet; no API key required (OSM is free).
 */

import { useEffect, useState } from 'react'
import { MapContainer, TileLayer, CircleMarker, Polyline, Tooltip } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'

interface GeoFeature {
  type: 'Feature'
  geometry: { type: 'Point' | 'LineString'; coordinates: number[] | number[][] }
  properties: Record<string, unknown>
}

interface GeoJSON {
  type: 'FeatureCollection'
  features: GeoFeature[]
}

interface MapViewProps {
  requestId: string
  className?: string
}

function computeCenter(features: GeoFeature[]): [number, number] {
  const pts: number[][] = []
  for (const f of features) {
    if (f.geometry.type === 'Point') pts.push(f.geometry.coordinates as number[])
    else for (const p of f.geometry.coordinates as number[][]) pts.push(p)
  }
  if (!pts.length) return [20, 0]
  const lat = pts.reduce((s, p) => s + p[1], 0) / pts.length
  const lon = pts.reduce((s, p) => s + p[0], 0) / pts.length
  return [lat, lon]
}

export function MapView({ requestId, className = '' }: MapViewProps) {
  const [geo, setGeo] = useState<GeoJSON | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    fetch(`/api/v1/plans/${requestId}/map`)
      .then(async (r) => {
        if (!r.ok) { setError(true); return }
        setGeo(await r.json())
      })
      .catch(() => setError(true))
  }, [requestId])

  if (error) {
    return (
      <div className={`flex items-center justify-center bg-surface-container text-on-surface-variant text-body-sm ${className}`}>
        Map unavailable
      </div>
    )
  }

  if (!geo) {
    return (
      <div className={`flex items-center justify-center bg-surface-container ${className}`}>
        <div className="w-5 h-5 border-2 border-primary border-t-transparent rounded-full animate-spin" />
      </div>
    )
  }

  const points = geo.features.filter((f) => f.geometry.type === 'Point')
  const lines = geo.features.filter((f) => f.geometry.type === 'LineString')
  const center = computeCenter(geo.features)

  const handlePinClick = (city?: string) => {
    if (!city) return
    const cards = document.querySelectorAll('[data-day-city]')
    for (const card of cards) {
      if ((card as HTMLElement).dataset.dayCity?.toLowerCase() === city.toLowerCase()) {
        card.scrollIntoView({ behavior: 'smooth', block: 'center' })
        break
      }
    }
  }

  return (
    <MapContainer
      center={center}
      zoom={6}
      style={{ height: '100%', width: '100%' }}
      className={className}
      scrollWheelZoom={false}
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />

      {lines.map((f, i) => {
        const coords = (f.geometry.coordinates as number[][]).map(([lon, lat]) => [lat, lon] as [number, number])
        return (
          <Polyline
            key={`line-${i}`}
            positions={coords}
            color="#C84C32"
            weight={2}
            dashArray="6 4"
            opacity={0.8}
          />
        )
      })}

      {points
        .filter((f) => f.properties.feature_type === 'stay')
        .map((f, i) => {
          const [lon, lat] = f.geometry.coordinates as number[]
          return (
            <CircleMarker
              key={`stay-${i}`}
              center={[lat, lon]}
              radius={10}
              pathOptions={{ color: '#4A6741', fillColor: '#4A6741', fillOpacity: 0.7, weight: 2 }}
              eventHandlers={{ click: () => handlePinClick(f.properties.city as string) }}
            >
              <Tooltip>{String(f.properties.city || '')}</Tooltip>
            </CircleMarker>
          )
        })}

      {points
        .filter((f) => f.properties.feature_type === 'recommendation')
        .map((f, i) => {
          const [lon, lat] = f.geometry.coordinates as number[]
          const isPriority = f.properties.priority === 'must_do'
          return (
            <CircleMarker
              key={`rec-${i}`}
              center={[lat, lon]}
              radius={isPriority ? 6 : 4}
              pathOptions={{ color: '#000', fillColor: '#000', fillOpacity: 0.6, weight: 1 }}
              eventHandlers={{ click: () => handlePinClick(f.properties.city as string) }}
            >
              <Tooltip>{String(f.properties.name || f.properties.city || '')}</Tooltip>
            </CircleMarker>
          )
        })}
    </MapContainer>
  )
}
