import { apiQuery, bySquads, matchupHref, matchupOfQuery, readAsk } from '../matchupLinks';

const CSK = 'Chennai Super Kings'; const MI = 'Mumbai Indians';
describe('a matchup’s address', () => {
  test('goes round, defaults left out', () => {
    const ask = { format: 'TEST', bat: 'Steven Smith', bowl_team: 'New Zealand', country: 'New Zealand' };
    expect(readAsk(matchupHref(ask).split('?')[1])).toEqual(ask); expect(matchupHref({ format: 'T20', bat: 'A B' })).toBe('/matchups?bat=A+B'); expect(matchupHref()).toBe('/matchups'); expect(readAsk('?format=HUNDRED').format).toBe('T20');
  });
  test('two IPL sides open on today’s squads, and their own games are one word away', () => {
    const ask = { format: 'T20', bat_team: CSK, bowl_team: MI }; expect(bySquads(ask)).toBe(true); expect(apiQuery(ask)).toContain('squads=true');
    expect(apiQuery({ ...ask, squads: '0' })).toContain('league=IPL'); expect(apiQuery({ ...ask, squads: '0' })).not.toContain('squads'); expect(bySquads({ ...ask, bat: 'X', bowl: 'Y' })).toBe(false); expect(apiQuery({ ...ask, bat: 'X', bowl: 'Y' })).toBe('format=T20&bat=X&bowl=Y&league=IPL'); expect(bySquads({ ...ask, format: 'ODI' })).toBe(false);
  });
});

describe('a question that is a matchup', () => {
  test('two sides, in the filters’ own words', () => {
    expect(matchupOfQuery({ batters: ['Rohit Sharma'], bowl_kind: ['pace bowler'], length: ['SHORT'] }, 'ODI')).toMatchObject({ bat: 'Rohit Sharma', bowl_type: 'pace', length: 'SHORT', format: 'ODI' });
    expect(matchupOfQuery({ batting_teams: ['India'], bowling_teams: ['Australia'], dimension_filters: ['country:eq:India'], start_date: '2015-01-01' }, 'TEST')).toMatchObject({ bat_team: 'India', bowl_team: 'Australia', country: 'India', since: '2015' });
    expect(matchupOfQuery({ batters: ['V Kohli'], bowl_style: ['RF', 'RFM', 'RM'] })).toMatchObject({ bowl_type: 'rap' }); expect(matchupOfQuery({ batting_teams: [CSK], bowling_teams: [MI], leagues: ['IPL'] })).toMatchObject({ squads: '0', league: 'IPL' });
  });
  test('not one side, nor anything a matchup would silently drop', () => {
    expect(matchupOfQuery({ batters: ['V Kohli'] })).toBeNull(); expect(matchupOfQuery({ bowlers: ['X'] })).toBeNull();
    [{ over_max: 5 }, { venue: 'Eden Gardens' }, { start_date: '2024-03-01' }, { innings: 1 }, { bowl_style: ['SLA', 'OB'] }, { batters: ['A', 'B'] }, { dimension_filters: ['home_away:eq:home'] }].forEach((more) => expect(matchupOfQuery({ batters: ['V Kohli'], bowlers: ['X'], ...more })).toBeNull());
  });
});
