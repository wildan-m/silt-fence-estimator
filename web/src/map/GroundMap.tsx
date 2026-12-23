/**
 * The site's own ground: hill shading and contour lines the server made from its elevation. No tiles, no fonts and no
 * requests to anybody else. What is drawn on the ground goes into an SVG on top, so it is ordinary markup that
 * can be hovered, dragged, read out and tested.
 */

import { Map as MapLibre, setWorkerUrl, type StyleSpecification } from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import 'maplibre-gl/dist/maplibre-gl.css';
import { useCallback, useEffect, useEffectEvent, useReducer, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';

import type { GroundFacts, LonLat } from '../desk/types';
import type { Spot } from './geometry';

setWorkerUrl(workerUrl);

export interface View {
  wide: number;
  tall: number;
  feetPerPixel: number;
  project: (place: LonLat) => Spot;
  unproject: (spot: Spot) => LonLat;
}

interface Props {
  ground: GroundFacts;
  /** What should be in view at first, and again after "Fit". */
  fit: LonLat[];
  label: string;
  drawing: boolean;
  onClick?: (place: LonLat, spot: Spot, view: View) => void;
  onPoint?: (spot: Spot | null) => void;
  tools?: ReactNode;
  children: (view: View) => ReactNode;
}

const EARTH_M = 40_075_016.686;
const paper = '#fafbfb';

function styleOf({ id, terrain }: GroundFacts): StyleSpecification {
  const line = (part: { line: LonLat[] }) => ({ type: 'LineString' as const, coordinates: part.line });
  const [first, second, third, fourth] = terrain.corners;
  if (!first || !second || !third || !fourth) throw new Error('ground without corners');
  return {
    version: 8,
    sources: {
      shade: {
        type: 'image',
        url: `${window.location.origin}/api/grounds/${id}/shade.png`,
        coordinates: [first, second, third, fourth],
      },
      contours: {
        type: 'geojson',
        data: {
          type: 'FeatureCollection',
          features: terrain.contours.map((contour) => ({
            type: 'Feature',
            geometry: line(contour),
            properties: { ft: String(contour.ft), index: contour.index },
          })),
        },
      },
      limit: { type: 'geojson', data: line({ line: [...terrain.corners, first] }) },
    },
    layers: [
      { id: 'paper', type: 'background', paint: { 'background-color': paper } },
      {
        id: 'shade',
        type: 'raster',
        source: 'shade',
        paint: { 'raster-opacity': 0.62, 'raster-fade-duration': 0 },
      },
      {
        id: 'contours',
        type: 'line',
        source: 'contours',
        filter: ['!', ['get', 'index']],
        paint: { 'line-color': '#a5b0b6', 'line-width': 0.8 },
      },
      {
        id: 'index-contours',
        type: 'line',
        source: 'contours',
        filter: ['get', 'index'],
        paint: { 'line-color': '#6d7980', 'line-width': 1.2 },
      },
      {
        id: 'limit',
        type: 'line',
        source: 'limit',
        paint: { 'line-color': '#8b969d', 'line-width': 1, 'line-dasharray': [2, 4] },
      },
      {
        id: 'contour-heights',
        type: 'symbol',
        source: 'contours',
        filter: ['get', 'index'],
        layout: {
          'symbol-placement': 'line',
          'symbol-spacing': 340,
          'text-field': ['get', 'ft'],
          'text-font': ['Barlow Condensed'],
          'text-size': 13.5,
          'text-padding': 6,
        },
        paint: { 'text-color': '#4a545a', 'text-halo-color': paper, 'text-halo-width': 2.5 },
      },
    ],
  };
}

function around(places: LonLat[]): [LonLat, LonLat] {
  const lons = places.map(([lon]) => lon);
  const lats = places.map(([, lat]) => lat);
  return [
    [Math.min(...lons), Math.min(...lats)],
    [Math.max(...lons), Math.max(...lats)],
  ];
}

/** Give it a `key` of the ground's id: a map is made for one piece of ground and stays with it. */
export default function GroundMap({ ground, fit, label, drawing, onClick, onPoint, tools, children }: Props) {
  const [first] = useState({ ground, fit });
  const [map, setMap] = useState<MapLibre | 'broken' | null>(null);
  const [, redraw] = useReducer((turn: number) => turn + 1, 0);

  const attach = useCallback(
    (node: HTMLDivElement | null) => {
      if (!node) return;
      const [[west, south], [east, north]] = around(first.ground.terrain.corners);
      const [slackLon, slackLat] = [(east - west) * 0.6, (north - south) * 0.6];
      let made: MapLibre;
      try {
        made = new MapLibre({
          container: node,
          style: styleOf(first.ground),
          bounds: around(first.fit),
          fitBoundsOptions: { padding: 64 },
          maxBounds: [
            [west - slackLon, south - slackLat],
            [east + slackLon, north + slackLat],
          ],
          maxZoom: 22,
          attributionControl: false,
          dragRotate: false,
          pitchWithRotate: false,
          touchPitch: false,
          fadeDuration: 0,
          locale: { 'Map.Title': label },
        });
      } catch {
        setMap('broken');
        return;
      }
      made.touchZoomRotate.disableRotation();
      made.keyboard.disableRotation();
      made.on('move', redraw);
      made.on('resize', redraw);
      made.on('idle', () => (node.dataset.ready = 'yes'));
      setMap(made);
      return () => made.remove();
    },
    [first, label],
  );

  const clicked = useEffectEvent((place: LonLat, spot: Spot, view: View) => onClick?.(place, spot, view));
  const pointed = useEffectEvent((spot: Spot | null) => onPoint?.(spot));
  useEffect(() => {
    if (!map || map === 'broken') return;
    const click = map.on('click', ({ lngLat, point }) =>
      clicked([lngLat.lng, lngLat.lat], [point.x, point.y], viewOf(map)),
    );
    const move = map.on('mousemove', ({ point }) => pointed([point.x, point.y]));
    const out = map.on('mouseout', () => pointed(null));
    return () => {
      click.unsubscribe();
      move.unsubscribe();
      out.unsubscribe();
    };
  }, [map]);
  useEffect(() => {
    if (!map || map === 'broken') return;
    // While something is drawn, a second quick click is a corner and not a wish to zoom.
    if (drawing) map.doubleClickZoom.disable();
    else map.doubleClickZoom.enable();
  }, [map, drawing]);

  if (map === 'broken') {
    return (
      <p className="map-broken">
        This browser cannot draw the map (it needs WebGL 2). Everything can still be done from the list.
      </p>
    );
  }
  return (
    <div className={drawing ? 'ground-map drawing' : 'ground-map'}>
      <div className="map-node" ref={attach} />
      {map && (
        <>
          {createPortal(<Overlay map={map}>{children}</Overlay>, map.getCanvasContainer())}
          <div className="map-tools">
            {tools}
            <div className="tool-group" role="group" aria-label="Zoom">
              <button type="button" onClick={() => map.zoomIn()} aria-label="Zoom in">
                +
              </button>
              <button type="button" onClick={() => map.zoomOut()} aria-label="Zoom out">
                &minus;
              </button>
              <button
                type="button"
                onClick={() => map.fitBounds(around(fit), { padding: 64, duration: 300 })}
              >
                Fit
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function viewOf(map: MapLibre): View {
  const { clientWidth: wide, clientHeight: tall } = map.getCanvas();
  const latitude = (map.getCenter().lat * Math.PI) / 180;
  const meters = (EARTH_M * Math.cos(latitude)) / (512 * 2 ** map.getZoom());
  return {
    wide,
    tall,
    feetPerPixel: meters / 0.3048,
    project: (place) => {
      const { x, y } = map.project(place);
      return [x, y];
    },
    unproject: (spot) => {
      const { lng, lat } = map.unproject(spot);
      return [lng, lat];
    },
  };
}

function Overlay({ map, children }: { map: MapLibre; children: Props['children'] }) {
  const view = viewOf(map);
  return (
    <svg className="lines" width={view.wide} height={view.tall} aria-hidden="true">
      {children(view)}
      <NorthArrow x={view.wide - 26} />
      <ScaleBar view={view} />
    </svg>
  );
}

function NorthArrow({ x }: { x: number }) {
  return (
    <g className="north" transform={`translate(${x} 16)`}>
      <path d="M0 0L8 27L0 21L-8 27Z" className="north-light" />
      <path d="M0 0L0 21L-8 27Z" className="north-dark" />
      <text y="43">N</text>
    </g>
  );
}

function ScaleBar({ view }: { view: View }) {
  const feet =
    [2000, 1000, 500, 200, 100, 50, 20, 10, 5].find((step) => step / view.feetPerPixel <= 190) ?? 2;
  const long = feet / view.feetPerPixel;
  return (
    <g className="scale" transform={`translate(20 ${view.tall - 22})`}>
      <rect x="-20" y="-24" width={long + 56} height="46" className="scale-back" />
      <rect width={long / 2} height="6" className="scale-dark" />
      <rect x={long / 2} width={long / 2} height="6" className="scale-light" />
      <text y="-6">0</text>
      <text x={long} y="-6">
        {feet.toLocaleString('en-US')} ft
      </text>
    </g>
  );
}
