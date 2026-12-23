/** Small pieces shared by the screens. */

import { useId, type ComponentProps, type ReactNode } from 'react';
import { Link } from 'react-router';

import type { Refusal } from '../desk/api';
import { NAME } from '../desk/business';
import { count } from '../desk/format';
import type { State } from '../desk/types';

/** The maker's mark: a line with three posts. */
export const Mark = () => (
  <svg className="mark" viewBox="0 0 32 32" aria-hidden="true">
    <rect width="32" height="32" />
    <path d="M4 20.5h24M9 13v12M16 10v15M23 13v12" />
  </svg>
);

const STATES: Record<State, string> = {
  new: 'New',
  measuring: 'Measuring',
  failed: 'Not measured',
  undecided: 'To decide',
  measured: 'Measured',
  edited: 'Edited',
  quoted: 'Quoted',
  expired: 'Quote expired',
};
export const StateMark = ({ state }: { state: State }) => (
  <span className={`state ${state}`}>{STATES[state]}</span>
);

/** Feet as a run of fence: its length on a common scale, a post now and then, open ground dashed. */
export function Strip({ fence, undecided, most }: { fence: number; undecided: number; most: number }) {
  const wide = 168;
  const [run, open] = [(wide * fence) / most, (wide * undecided) / most];
  const posts = Array.from({ length: Math.floor(run / 12) }, (_, index) => 6 + index * 12);
  return (
    <svg className="strip" viewBox={`0 0 ${wide} 14`} width={wide} height="14" aria-hidden="true">
      <path className="strip-fence" d={`M0 7H${run.toFixed(1)}`} />
      <path className="strip-posts" d={posts.map((x) => `M${x} 2.5V11.5`).join('')} />
      {open > 0 && (
        <path className="strip-open" d={`M${(run + 3).toFixed(1)} 7h${Math.max(4, open).toFixed(1)}`} />
      )}
    </svg>
  );
}

export const Feet = ({ feet }: { feet: number }) => (
  <>
    {count(feet)}&nbsp;<span className="unit">ft</span>
  </>
);

interface NoticeProps {
  kind?: 'fault' | 'open' | 'plain';
  title?: string;
  children: ReactNode;
  actions?: ReactNode;
}
export const Notice = ({ kind = 'plain', title, children, actions }: NoticeProps) => (
  <div className={`notice ${kind}`} role={kind === 'fault' ? 'alert' : 'status'}>
    <div>
      {title && <strong>{title}</strong>}
      <p>{children}</p>
    </div>
    {actions && <div className="notice-actions">{actions}</div>}
  </div>
);

/** What the server refused, in its own words. A session that ended is no reason to lose what is on the screen. */
export const Fault = ({
  refusal,
  retry,
  title,
}: {
  refusal: Refusal;
  retry?: () => void;
  title?: string;
}) => {
  const signedOut = refusal.code === 'sign_in';
  // The same request again can only pass where the desk or the network was the trouble.
  const mayPass = refusal.status === 0 || refusal.status >= 429;
  return (
    <Notice
      kind="fault"
      {...(title && { title })}
      actions={
        signedOut ? (
          <a href="/sign-in" target="_blank" rel="noreferrer">
            Sign in
          </a>
        ) : (
          retry &&
          mayPass && (
            <button type="button" onClick={retry}>
              Try again
            </button>
          )
        )
      }
    >
      {signedOut
        ? 'You were signed out. Sign in again in another tab, then come back and go on. Nothing here is lost.'
        : refusal.message}
    </Notice>
  );
};

/** A page of somebody without a sign-in: the firm's name over one sheet. */
export const Cover = ({ title, children }: { title: string; children: ReactNode }) => (
  <main className="cover" id="content">
    <div className="sheet">
      <p className="cover-name">
        <Mark />
        {NAME}
      </p>
      <h1>{title}</h1>
      {children}
    </div>
  </main>
);

/** A whole page of the office that has nothing else to show. */
export const Blank = ({ title, children }: { title: string; children: ReactNode }) => (
  <main className="blank" id="content">
    <h1>{title}</h1>
    {children}
  </main>
);

export const Waiting = ({ what }: { what: string }) => (
  <p className="waiting" role="status">
    {what}
  </p>
);

interface FieldProps extends Omit<ComponentProps<'input'>, 'id'> {
  label: string;
  hint?: ReactNode;
  fault?: string | undefined;
  unit?: string;
}
export function Field({ label, hint, fault, unit, className, ...input }: FieldProps) {
  const id = useId();
  const about = [hint && `${id}-hint`, fault && `${id}-fault`].filter(Boolean).join(' ');
  return (
    <div className={`field ${className ?? ''}`}>
      <label htmlFor={id}>{label}</label>
      <div className="field-box">
        <input
          id={id}
          {...input}
          aria-invalid={fault ? true : undefined}
          aria-describedby={about ? about : undefined}
        />
        {unit && <span className="field-unit">{unit}</span>}
      </div>
      {hint && (
        <p className="hint" id={`${id}-hint`}>
          {hint}
        </p>
      )}
      {fault && (
        <p className="field-fault" id={`${id}-fault`}>
          {fault}
        </p>
      )}
    </div>
  );
}

export const Back = ({ to, children }: { to: string; children: ReactNode }) => (
  <Link className="back" to={to}>
    {children}
  </Link>
);
