import { useEffect, useState, type SubmitEvent } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router';

import { api } from '../desk/api';
import { NAME } from '../desk/business';
import { asRefusal, usePageTitle } from '../desk/useLoad';
import { Field, Mark, Notice } from '../parts/parts';

const LAST_PERSON = 'desk-person';

export default function SignInPage() {
  usePageTitle('Sign in');
  const [password, setPassword] = useState('');
  const [person, setPerson] = useState(() => window.localStorage.getItem(LAST_PERSON) ?? '');
  const [fault, setFault] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const { state } = useLocation() as { state: { signOut?: boolean } | null };
  const signsOut = state?.signOut === true;

  useEffect(() => {
    if (!signsOut) return;
    api.signOut().catch(() => setFault('The desk does not answer, so this computer may still be signed in.'));
  }, [signsOut]);

  const signIn = async (event: SubmitEvent) => {
    event.preventDefault();
    setBusy(true);
    setFault(null);
    try {
      await api.signIn(password, person);
      window.localStorage.setItem(LAST_PERSON, person.trim());
      const next = search.get('next') ?? '/';
      // Only a path of this desk: an address of somebody else could be put into the link.
      await navigate(/^\/(?![/\\])/.test(next) ? next : '/', { replace: true });
    } catch (refusal) {
      setFault(asRefusal(refusal).message);
      setBusy(false);
    }
  };

  return (
    <main className="cover" id="content">
      <form className="sheet" onSubmit={(event) => void signIn(event)}>
        <div className="sign-in-head">
          <Mark />
          <h1>{NAME}</h1>
          <p>The estimating desk for silt fence</p>
        </div>
        <Field
          label="Office password"
          type="password"
          autoComplete="current-password"
          required
          autoFocus
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <Field
          label="Your name"
          hint="It is written beside every plan and quote you save."
          autoComplete="name"
          required
          maxLength={60}
          value={person}
          onChange={(event) => setPerson(event.target.value)}
        />
        {fault && <Notice kind="fault">{fault}</Notice>}
        <button className="main" disabled={busy}>
          {busy ? 'Signing in' : 'Sign in'}
        </button>
      </form>
    </main>
  );
}
