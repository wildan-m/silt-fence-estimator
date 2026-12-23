/** The frame around every screen of the office, and the sign-in in front of it. */

import { Link, NavLink, Outlet, useLocation, useRouteError } from 'react-router';

import { api } from './desk/api';
import { NAME } from './desk/business';
import { useLoad } from './desk/useLoad';
import { Blank, Fault, Mark, Waiting } from './parts/parts';

export function Office() {
  const { data, refusal, reload } = useLoad('session', api.whoAmI);
  const { pathname } = useLocation();
  if (refusal) {
    return (
      <Blank title="The desk is not there">
        <Fault refusal={refusal} retry={reload} />
      </Blank>
    );
  }
  if (!data) return <Waiting what="Opening the desk" />;

  return (
    <>
      <a className="skip" href="#content">
        Skip to the content
      </a>
      <header className="top">
        <NavLink to="/" className="brand" end>
          <Mark />
          {NAME}
        </NavLink>
        <nav aria-label="Main">
          <NavLink to="/" className={pathname === '/' || pathname.startsWith('/sites') ? 'active' : ''}>
            Sites
          </NavLink>
          <NavLink to="/prices">Prices</NavLink>
          <NavLink to="/accuracy">Accuracy</NavLink>
        </nav>
        <div className="who">
          <span>{data.person}</span>
          {/* The session ends on the sign-in page: whoever has unsaved work is asked about it before that. */}
          <Link to="/sign-in" state={{ signOut: true }} className="quiet">
            Sign out
          </Link>
        </div>
      </header>
      <Outlet />
    </>
  );
}

export const Missing = () => (
  <Blank title="There is nothing here">
    <p>
      The address may be old or mistyped. <NavLink to="/">Go to the list of sites</NavLink>
    </p>
  </Blank>
);

export function Broken() {
  const fault = useRouteError();
  return (
    <Blank title="This screen broke">
      <p>{fault instanceof Error ? fault.message : 'Something went wrong while drawing it.'}</p>
      <p>What was saved is safe. Load the page again to go on.</p>
      <button type="button" className="main" onClick={() => window.location.reload()}>
        Load again
      </button>
    </Blank>
  );
}
