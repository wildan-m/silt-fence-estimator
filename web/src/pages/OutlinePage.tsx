/** The second and third step of a site: its outline, then the measuring. Also the way back in to change an outline. */

import { lazy, Suspense, useEffect, useEffectEvent, useId, useState, type ChangeEvent } from 'react';
import { useNavigate, useParams } from 'react-router';

import { api, Refusal } from '../desk/api';
import { count } from '../desk/format';
import { asPolygon, asText, cornersOf, liesOn, readCorners, sizeOf } from '../desk/outline';
import type { Job, LonLat, SiteDetail } from '../desk/types';
import { asRefusal, useLoad, usePageTitle } from '../desk/useLoad';
import { LeaveGuard } from '../parts/LeaveGuard';
import { Back, Blank, Fault, Notice, Waiting } from '../parts/parts';
import { Steps } from '../parts/Steps';
import { FIRST_SPAN_FT } from './NewSitePage';

const OutlineMap = lazy(() => import('../map/OutlineMap'));
const ASK_EVERY_MS = 350;
const LARGEST_FILE = 2_000_000;

export default function OutlinePage() {
  const id = Number(useParams().id);
  const { data: site, refusal, reload } = useLoad(`site ${id}`, () => api.site(id));
  const [uploads, setUploads] = useState(0);
  usePageTitle(site ? `Outline of ${site.name}` : 'Outline');
  if (refusal && !site) {
    return (
      <Blank title="The site cannot be shown">
        <Fault refusal={refusal} retry={reload} />
        <Back to="/">To the list of sites</Back>
      </Blank>
    );
  }
  if (!site) return <Waiting what="Getting the site" />;
  return (
    <Outline
      key={`${site.id} ${uploads} ${JSON.stringify(site.boundary)}`}
      site={site}
      onReload={reload}
      onUpload={() => {
        setUploads(uploads + 1);
        reload();
      }}
    />
  );
}

