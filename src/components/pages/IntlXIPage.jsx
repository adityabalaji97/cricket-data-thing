import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';

// /pick-xi is now the team page's The XI card (GET /intl-xi, services/intl_xi.py): old links land there, on the last XI, with the slot's sheet up.
const IntlXIPage = () => {
  const location = useLocation();
  const q = new URLSearchParams(location.search);
  const t = new URLSearchParams({ team: q.get('team') || 'India', xi: 'last' });
  if (q.get('slot')) t.set('slot', q.get('slot'));
  return <Navigate to={`/team?${t.toString()}`} replace />;
};

export default IntlXIPage;
