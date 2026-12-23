/** An outline while it is being drawn: its corners as text, its size, and the file it is sent as. */

import type { Polygon } from 'geojson';

import type { LonLat } from './types';

// WGS84, in feet. The server measures along geodesics; over one site this flat sheet agrees with it to the digit shown.
const AXIS = 6_378_137 / 0.3048;
const FLAT = 0.006_694_38;

function flat(corners: LonLat[]): [number, number][] {
  const middle = corners.reduce((sum, [, lat]) => sum + lat, 0) / (corners.length || 1);
  const sine = Math.sin((middle * Math.PI) / 180);
  const bend = 1 - FLAT * sine * sine;
  const north = ((AXIS * (1 - FLAT)) / bend ** 1.5) * (Math.PI / 180);
  const east = (AXIS / Math.sqrt(bend)) * Math.sqrt(1 - sine * sine) * (Math.PI / 180);
  const [lon0, lat0] = corners[0] ?? [0, 0];
  return corners.map(([lon, lat]) => [(lon - lon0) * east, (lat - lat0) * north]);
}

/** The land inside an outline without its holes, and the length of all its lines. The outline comes first. */
export function sizeOf(rings: LonLat[][]): { acres: number; feet: number } {
  let [acres, feet] = [0, 0];
  rings.forEach((corners, number) => {
    const points = flat(corners);
    let twice = 0;
    points.forEach(([x, y], index) => {
      const [nx, ny] = points[(index + 1) % points.length] ?? [x, y];
      twice += x * ny - nx * y;
      feet += Math.hypot(nx - x, ny - y);
    });
    acres += ((number === 0 ? 1 : -1) * Math.abs(twice)) / 2 / 43_560;
  });
  return { acres, feet };
}

/** Whether any part of an outline is on a piece of ground, which is given by its own corners. */
export function liesOn(corners: LonLat[], ground: LonLat[]): boolean {
  const [lons, lats] = [ground.map(([lon]) => lon), ground.map(([, lat]) => lat)];
  return corners.some(
    ([lon, lat]) =>
      lon >= Math.min(...lons) &&
      lon <= Math.max(...lons) &&
      lat >= Math.min(...lats) &&
      lat <= Math.max(...lats),
  );
}

export const asText = (corners: LonLat[]): string =>
  corners.map(([lon, lat]) => `${lat.toFixed(6)}, ${lon.toFixed(6)}`).join('\n');

/** One corner to a line, latitude first. The number of the first line that cannot be read, or the corners. */
export function readCorners(text: string): { corners: LonLat[] } | { line: number } {
  const corners: LonLat[] = [];
  const lines = text.split('\n');
  for (const [index, line] of lines.entries()) {
    if (!line.trim()) continue;
    const pair = /^\s*(-?\d{1,3}(?:\.\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:\.\d+)?)\s*$/.exec(line);
    if (!pair) return { line: index + 1 };
    corners.push([Number(pair[2]), Number(pair[1])]);
  }
  return { corners };
}

export const asPolygon = (corners: LonLat[]): Polygon => ({
  type: 'Polygon',
  coordinates: [[...corners, corners[0] ?? [0, 0]]],
});

/** The corners of a stored outline, or null when it has holes and cannot be drawn over as one line. */
export function cornersOf(polygon: Polygon | null): LonLat[] {
  const ring = polygon?.coordinates[0] ?? [];
  return ring.slice(0, -1).map(([lon = 0, lat = 0]) => [lon, lat]);
}