interface Props {
  site: SiteDetail;
  onReload: () => void;
  onUpload: () => void;
}
function Outline({ site, onReload, onUpload }: Props) {
  const stored = site.boundary?.coordinates.map((ring) =>
    ring.map(([lon = 0, lat = 0]): LonLat => [lon, lat]),
  );
  const [corners, setCorners] = useState<LonLat[]>(() => cornersOf(site.boundary));
  const [closed, setClosed] = useState(site.boundary !== null);
  const [touched, setTouched] = useState(false);
  const [unsaved, setUnsaved] = useState(false);
  const [text, setText] = useState<string | null>(null);
  const [fault, setFault] = useState<Refusal | null>(null);
  const [refusedFile, setRefusedFile] = useState<string | null>(null);
  const [job, setJob] = useState<Job | null>(site.job?.state === 'done' ? null : site.job);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();

  const holes = !touched && stored ? stored.slice(1).map((ring) => ring.slice(0, -1)) : [];
  const running = job?.state === 'running';
  const size = sizeOf([corners, ...holes]);
  const isElsewhere = corners.length > 2 && site.ground && !liesOn(corners, site.ground.terrain.corners);
  const onFile = isElsewhere ? null : site.ground;

  const ask = useEffectEvent(async () => {
    let now: Job | null;
    try {
      now = await api.job(site.id);
      setFault(null);
    } catch (refusal) {
      setFault(asRefusal(refusal));
      return;
    }
    if (!now) return;
    if (now.state === 'done' && now.kind === 'measure') {
      await navigate(`/sites/${site.id}`);
      return;
    }
    setJob(now.state === 'done' ? null : now);
    if (now.state !== 'running') onReload();
  });
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => void ask(), ASK_EVERY_MS);
    return () => window.clearInterval(timer);
  }, [running]);

  const change = (next: LonLat[], isClosed: boolean) => {
    setCorners(next);
    setClosed(isClosed);
    setTouched(true);
    setUnsaved(next.length > 0);
    setText(null);
    setFault(null);
  };
  const guard = async (work: () => Promise<void>) => {
    setBusy(true);
    setFault(null);
    setRefusedFile(null);
    try {
      await work();
    } catch (refusal) {
      setFault(asRefusal(refusal));
    }
    setBusy(false);
  };
  const started = (): Job => ({
    id: 0,
    kind: 'measure',
    state: 'running',
    step: 'Starting',
    share: 0,
    problem: null,
  });
  const measure = () =>
    guard(async () => {
      if (touched) await api.setBoundary(site.id, JSON.stringify(asPolygon(corners)), 'drawn on the plan');
      setUnsaved(false);
      await api.measure(site.id);
      setJob(started());
    });
  const upload = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    void guard(async () => {
      setRefusedFile(file.name);
      if (file.size > LARGEST_FILE) {
        throw new Refusal(413, 'too_big_file', 'The file is over 2 MB. An outline is a few kilobytes.', {});
      }
      await api.setBoundary(site.id, await file.arrayBuffer(), file.name);
      onUpload();
    });
  };
  const getGround = () =>
    guard(async () => {
      await api.getGround(site.id, FIRST_SPAN_FT);
      setJob({ ...started(), kind: 'ground' });
    });
  const type = (typed: string) => {
    const read = readCorners(typed);
    if ('corners' in read) change(read.corners, read.corners.length >= 3);
    setText(typed);
  };
  const badLine = text === null ? null : readCorners(text);

  const at = fault?.detail.at;
  const faultAt = Array.isArray(at) && at.length === 2 ? (at as LonLat) : null;

  return (
    <main className="steps-page" id="content">
      <LeaveGuard when={unsaved}>This outline is stored when the site is measured, not before.</LeaveGuard>
      <div className="steps-side">
        <Steps at={running && job.kind === 'measure' ? 2 : 1} />
        <h1>{site.name}</h1>
        {running ? (
          <>
            <Progress job={job} />
            {fault && <Fault refusal={fault} />}
          </>
        ) : (
          <>
            {job?.problem && (
              <Notice
                kind="fault"
                title={job.kind === 'ground' ? 'No ground yet' : 'Not measured'}
                actions={
                  job.problem.can_retry && (
                    <button
                      type="button"
                      onClick={() => void (job.kind === 'ground' ? getGround() : measure())}
                    >
                      Try again
                    </button>
                  )
                }
              >
                {job.problem.message}
              </Notice>
            )}
            <p className="lead">
              {holes.length > 0
                ? `This outline is measured with its ${holes.length === 1 ? 'hole' : `${count(holes.length)} holes`}. To change it, upload another file, or clear it and draw a new one.`
                : onFile
                  ? 'Click the corners on the ground, one after the other. Click the first one again to close the outline. Corners can be dragged.'
                  : 'Upload an outline or type its corners. The ground under it is fetched when the site is measured.'}
            </p>
            <div className="outline-tools">
              <label className="upload">
                <input type="file" accept=".geojson,.json,.kml" onChange={upload} disabled={busy} />
                Upload GeoJSON or KML
              </label>
              <button
                type="button"
                disabled={!corners.length || closed}
                onClick={() => change(corners.slice(0, -1), false)}
              >
                Take back a corner
              </button>
              <button type="button" disabled={!corners.length} onClick={() => change([], false)}>
                Clear
              </button>
            </div>
            {holes.length === 0 && (
              <CornerText
                text={text ?? asText(corners)}
                onType={type}
                fault={
                  badLine && 'line' in badLine ? `Line ${badLine.line} is not latitude, longitude.` : null
                }
              />
            )}
            <p className="outline-size">
              {corners.length < 3 ? (
                `${corners.length} of at least 3 corners`
              ) : (
                <>
                  <strong>{size.acres.toFixed(2)} acres</strong>, {count(size.feet)} ft around,{' '}
                  {corners.length + holes.flat().length} corners
                  {!closed && ', still open'}
                </>
              )}
            </p>
            {fault && (
              <Fault refusal={fault} {...(refusedFile && { title: `${refusedFile} was not taken` })} />
            )}
            <div className="steps-actions">
              <button
                type="button"
                className="main"
                disabled={busy || corners.length < 3 || !closed}
                onClick={() => void measure()}
              >
                {busy ? 'Starting' : 'Measure'}
              </button>
              {!site.ground && !corners.length && (
                <button type="button" disabled={busy} onClick={() => void getGround()}>
                  Get the ground first
                </button>
              )}
              {site.plan && <Back to={`/sites/${site.id}`}>Back to the plan</Back>}
            </div>
            {site.plan && (
              <p className="hint">
                Measuring again starts a new plan from the new result. The present plan and its quotes stay on
                file.
              </p>
            )}
          </>
        )}
      </div>
      <div className="plan-sheet">
        {onFile ? (
          <Suspense fallback={<Waiting what="Laying out the ground" />}>
            <OutlineMap
              key={onFile.id}
              ground={onFile}
              rings={[corners, ...holes]}
              closed={closed}
              editable={!running && holes.length === 0}
              fault={faultAt}
              onCorners={change}
            />
            <p className="ground-credit">
              {onFile.credit}, {onFile.surveyed}
            </p>
          </Suspense>
        ) : (
          <div className="blank-sheet">
            <p>
              {running
                ? job.step
                : site.ground
                  ? 'This outline is not on the ground on file. The ground under it is fetched when the site is measured.'
                  : 'There is no ground on file for this place yet.'}
            </p>
          </div>
        )}
      </div>
    </main>
  );
}

function CornerText({
  text,
  onType,
  fault,
}: {
  text: string;
  onType: (text: string) => void;
  fault: string | null;
}) {
  const id = useId();
  return (
    <div className="field corner-text">
      <label htmlFor={id}>Corners, one to a line: latitude, longitude</label>
      <textarea
        id={id}
        rows={6}
        spellCheck={false}
        value={text}
        aria-invalid={fault ? true : undefined}
        aria-describedby={fault ? `${id}-fault` : undefined}
        onChange={(event) => onType(event.target.value)}
      />
      {fault && (
        <p className="field-fault" id={`${id}-fault`}>
          {fault}
        </p>
      )}
    </div>
  );
}

function Progress({ job }: { job: Job }) {
  const percent = Math.round(job.share * 100);
  return (
    <div className="progress">
      <p id="step-name" role="status">
        {job.step}
      </p>
      <div
        role="progressbar"
        aria-labelledby="step-name"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <span style={{ width: `${percent}%` }} />
      </div>
      <p className="hint">
        {job.kind === 'measure'
          ? 'The slope is read about every 3 feet along the outline, on both sides of the line.'
          : 'The elevation service of the US Geological Survey takes 5 to 60 seconds for a place it has not been asked for before.'}
      </p>
    </div>
  );
}
