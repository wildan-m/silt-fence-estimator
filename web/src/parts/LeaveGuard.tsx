import { useEffect, type ReactNode } from 'react';
import { useBlocker } from 'react-router';

/** Asks before unsaved work is left behind: on the way to another screen, and when the tab is closed. */
export function LeaveGuard({ when, children }: { when: boolean; children: ReactNode }) {
  const blocker = useBlocker(when);
  useEffect(() => {
    if (!when) return;
    const hold = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener('beforeunload', hold);
    return () => window.removeEventListener('beforeunload', hold);
  }, [when]);
  if (blocker.state !== 'blocked') return null;
  return (
    <dialog
      ref={(node) => node?.showModal()}
      className="leave"
      onCancel={(event) => {
        event.preventDefault();
        blocker.reset();
      }}
      aria-labelledby="leave-title"
    >
      <h2 id="leave-title">Leave without saving?</h2>
      <p>{children}</p>
      <div className="conflict-actions">
        <button type="button" className="main" onClick={() => blocker.reset()}>
          Stay here
        </button>
        <button type="button" onClick={() => blocker.proceed()}>
          Leave and drop them
        </button>
      </div>
    </dialog>
  );
}
