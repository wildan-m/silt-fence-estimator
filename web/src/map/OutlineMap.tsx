/** Drawing an outline on the ground: click each corner, click the first one to close, drag to correct. */

import { useState } from 'react';

import type { GroundFacts, LonLat } from '../desk/types';
import { pathOf, type Spot } from './geometry';
import GroundMap, { type View } from './GroundMap';
import { Handle } from './Handle';

interface Props {
  ground: GroundFacts;
  /** The rings on screen, the outline first. Only a single ring can be changed here. */
  rings: LonLat[][];
  closed: boolean;
  editable: boolean;
  /** Where the server found something wrong. */
  fault: LonLat | null;
  onCorners: (corners: LonLat[], closed: boolean) => void;
}

const CLOSE_PX = 14;

export default function OutlineMap({ ground, rings, closed, editable, fault, onCorners }: Props) {
  const [pointer, setPointer] = useState<Spot | null>(null);
  const corners = rings[0] ?? [];
  const drawing = editable && !closed;

  const click = (place: LonLat, spot: Spot, view: View) => {
    if (!drawing) return;
    const first = corners[0];
    if (first && corners.length >= 3) {
      const [x, y] = view.project(first);
      if (Math.hypot(x - spot[0], y - spot[1]) <= CLOSE_PX) {
        onCorners(corners, true);
        return;
      }
    }
    onCorners([...corners, place], false);
  };

  return (
    <GroundMap
      ground={ground}
      fit={closed && corners.length > 2 ? corners : ground.terrain.corners}
      label="Ground to draw the outline on"
      drawing={drawing}
      onClick={click}
      onPoint={setPointer}
    >
      {(view) => {
        const lines = rings.map((ring) => ring.map(view.project));
        const line = lines[0] ?? [];
        const last = line.at(-1);
        return (
          <>
            {closed && (
              <path
                className="outside"
                d={`M0 0H${view.wide}V${view.tall}H0Z${lines.map((ring) => pathOf(ring, true)).join('')}`}
              />
            )}
            {lines.map((ring, index) => (
              <path key={index} className="outline" d={pathOf(ring, closed)} />
            ))}
            {drawing && last && pointer && <path className="next-side" d={pathOf([last, pointer])} />}
            {editable &&
              line.map((spot, index) => (
                <Handle
                  key={index}
                  spot={spot}
                  small={index > 0 || closed}
                  onPress={() => {
                    if (drawing && index === 0 && corners.length >= 3) onCorners(corners, true);
                  }}
                  onDrag={(to) =>
                    onCorners(
                      corners.map((corner, other) => (other === index ? view.unproject(to) : corner)),
                      closed,
                    )
                  }
                />
              ))}
            {fault && <Fault spot={view.project(fault)} />}
          </>
        );
      }}
    </GroundMap>
  );
}

const Fault = ({ spot: [x, y] }: { spot: Spot }) => (
  <g className="fault-mark" transform={`translate(${x} ${y})`}>
    <circle r="16" />
    <path d="M-6 -6L6 6M6 -6L-6 6" />
  </g>
);
