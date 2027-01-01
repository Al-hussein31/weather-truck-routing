import type { FeatureCollection } from 'geojson'
import * as maplibregl from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { memo, useEffect, useMemo, useRef, useState } from 'react'
import { clock } from '../lib/format'
import { HeatField, type HeatLayer } from '../lib/heat'
import { LEVEL_COLORS, LEVELS } from '../lib/risk'
import { boundsOf, labelPoint, positionAt } from '../lib/route'
import type { Checkpoint, HeatGrid, Plan, RouteOption } from '../lib/types'

interface Props {
  plan: Plan | null
  selected: RouteOption | null
  heat: HeatGrid | null
  hour: number
  layer: HeatLayer
  focus: number | null
  onSelect: (id: string) => void
  onFocus: (index: number) => void
}

// The bundler renames the worker file, so the library has to be told where it is.
maplibregl.setWorkerUrl(workerUrl)

const STYLE = 'https://tiles.openfreemap.org/styles/positron'
const NORTH_AMERICA: [number, number, number, number] = [-125, 24, -66, 50]
const HOUR_MS = 3_600_000
const EMPTY = { type: 'FeatureCollection' as const, features: [] }

const byRisk = ['match', ['get', 'risk'], ...LEVEL_COLORS.flatMap((c, i) => [i, c]), '#888']
const isSelected = ['==', ['get', 'route'], ['global-state', 'selected']]

/** Add the route layers once. After that only data and one selected id change. */
function addLayers(map: maplibregl.Map) {
  map.addSource('routes', { type: 'geojson', data: EMPTY })
  map.addSource('checkpoints', { type: 'geojson', data: EMPTY })
  const line = (id: string, paint: object, filter: unknown) =>
    map.addLayer({
      id,
      type: 'line',
      source: 'routes',
      filter,
      layout: { 'line-join': 'round', 'line-cap': 'round' },
      paint,
    } as maplibregl.LayerSpecification)
  line('routes-other', { 'line-color': '#6f7a7c', 'line-width': 3.5 }, ['!', isSelected])
  line('route-casing', { 'line-color': '#ffffff', 'line-width': 9 }, isSelected)
  line('route-selected', { 'line-color': '#23292b', 'line-width': 5 }, isSelected)
  // A wide invisible line, so a thin route is easy to click.
  line('routes-hit', { 'line-color': '#000', 'line-opacity': 0, 'line-width': 22 }, true)

  const dots = (id: string, filter: unknown, radius: number[], stroke: number) =>
    map.addLayer({
      id,
      type: 'circle',
      source: 'checkpoints',
      filter,
      paint: {
        'circle-color': byRisk,
        'circle-radius': [
          'interpolate',
          ['linear'],
          ['zoom'],
          3,
          ['*', radius[0], ['get', 'size']],
          8,
          ['*', radius[1], ['get', 'size']],
        ],
        'circle-stroke-color': '#ffffff',
        'circle-stroke-width': stroke,
      },
    } as unknown as maplibregl.LayerSpecification)
  dots('checkpoints-other', ['!', isSelected], [2, 5], 0.8)
  dots('checkpoints-selected', isSelected, [4, 9], 1.6)
}

function routeFeatures(plan: Plan): FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: plan.routes.map((route) => ({
      type: 'Feature',
      properties: { route: route.id },
      geometry: { type: 'LineString', coordinates: route.line },
    })),
  }
}

function checkpointFeatures(plan: Plan): FeatureCollection {
  // Checkpoints every 10 miles sit close together, so they are drawn smaller.
  const gap = plan.routes[0].miles / plan.routes[0].checkpoints.length
  const size = gap < 15 ? 0.62 : 1
  return {
    type: 'FeatureCollection',
    features: plan.routes.flatMap((route) =>
      route.checkpoints.map((checkpoint, index) => ({
        type: 'Feature' as const,
        properties: { route: route.id, index, size, risk: checkpoint.risk },
        geometry: { type: 'Point' as const, coordinates: [checkpoint.lng, checkpoint.lat] },
      })),
    ),
  }
}

function checkpointCard(checkpoint: Checkpoint): HTMLElement {
  const card = document.createElement('div')
  card.className = 'card'
  const row = (text: string, tag = 'p') => {
    const element = document.createElement(tag)
    element.textContent = text
    card.append(element)
  }
  const cause = checkpoint.cause ? `, from ${checkpoint.cause}` : ''
  row(`${LEVELS[checkpoint.risk]}${cause}`, 'strong')
  row(`Mile ${Math.round(checkpoint.mile)}, ${clock(checkpoint.eta, checkpoint.timezone)}`)
  row(`Wind ${Math.round(checkpoint.wind)} mph, gusts ${Math.round(checkpoint.gust)} mph`)
  row(`Rain ${checkpoint.rain.toFixed(2)} in/h, snow ${checkpoint.snow.toFixed(2)} in/h`)
  card.style.setProperty('--level', LEVEL_COLORS[checkpoint.risk])
  return card
}

function badge(route: RouteOption, onSelect: (id: string) => void): HTMLElement {
  const button = document.createElement('button')
  button.className = 'badge'
  button.textContent = route.id
  button.setAttribute('aria-label', `Select route ${route.id}, ${route.name}`)
  button.addEventListener('click', (event) => {
    event.stopPropagation()
    onSelect(route.id)
  })
  return button
}

