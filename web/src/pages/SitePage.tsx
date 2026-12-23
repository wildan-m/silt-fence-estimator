import { lazy, Suspense } from 'react';
import { Navigate, useParams } from 'react-router';

import { api } from '../desk/api';
import { useLoad, usePageTitle } from '../desk/useLoad';
import { Back, Blank, Fault, Waiting } from '../parts/parts';

const Workbench = lazy(() => import('./Workbench'));

export default function SitePage() {
  const id = Number(useParams().id);
  const { data: site, refusal, reload } = useLoad(`site ${id}`, () => api.site(id));
  const { data: prices } = useLoad('prices', api.prices);
  usePageTitle(site?.name ?? 'Site');

  if (refusal && !site) {
    return (
      <Blank title="The site cannot be shown">
        <Fault refusal={refusal} retry={reload} />
        <Back to="/">To the list of sites</Back>
      </Blank>
    );
  }
  if (!site) return <Waiting what="Getting the site plan" />;
  if (!site.plan || !site.result || !site.ground) return <Navigate to={`/sites/${id}/outline`} replace />;
  return (
    <Suspense fallback={<Waiting what="Laying out the site plan" />}>
      <Workbench
        key={site.plan.measurement_id}
        site={site}
        plan={site.plan}
        result={site.result}
        ground={site.ground}
        book={prices?.book ?? null}
        onReload={reload}
      />
    </Suspense>
  );
}
