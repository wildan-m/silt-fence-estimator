/** The first step of a new site: a name, and the place it is in. */

import { useState, type SubmitEvent } from 'react';
import { useNavigate } from 'react-router';

import { api, type Refusal } from '../desk/api';
import type { Match } from '../desk/types';
import { asRefusal, usePageTitle } from '../desk/useLoad';
import { Fault, Field } from '../parts/parts';
import { Steps } from '../parts/Steps';

export const FIRST_SPAN_FT = 1_300;

export default function NewSitePage() {
  usePageTitle('New site');
  const [name, setName] = useState('');
  const [place, setPlace] = useState('');
  const [asked, setAsked] = useState('');
  const [matches, setMatches] = useState<Match[]>([]);
  const [chosen, setChosen] = useState(0);
  const [fault, setFault] = useState<Refusal | null>(null);
  const [busy, setBusy] = useState<'finding' | 'starting' | null>(null);
  const navigate = useNavigate();
  const match = matches[chosen];

  const find = async (event: SubmitEvent) => {
    event.preventDefault();
    setBusy('finding');
    setFault(null);
    try {
      setMatches(await api.findPlace(asked));
      setChosen(0);
    } catch (refusal) {
      setMatches([]);
      setFault(asRefusal(refusal));
    }
    setBusy(null);
  };
  const start = async (event: SubmitEvent) => {
    event.preventDefault();
    if (!match) return;
    setBusy('starting');
    setFault(null);
    try {
      const { id } = await api.addSite(name, place, match.lon, match.lat);
      await api.getGround(id, FIRST_SPAN_FT);
      await navigate(`/sites/${id}/outline`);
    } catch (refusal) {
      setFault(asRefusal(refusal));
      setBusy(null);
    }
  };

  return (
    <main className="steps-page" id="content">
      <div className="steps-side">
        <Steps at={0} />
        <h1>Where is the site?</h1>
        <form onSubmit={(event) => void find(event)} className="find">
          <Field
            label="Address or coordinates"
            hint="Coordinates as latitude, longitude: 33.7200, -83.2800"
            required
            maxLength={200}
            value={asked}
            onChange={(event) => {
              setAsked(event.target.value);
              setMatches([]);
            }}
          />
          <button disabled={busy !== null || !asked.trim()}>{busy === 'finding' ? 'Looking' : 'Find'}</button>
        </form>
        {fault && <Fault refusal={fault} />}
        {matches.length > 0 && (
          <form onSubmit={(event) => void start(event)}>
            <fieldset className="matches">
              <legend>{matches.length === 1 ? 'Found' : 'Which one?'}</legend>
              {matches.map((found, index) => (
                <label key={`${found.label}-${found.lon}`}>
                  <input
                    type="radio"
                    name="match"
                    checked={index === chosen}
                    onChange={() => setChosen(index)}
                  />
                  <span>
                    {found.label}
                    {!/^-?\d/.test(found.label) && (
                      <small>{`${found.lat.toFixed(5)}, ${found.lon.toFixed(5)}`}</small>
                    )}
                  </span>
                </label>
              ))}
            </fieldset>
            <Field
              label="Name of the site"
              required
              maxLength={80}
              autoFocus
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
            <Field
              label="Town or county"
              hint="Printed on the plan and the quote. It can stay empty."
              maxLength={120}
              value={place}
              onChange={(event) => setPlace(event.target.value)}
            />
            <button className="main" disabled={busy !== null || !name.trim()}>
              {busy === 'starting' ? 'Starting' : 'Get the ground'}
            </button>
          </form>
        )}
      </div>
      <div className="plan-sheet blank-sheet">
        <p>
          The ground is drawn here once the place is known: contour lines and shading from the 1 m elevation
          data of the US Geological Survey.
        </p>
      </div>
    </main>
  );
}