function truck(): HTMLElement {
  const element = document.createElement('div')
  element.className = 'truck'
  element.innerHTML =
    '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path fill="currentColor" d="M2 5h12v11H2zM15 8h4l3 4v4h-7z"/><circle cx="7" cy="17.5" r="2.4" fill="currentColor" stroke="#fff"/><circle cx="18" cy="17.5" r="2.4" fill="currentColor" stroke="#fff"/></svg>'
  return element
}

export default memo(function RouteMap(props: Props) {
  const { plan, selected, heat, hour, layer, focus, onSelect, onFocus } = props
  const container = useRef<HTMLDivElement>(null)
  const [map, setMap] = useState<maplibregl.Map | null>(null)
  const truckMarker = useRef<maplibregl.Marker | null>(null)
  const field = useMemo(() => {
    if (!heat || !plan) return null
    const lines = plan.routes.map((route) => route.line)
    return new HeatField(heat, plan.bounds, lines, document.createElement('canvas'))
  }, [heat, plan])

  // Create the map once.
  useEffect(() => {
    const instance = new maplibregl.Map({
      container: container.current!,
      style: STYLE,
      bounds: NORTH_AMERICA,
      attributionControl: {
        compact: true,
        customAttribution: '<a href="https://open-meteo.com/">Weather by Open-Meteo</a>',
      },
      dragRotate: false,
      pitchWithRotate: false,
    })
    instance.touchZoomRotate.disableRotation()
    instance.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    instance.on('load', () => {
      addLayers(instance)
      setMap(instance)
    })
    return () => {
      instance.remove()
      setMap(null)
    }
  }, [])

  // Clicks on routes and checkpoints.
  useEffect(() => {
    if (!map) return
    const layers = ['checkpoints-selected', 'routes-hit']
    const onClick = (event: maplibregl.MapMouseEvent) => {
      const [hit] = map.queryRenderedFeatures(event.point, { layers })
      if (!hit) return
      if (hit.layer.id === 'checkpoints-selected') onFocus(hit.properties.index)
      else onSelect(hit.properties.route)
    }
    const onMove = (event: maplibregl.MapMouseEvent) => {
      const over = map.queryRenderedFeatures(event.point, { layers }).length > 0
      map.getCanvas().style.cursor = over ? 'pointer' : ''
    }
    map.on('click', onClick)
    map.on('mousemove', onMove)
    return () => {
      map.off('click', onClick)
      map.off('mousemove', onMove)
    }
  }, [map, onSelect, onFocus])

  // Draw a new plan and move to it.
  useEffect(() => {
    if (!map) return
    const routes = map.getSource('routes') as maplibregl.GeoJSONSource
    const checkpoints = map.getSource('checkpoints') as maplibregl.GeoJSONSource
    routes.setData(plan ? routeFeatures(plan) : EMPTY)
    checkpoints.setData(plan ? checkpointFeatures(plan) : EMPTY)
    if (!plan) return
    map.fitBounds(boundsOf(plan.routes), { padding: 56, duration: 900 })
    const badges = plan.routes.map((route) => {
      const others = plan.routes.filter((other) => other !== route)
      return new maplibregl.Marker({ element: badge(route, onSelect) })
        .setLngLat(labelPoint(route, others))
        .addTo(map)
    })
    const marker = new maplibregl.Marker({ element: truck() })
      .setLngLat(plan.routes[0].line[0])
      .addTo(map)
    truckMarker.current = marker
    return () => {
      badges.forEach((item) => item.remove())
      marker.remove()
      truckMarker.current = null
    }
  }, [map, plan, onSelect])

  useEffect(() => {
    map?.setGlobalStateProperty('selected', selected?.id ?? null)
  }, [map, selected])

  // The card for the checkpoint in focus.
  useEffect(() => {
    const checkpoint = focus === null ? undefined : selected?.checkpoints[focus]
    if (!map || !checkpoint) return
    const at: [number, number] = [checkpoint.lng, checkpoint.lat]
    const popup = new maplibregl.Popup({ offset: 14, closeButton: false, maxWidth: '280px' })
      .setLngLat(at)
      .setDOMContent(checkpointCard(checkpoint))
      .addTo(map)
    if (!map.getBounds().contains(at)) map.easeTo({ center: at })
    return () => void popup.remove()
  }, [map, selected, focus])

  // The heatmap sits under the routes and under the place names.
  useEffect(() => {
    if (!map || !field) return
    map.addSource('heat', {
      type: 'canvas',
      canvas: field.canvas,
      coordinates: field.corners,
      animate: false,
    })
    const layers = map.getStyle().layers
    const below = layers.find((item) => item.type === 'symbol' || item.id === 'routes-other')
    map.addLayer(
      {
        id: 'heat',
        type: 'raster',
        source: 'heat',
        paint: { 'raster-fade-duration': 0, 'raster-resampling': 'linear' },
      },
      below?.id,
    )
    return () => {
      if (!map.getLayer('heat')) return
      map.removeLayer('heat')
      map.removeSource('heat')
    }
  }, [map, field])

  // Redraw for the chosen moment, at most once per screen refresh.
  useEffect(() => {
    if (!map || !plan) return
    const frame = requestAnimationFrame(() => {
      if (selected) truckMarker.current?.setLngLat(positionAt(selected, hour * 3600))
      if (!field) return
      field.draw(Date.parse(plan.departure) + hour * HOUR_MS, layer)
      const source = map.getSource('heat') as maplibregl.CanvasSource | undefined
      // Play then pause uploads the canvas exactly once.
      source?.play()
      source?.pause()
    })
    return () => cancelAnimationFrame(frame)
  }, [map, plan, selected, field, hour, layer])

  return <div ref={container} className="map" aria-label="Map of the routes" role="region" />
})
