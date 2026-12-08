import { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

const RADIUS_M = 5 * 1609.344

const colour = (status) => ({ Available: '#1b6b34', Unavailable: '#8a1c1c' }[status] || '#c8323c')

/** OpenStreetMap map: search origin, 5-mile ring and one marker per library. */
export default function LibraryMap({ origin, libraries, activeId, onSelect }) {
  const el = useRef(null)
  const map = useRef(null)
  const layer = useRef(null)
  const markers = useRef({})

  useEffect(() => {
    map.current = L.map(el.current, { scrollWheelZoom: false, attributionControl: true, maxZoom: 19 })
    // Esri basemaps (no key needed). OpenStreetMap's and CARTO's free tile servers both block this kind of app
    // with "blocked"/"API key required" images, so they aren't used.
    const ESRI = 'https://server.arcgisonline.com/ArcGIS/rest/services'
    const credit = 'Tiles &copy; <a href="https://www.esri.com">Esri</a> &mdash; Esri, HERE, Garmin, &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    const light = L.layerGroup([
      L.tileLayer(`${ESRI}/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}`, { maxZoom: 16, attribution: credit }),
      L.tileLayer(`${ESRI}/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}`, { maxZoom: 16 }),
    ])
    const streets = L.tileLayer(`${ESRI}/World_Street_Map/MapServer/tile/{z}/{y}/{x}`, { maxZoom: 19, attribution: credit })
    light.addTo(map.current)
    L.control.layers({ Light: light, Streets: streets }, null, { position: 'topright' }).addTo(map.current)
    layer.current = L.layerGroup().addTo(map.current)
    return () => map.current.remove()
  }, [])

  useEffect(() => {
    if (!map.current || !origin) return
    layer.current.clearLayers()
    markers.current = {}
    // Set the view first: Leaflet only adds layers to a map that has one.
    map.current.fitBounds(L.latLng(origin.lat, origin.lon).toBounds(RADIUS_M * 2), { padding: [12, 12] })
    const ring = L.circle([origin.lat, origin.lon], { radius: RADIUS_M, color: '#c8323c', weight: 1, fillOpacity: 0.04 })
    ring.addTo(layer.current)
    L.circleMarker([origin.lat, origin.lon], { radius: 7, color: '#1f1d1a', fillColor: '#1f1d1a', fillOpacity: 1 })
      .bindTooltip('Search location').addTo(layer.current)
    libraries.forEach((lib) => {
      const m = L.circleMarker([lib.latitude, lib.longitude], {
        radius: 8, color: '#fff', weight: 2, fillColor: colour(lib.availability.status), fillOpacity: 1,
      })
        .bindTooltip(`${lib.name} · ${lib.distance_miles.toFixed(1)} mi`)
        .on('click', () => onSelect?.(lib.osm_id))
      m.addTo(layer.current)
      markers.current[lib.osm_id] = m
    })
  }, [origin, libraries, onSelect])

  useEffect(() => {
    // Highlight only the active library and show only its label, so labels never pile up.
    Object.entries(markers.current).forEach(([id, m]) => {
      m.setStyle({ radius: id === activeId ? 12 : 8 })
      if (id !== activeId) m.closeTooltip()
    })
    if (activeId && markers.current[activeId]) {
      markers.current[activeId].bringToFront()
      markers.current[activeId].openTooltip()
    }
  }, [activeId])

  return <div ref={el} className="map" role="img" aria-label="Map of libraries near the search location" />
}
