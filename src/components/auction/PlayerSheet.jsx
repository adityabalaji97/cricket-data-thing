import React from 'react';
import { Box } from '@mui/material';
import { Link } from 'react-router-dom';
import { colors, fonts } from '../../theme/hindsightDark';
import { getTeamColor, readableOnDark } from '../../utils/teamColors';
import DetailSheet from '../ui/DetailSheet';
import AuctionCard from '../playerProfile/cards/AuctionCard';
import { IPL_SIDES, ROLE_WORD, money, where } from './auctionModel';

// One player from the auction list (AUCTION_PAGE_PLAN.md A4): who he is, his numbers in each scope with the balls behind them,
// his past IPL auctions, then where to go next. No fetch: everything is in the page's one call.

const mono = { fontFamily: fonts.mono, fontVariantNumeric: 'tabular-nums' };
const TEAM_NAME = { CSK: 'Chennai Super Kings', DC: 'Delhi Capitals', GT: 'Gujarat Titans', KKR: 'Kolkata Knight Riders',
  LSG: 'Lucknow Super Giants', MI: 'Mumbai Indians', PBKS: 'Punjab Kings', RCB: 'Royal Challengers Bengaluru',
  RR: 'Rajasthan Royals', SRH: 'Sunrisers Hyderabad' };

const Tile = ({ label, value, hint }) => (
  <Box sx={{ bgcolor: colors.surface2, border: `1px solid ${colors.border}`, borderRadius: '10px', px: 1.25, py: 0.9, minWidth: 0 }}>
    <Box sx={{ fontSize: 11.5, color: colors.textLo, whiteSpace: 'nowrap' }}>{label}</Box>
    <Box sx={{ ...mono, fontSize: 17, fontWeight: 600, color: colors.textHi, lineHeight: 1.25 }}>{value}</Box>
    {hint && <Box sx={{ fontSize: 11, color: colors.textFaint }}>{hint}</Box>}
  </Box>
);

const Grid = ({ children }) => (
  <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 0.75 }}>{children}</Box>
);

const Heading = ({ children, note }) => (
  <Box sx={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 1, mt: 2, mb: 0.75 }}>
    <Box sx={{ ...mono, fontSize: 11.5, letterSpacing: '0.08em', textTransform: 'uppercase', color: colors.textMed }}>{children}</Box>
    {note && <Box sx={{ fontSize: 11.5, color: colors.textFaint }}>{note}</Box>}
  </Box>
);

const fmt = (x) => (x == null ? '–' : Number(x).toLocaleString('en-IN'));
const signed = (x) => `${x > 0 ? '+' : ''}${Number(x).toFixed(1)}`;

function BatTiles({ b }) {
  return (
    <Grid>
      <Tile label="Runs" value={fmt(b.runs)} hint={`${b.inns} inns`} />
      <Tile label="Strike rate" value={b.sr ?? '–'} hint={b.sr == null ? 'under 60 balls' : `${fmt(b.balls)} balls`} />
      <Tile label="Average" value={b.avg ?? '–'} hint={b.avg == null ? `${b.outs} out${b.outs === 1 ? '' : 's'}` : null} />
      {b.bnd_pct != null && <Tile label="Boundary %" value={b.bnd_pct} />}
      {b.dot_pct != null && <Tile label="Dot %" value={b.dot_pct} />}
      <Tile label="Impact" value={signed(b.impact)} hint="runs v average" />
    </Grid>
  );
}

function BowlTiles({ w }) {
  return (
    <Grid>
      <Tile label="Wickets" value={w.wkts} hint={`${fmt(w.balls)} balls`} />
      <Tile label="Economy" value={w.econ != null ? w.econ.toFixed(2) : '–'} hint={w.econ == null ? 'under 60 balls' : null} />
      <Tile label="Dot %" value={w.dot_pct ?? '–'} />
      {w.bpw != null && <Tile label="Balls / wkt" value={w.bpw} />}
      <Tile label="Impact" value={signed(w.impact)} hint="runs v average" />
    </Grid>
  );
}

// Under 60 balls a discipline is a line of counts, not a grid of dashes.
const Counts = ({ k, x }) => (
  <Box sx={{ fontSize: 13, color: colors.textLo, ...mono }}>
    {k === 'bat'
      ? `Batting: ${x.runs} runs off ${x.balls} balls in ${x.inns} inns`
      : `Bowling: ${x.wkts} wkts for ${x.runs} off ${x.balls} balls`}
  </Box>
);

