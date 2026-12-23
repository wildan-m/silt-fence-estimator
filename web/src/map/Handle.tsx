/** A round handle that is dragged over the map without moving the map. A hand that trembles does not drag. */

import { useRef } from 'react';

import type { Spot } from './geometry';

const TREMBLE_PX = 4;

interface Props {
  spot: Spot;
  small?: boolean;
  onDrag: (spot: Spot, done: boolean) => void;
  onPress?: () => void;
}

/** The map listens further up in the page, so a press has to be held back right here. */
function holdBack(node: SVGCircleElement | null) {
  if (!node) return;
  const stop = (event: Event) => event.stopPropagation();
  const events = ['mousedown', 'touchstart', 'click', 'dblclick'];
  for (const name of events) node.addEventListener(name, stop);
  return () => events.forEach((name) => node.removeEventListener(name, stop));
}

export function Handle({ spot: [x, y], small = false, onDrag, onPress }: Props) {
  const pressed = useRef<Spot>([0, 0]);
  const last = useRef<Spot | null>(null);
  const where = (event: React.PointerEvent<SVGCircleElement>): Spot => {
    const frame = event.currentTarget.ownerSVGElement?.getBoundingClientRect();
    return [event.clientX - (frame?.left ?? 0), event.clientY - (frame?.top ?? 0)];
  };
  return (
    <circle
      ref={holdBack}
      className="handle"
      cx={x}
      cy={y}
      r={small ? 6.5 : 9}
      onPointerDown={(event) => {
        event.currentTarget.setPointerCapture(event.pointerId);
        pressed.current = where(event);
        last.current = null;
      }}
      onPointerMove={(event) => {
        if (!event.currentTarget.hasPointerCapture(event.pointerId)) return;
        const here = where(event);
        const [x0, y0] = pressed.current;
        if (!last.current && Math.hypot(here[0] - x0, here[1] - y0) < TREMBLE_PX) return;
        last.current = here;
        onDrag(here, false);
      }}
      onPointerUp={() => {
        if (last.current) onDrag(last.current, true);
        else onPress?.();
        last.current = null;
      }}
      onPointerCancel={() => {
        if (last.current) onDrag(last.current, true);
        last.current = null;
      }}
    />
  );
}
