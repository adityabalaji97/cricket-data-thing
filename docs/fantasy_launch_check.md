# Fantasy launch check

FANTASY_PLAN.md F9, run on the night of 22 December 2026, on the code of F1-F8 plus this branch. The game opens 1 January 2027.

| Plan's check | Result |
|---|---|
| Existing T20 output unchanged | **Yes, apart from the approved wides change.** Against `main` before any fantasy work, 18 of 19 golden responses are identical; the scorecard's bowling Impact and WPA changed on purpose. `regression_snapshot.py check` still reports six failures because those saved files date from October. |
| Two accounts never see each other's private data, back button included | **Yes.** `tests/test_accounts.py`, `test_fantasy_teams.py`, `test_fantasy_leagues.py`; the back button in Chrome and `AccountPage.test.jsx`. |
| The rules can't be beaten by calling the API directly | **Yes, for everything tried.** Illegal 11s, prices from the browser, late captains, reordering after a match has begun, extra transfers, other people's leagues, requests from another site: all refused (`tests/test_fantasy_*.py`). |
| Nightly job finished before 06:00 IST three nights running | **No.** See below. |
| Players who share a name stay separate | **Yes.** Three shared names in the live list, each shown with his side; no two entries look alike. |
| Every screen at 390px, by keyboard, with reduced motion | **390px: yes,** checked in Chrome with no sideways scroll and 44px targets. **Keyboard:** every control is a native button, link or field with a visible focus ring; not walked through by hand. **Reduced motion:** the fantasy screens add no animation. |

Also checked:

- **Scores:** `scripts/replay_fantasy.py` replays past months with made-up people; every total matches a separate calculation.
- **Speed:** a league of 100 people at the end of a full year takes 0.5 s on a laptop.
- **Start times:** ESPN listed all 580 counted matches of 2026.
- **Privacy:** invite codes are kept out of page-view counts, ours and Vercel's.

## The nightly job is late

It is set for 01:47 IST, but GitHub starts it late: by 3 to 6 hours on six of the last eight nights, and by 13 and 19 hours on
15 and 16 December. It finished between 05:23 and 08:15 IST on those six, and at 22:08 and 15:16 on the other two. Nothing in
the game depends on 06:00: start times are loaded two weeks ahead, so captain locks don't wait for it. Scores simply arrive later, and the site says "every morning". To make it punctual, something other
than GitHub's scheduler has to start it, such as Heroku Scheduler calling the workflow. That needs a GitHub token stored on
Heroku, so it is the owner's decision.

## Before opening

1. Merge and deploy F7 and F8, with migration 047 applied **first**.
2. Run `scripts/sync_fantasy_fixtures.py` on production once.
3. In Google Cloud Console, move the consent screen from Testing to published, or only listed test users can sign in.
4. Replace the Google client secret that was pasted into a chat, if that hasn't been done.
5. On a real phone: open an invite link from WhatsApp, join, pick, save, and set a captain.
6. Merge the pull request that adds Fantasy to the menu.
