import '@fontsource/barlow-condensed/latin-500.css';
import '@fontsource/barlow-condensed/latin-600.css';
import '@fontsource/barlow-condensed/latin-700.css';
import '@fontsource/barlow-semi-condensed/latin-400.css';
import '@fontsource/barlow-semi-condensed/latin-600.css';
import './styles/base.css';
import './styles/map.css';
import './styles/pages.css';

import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { createBrowserRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';

import { Broken, Missing, Office } from './Office';
import AccuracyPage from './pages/AccuracyPage';
import NewSitePage from './pages/NewSitePage';
import OutlinePage from './pages/OutlinePage';
import PricesPage from './pages/PricesPage';
import PublicQuotePage from './pages/PublicQuotePage';
import QuotePage from './pages/QuotePage';
import SignInPage from './pages/SignInPage';
import SitePage from './pages/SitePage';
import SitesPage from './pages/SitesPage';

const router = createBrowserRouter([
  { path: '/sign-in', element: <SignInPage />, errorElement: <Broken /> },
  { path: '/q/:token', element: <PublicQuotePage />, errorElement: <Broken /> },
  {
    path: '/',
    element: <Office />,
    errorElement: <Broken />,
    children: [
      { index: true, element: <SitesPage /> },
      { path: 'sites/new', element: <NewSitePage /> },
      { path: 'sites/:id', element: <SitePage /> },
      { path: 'sites/:id/outline', element: <OutlinePage /> },
      { path: 'sites/:id/quote', element: <QuotePage /> },
      { path: 'prices', element: <PricesPage /> },
      { path: 'accuracy', element: <AccuracyPage /> },
      { path: '*', element: <Missing /> },
    ],
  },
]);

const root = document.getElementById('root');
if (!root) throw new Error('the page has no root');
createRoot(root).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
);