function Scope({ s, role }) {
  if (!s) return null;
  const batFirst = role === 'bat' || role === 'wk' || (role === 'ar' && (s.bat?.balls || 0) >= (s.bowl?.balls || 0));
  const parts = (batFirst ? [['bat', s.bat], ['bowl', s.bowl]] : [['bowl', s.bowl], ['bat', s.bat]]).filter(([, x]) => x);
  const full = parts.filter(([, x]) => x.balls >= 60);
  const small = parts.filter(([, x]) => x.balls < 60);
  const balls = [s.bowl && `${fmt(s.bowl.balls)} bowled`, s.bat && `${fmt(s.bat.balls)} faced`].filter(Boolean).join(' · ');
  const imp = [s.bat && `bat ${signed(s.bat.impact)}`, s.bowl && `ball ${signed(s.bowl.impact)}`].filter(Boolean).join(' · ');
  return (
    <Box>
      <Heading note={balls}>{s.label}</Heading>
      <Box sx={{ fontSize: 12, color: colors.textFaint, mt: -0.25, mb: 0.75, ...mono }}>Impact {imp}</Box>
      {full.map(([k, x], i) => (
        <Box key={k} sx={{ mt: i ? 1 : 0 }}>
          {parts.length > 1 && <Box sx={{ fontSize: 12, color: colors.textLo, mb: 0.5 }}>{k === 'bat' ? 'Batting' : 'Bowling'}</Box>}
          {k === 'bat' ? <BatTiles b={x} /> : <BowlTiles w={x} />}
        </Box>
      ))}
      {small.map(([k, x]) => <Box key={k} sx={{ mt: 1 }}><Counts k={k} x={x} /></Box>)}
    </Box>
  );
}

function Comps({ comps }) {
  if (!comps || comps.length < 2) return null;
  return (
    <Box>
      <Heading>By competition</Heading>
      <Box sx={{ display: 'grid', gridTemplateColumns: '1fr auto auto auto auto', columnGap: 1.5, rowGap: 0.5, ...mono, fontSize: 12.5 }}>
        <Box />
        {['Faced', 'Runs', 'Bowled', 'Wkts'].map((h) => (
          <Box key={h} sx={{ fontFamily: fonts.body, fontSize: 11.5, color: colors.textLo, textAlign: 'right' }}>{h}</Box>
        ))}
        {comps.slice(0, 8).map((c) => (
          <React.Fragment key={c.comp}>
            <Box sx={{ fontFamily: fonts.body, color: colors.textMed, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {c.comp === 'Syed Mushtaq Ali Trophy' ? 'SMAT' : c.comp}
            </Box>
            {[c.bat_balls, c.runs, c.bowl_balls, c.wkts].map((v, i) => (
              <Box key={i} sx={{ textAlign: 'right', color: v ? colors.textHi : colors.textGhost }}>{v || '–'}</Box>
            ))}
          </React.Fragment>
        ))}
      </Box>
    </Box>
  );
}

const PlayerSheet = ({ p, set, onClose }) => {
  if (!p) return null;
  const subtitle = `#${p.sr} · ${set?.label || p.set} · ${money(p.base_lakh)} base`;
  const who = [ROLE_WORD[p.role], p.bat_hand, p.bowl_style, `${p.age}`, where(p)].filter(Boolean).join(' · ');
  return (
    <DetailSheet open onClose={onClose} title={p.name} subtitle={subtitle}>
      <Box sx={{ fontSize: 13.5, color: colors.textMed }}>{who}</Box>
      {p.trait === 'dot40' && (
        <Box sx={{ display: 'inline-block', mt: 1, px: 1, py: 0.25, border: `1px solid ${colors.accent}`, color: colors.accent,
          borderRadius: '999px', fontSize: 12, ...mono }}>
          Pacer with 40%+ dot balls
        </Box>
      )}
      {!p.has_data && (
        <Box sx={{ mt: 2, p: 1.5, borderRadius: '12px', bgcolor: colors.surface2, color: colors.textLo, fontSize: 13.5, lineHeight: 1.45 }}>
          {p.last_played
            ? `No T20s in our data since 2022 (his last was in ${p.last_played}).`
            : 'No senior T20s in our data yet. He may have played state T20 leagues we don’t track.'}
        </Box>
      )}
      {p.lead === 'smat' ? <><Scope s={p.smat} role={p.role} /><Scope s={p.recent} role={p.role} /></>
        : <><Scope s={p.recent} role={p.role} /><Scope s={p.smat} role={p.role} /></>}
      <Comps comps={p.recent?.comps} />
      {p.lots?.length > 0 && <Box sx={{ mt: 2 }}><AuctionCard player={p.db_name || p.name} lots={p.lots} /></Box>}
      <Heading>Team pages</Heading>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
        {IPL_SIDES.map((t) => {
          const c = readableOnDark(getTeamColor(TEAM_NAME[t]) || colors.textLo);
          return (
            <Box key={t} component={Link} to={`/team?team=${encodeURIComponent(TEAM_NAME[t])}#fits`}
              sx={{ ...mono, fontSize: 12.5, minWidth: 48, minHeight: 32, display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
                px: 1, borderRadius: '8px', border: `1px solid ${c}`, color: c, textDecoration: 'none' }}>
              {t}
            </Box>
          );
        })}
      </Box>
      <Box sx={{ fontSize: 11.5, color: colors.textFaint, mt: 0.75 }}>Each side’s gaps, on its team page.</Box>
      {p.db_name && p.has_data && (
        <Box component={Link} to={`/player?name=${encodeURIComponent(p.db_name)}`}
          sx={{ display: 'flex', alignItems: 'center', justifyContent: 'center', mt: 2, minHeight: 44, borderRadius: '10px',
            border: `1px solid ${colors.borderStrong}`, color: colors.textHi, textDecoration: 'none', fontWeight: 600, fontSize: 14 }}>
          Full profile ›
        </Box>
      )}
    </DetailSheet>
  );
};

export default PlayerSheet;
