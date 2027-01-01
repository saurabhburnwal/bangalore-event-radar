# Bangalore Event Radar

Schedules checks of Luma, Meetup, Unstop, Devfolio, Devpost, HackerEarth, Google Developer Groups, Hasgeek, Hackbriven, FOSS United, ReliefWeb, dev.events, MLH, Reskilll and Hack2skill every 30 minutes
for online tech events and tech events with an in-person location in Bangalore, including hybrid events. The radar sends these Telegram updates and publishes a discovery & database website at https://bangalore-event-radar.vercel.app (Vercel deploys it on every commit to `main`).

- **🏢 Office visits, right away** — anything that gets you inside a tech giant's office (Google, Microsoft,
  Atlassian, IBM…): held there, a hackathon finale there, an office visit as the prize,
  or an in-person event the company itself organises. These also stay listed at the top of every digest until
  they happen.
- **Right away** — hackathons with an internship / PPI / PPO prize, DevFests, hackathons with
  ₹1 lakh+ in prizes, and anything relevant that is **filling fast** (one follow-up when spots run low).
- **In a 09:00 digest** — every other relevant tech event, grouped into Hackathons / Big-tech &
  networking / Other / Online, plus registrations closing within 72 hours and optional annual reminders.
  A separate **Paid volunteering** section includes local or online volunteer roles when a listing explicitly
  offers payment, including non-tech events. ReliefWeb adds a volunteer jobs RSS search, and FOSS United adds its upcoming-events feed.

Hackathons are kept if **the minimum team size is four or less**, including events that require three or four people. Unstop,
Devfolio and Hackbriven list team sizes; for other sites the description is checked ("teams of 3–4"), and if
it says nothing the event is kept and tagged *team size not listed*.

The radar accepts confirmed online-only events from any city. In-person and hybrid events need a Bangalore city or venue in the listing.

It runs free on GitHub Actions, so it keeps working while your laptop is off.

## Setup (one time, ~3 minutes)

1. **Create the bot.** In Telegram, open **@BotFather** → `/newbot` → pick a name and a username ending in `bot`.
   It replies with a token like `123456789:AAH…`.
2. **Connect it** (from this folder, in a real terminal):
   ```sh
   python -m venv .venv && .venv/bin/pip install -r requirements.txt   # first time only
   .venv/bin/python -m radar setup
   ```
   Paste the token when asked (it's hidden), open your bot's private chat, and press **Start** if prompted.
   Send the pairing code shown in the terminal. The command verifies your chat, saves both as GitHub repo secrets
   (needs `gh`, logged in), and sends you a confirmation message.
   The token never touches your shell history.
3. **Turn the checks on:**
   ```sh
   gh workflow enable poll.yml && gh workflow enable digest.yml
   gh workflow run poll.yml
   ```
   The first run sends one "what's open right now" summary; after that you only hear about new things.

## Tuning

Everything is in [`config.yaml`](config.yaml): the Bangalore area names, big-tech list, prize thresholds,
keyword lists, which GDG chapters and Luma calendars to follow, and optional annual reminders. Edit it,
push, and the next run uses it. The `tests` workflow checks your edit didn't break anything.

Set `mode: quiet` under `alerts` in `config.yaml` to mute routine Telegram alerts and the 09:00 digest.
Desk and source health updates continue as usual. A new office visit at a tech giant still alerts at once,
also when its venue is revealed later. After the silent first poll, each poll sends at most one last call for
office visits and internship or job offers (`ppi`) closing within 24 hours. Last calls skip events
with a known fee, including charges for later rounds. Immediate office visit alerts still apply.
It lists up to five deadlines in IST, earliest first, and counts the rest. Each event counts once.
Switch back to `mode: normal` (the default) to resume routine alerts.

Useful switches:

| Want | Change |
|---|---|
| A different team size | `my_team_size` (you enter solo or in a team of this many) |
| More/fewer companies counted as tech giants | `big_tech` |
| More/fewer "filling fast" | `filling_spots` |
| Follow a Luma community | add its `cal-…` id under `sources.luma.calendars` |
| Silence a kind of event | add a word to `deny_keywords` |

## Google Alerts for sites that forbid automated reading

Internshala, Indeed, Apna, GrowthX, DoraHacks, HackQuest, lablab.ai and My Event Mitra forbid scraping, so the radar
reads only the links Google Alerts finds. Create one alert per query below, with **How many** set to *All results* and
**Deliver to** set to *RSS feed*:

| Site | Alert query |
| --- | --- |
| My Event Mitra | `site:myeventmitra.co.in/events Bengaluru "Daily Pay"` |
| Internshala | `site:internshala.com/competitions (Bengaluru OR Bangalore) hackathon` |
| Indeed | `site:in.indeed.com (Bengaluru OR Bangalore) (event OR promoter OR usher OR exhibition) ("per day" OR "per hour")` |
| Apna | `site:apna.co/job (Bengaluru OR Bangalore) (event OR promoter OR usher OR exhibition)` |
| GrowthX | `site:growthx.club/events (Bengaluru OR Bangalore)` |
| DoraHacks | `site:dorahacks.io/hackathon (Bengaluru OR Bangalore OR India)` |
| HackQuest | `site:hackquest.io/hackathons (Bengaluru OR Bangalore OR India)` |
| lablab.ai | `site:lablab.ai/event (Bengaluru OR Bangalore OR India)` |

Add a `site:devpost.com` alert the same way if you want Devpost hackathons reached through alerts too.

1. Copy the addresses from the RSS icons next to the alerts at [Google Alerts](https://www.google.com/alerts).
2. Run `gh secret set GOOGLE_ALERT_FEEDS` in this repository and paste all the addresses, separated by a space, at the prompt.
3. Run `gh workflow run poll.yml --ref main` for the first check. Subsequent polls check the feeds on the regular schedule.

The radar sends new matches as Telegram leads to verify. Search snippets must mention Bengaluru or an online hackathon,
and My Event Mitra listings (event-staff jobs or volunteering) must show Bengaluru and a pay offer such as "Daily Pay: ₹750". Hackathons with a stated minimum above your configured
team size are skipped. Lead messages ask you to check availability and the remaining details on the event page.
The feed URLs stay in the GitHub secret. Alongside delivery hashes and dates, the public state also stores each
paid gig's title, link, pay line and first-seen date for 7 days. The site shows these details as unverified leads.

## Reliable schedule

GitHub treats the `cron` in `poll.yml` as best effort and starts far fewer runs than asked (about 2 a day when
asked for 144 in December 2026). Runs started with `workflow_dispatch` are not throttled that way, so an outside timer starts the poll
every 30 minutes. The built-in schedule stays as a backup, every 3 hours, and runs queue in the `radar` group, so two never overlap.
Every poll commits to `main` and Vercel deploys each commit, so keep the total well under its 100 deployments a day.
The first poll after 09:00 IST also sends the daily digest. The site loads the newest `state/catalog.json` from this repository on
every visit, so it needs no rebuild after a poll.

1. Create a token at [GitHub fine-grained tokens](https://github.com/settings/personal-access-tokens/new): repository access
   **Only select repositories** → this repository, repository permission **Actions: Read and write**, the longest expiry offered.
   Note the expiry date, because the timer stops working after it.
2. Create a free account at [cron-job.org](https://cron-job.org) and add a cron job:
   - URL: `https://api.github.com/repos/saurabhburnwal/bangalore-event-radar/actions/workflows/poll.yml/dispatches`
   - Schedule: every 30 minutes
   - Request method: `POST`, request body: `{"ref":"main"}`
   - Headers: `Authorization: Bearer <your token>`, `Accept: application/vnd.github+json`,
     `X-GitHub-Api-Version: 2022-11-28`, `Content-Type: application/json`
   - Treat only response code `204` as success, and turn on failure notifications.
3. Use **Test run** in cron-job.org. A new `poll` run appears under the Actions tab within seconds.

## Commands

```sh
python -m radar run --dry-run      # fetch everything, print what would be sent, change nothing
python -m radar run --dry-run -v   # …including what was ignored and why
python -m radar digest --dry-run   # preview tomorrow's digest
python -m radar web --serve        # build and preview the discovery & database web UI locally
python -m radar test-notify        # send a sample alert to your phone
python -m pytest -q
node --test tests/*.mjs
```

## How it works

- `radar/sources/` — one reader per site. Luma, Unstop, Hackbriven and Hack2skill have JSON APIs; Meetup, Devfolio,
  GDG and MLH embed their data in the page; Hasgeek, dev.events and Reskilll are read from their HTML or JSON-LD. Devfolio's city and team size, GDG's venue
  and Unstop's round details come from each event's own page. Devfolio and GDG refresh their cached details
  every six hours. Unstop reads new or edited hackathons, up to 40 details per poll including up to five
  online events. Failed detail reads are eligible for retry.
- `radar/eligibility.py` — team sizes read from text, and whether an online round decides who goes on to the
  in-person part.
- `radar/score.py` — keyword rules from `config.yaml` decide instant / digest / ignore, with a reason for each.
- `radar/runner.py` — de-duplicates events listed on several sites, remembers what was already sent in
  `state/seen.json` (committed back by the workflow), and warns you after a site fails six polls in a row by default.

## Public catalog

In `state/catalog.json`, each event includes the following fields. Readers of older catalogs can
default missing counts and timestamps to `null`, missing text to `""`, and missing arrays to `[]`.

| Field | Meaning |
|---|---|
| `entrants` | Largest positive count reported for this event in the latest poll that saw it. Includes registrations, participants, Luma guests and Meetup RSVPs. Zero or missing counts become `null` because registration may happen elsewhere. |
| `entrants_at` | ISO timestamp of the first observation of the current count. A change, including a change to or from `null`, starts a new timestamp. Unchanged counts and missed polls leave it intact. Counts never trigger alerts. |
| `fee` | Required payment at any round, formatted like `₹499`, `from ₹500`, or `paid` when the amount is unknown. Empty means free or unconfirmed. Structured amounts take precedence over descriptions, rounds and perks. |
| `fee_note` | Supporting sentence from the listing, up to 160 characters, or empty when there is no text evidence. |

### Software jobs and internships

The top-level `jobs` array contains up to 200 remote or Bengaluru openings in software, web, apps,
data, AI, cloud, DevOps, automation and QA. The radar reads Unstop internships and jobs plus the
Greenhouse, Lever, Ashby and SmartRecruiters boards in `jobs.boards`. Use a list of public account
IDs for Greenhouse and SmartRecruiters. Lever and Ashby accept a mapping from the exact board
identifier to the employer name. Preserve case in board IDs. Company boards contribute internships
and entry-level roles in India. Skip explicit minimums of three or more years on company boards.
Location matching uses `location.aliases`.

The catalog shows internships first, then jobs, newest first within each group. Feeds take turns
when openings share a first-seen date. Cross-site copies are matched by application link or by
employer and title. The 200-opening limit applies only to the catalog. The radar keeps the original
first-seen dates and cached details of all live openings.

| Fields | Meaning |
|---|---|
| `id`, `title`, `company` | Source-qualified listing ID, role and employer. Board IDs include the board slug. |
| `url`, `apply_url` | Listing and application links. An unknown application link is empty. |
| `kind`, `mode`, `place` | `internship` or `job`, work mode (`remote`, `office`, `hybrid` or empty), and listed cities. |
| `paid`, `pay_min`, `pay_max` | Paid status (`true`, `false` or `null`) and disclosed monthly bounds in INR. Annual amounts are divided by 12. Hidden or unknown amounts are `null`. |
| `exp_min`, `audience`, `batch` | Minimum years of experience or `null`, audience labels in the source's words, and explicitly named graduation years. |
| `fee`, `fee_note` | Required candidate payments such as registration, training or a security deposit, using the event fee format. |
| `closes`, `entrants`, `first_seen` | ISO deadline or `null`, positive applicant count or `null`, and the first observation date in IST. |
| `summary`, `requirements` | Plain text excerpts of up to 400 and 1,200 characters respectively. |

After saving events, `radar/jobs.py` checks the providers independently, using one sequential
client per service. Each provider has a 60-second deadline. Company board providers also have an
80-request limit per poll, including detail pages. Larger configurations run providers in parallel.
The next poll resumes unfinished pages and details in `state/seen.json`. Each provider begins a
new sweep at most once per hour. A provider deadline or rate limit defers a request once, then leaves it for
the next sweep. Unstop and Greenhouse need a successful detail read. External Unstop applications
also need a valid link. SmartRecruiters uses public India listings from the past 120 days and
requires a matching, active public detail with a description or qualifications before publication.

Closed jobs disappear immediately. Removing a board from configuration drops its openings at the
next sweep. Otherwise a job must be absent from complete listings of its own feed at least a day
apart before removal. Incomplete reads never establish absence. Jobs and job source failures
produce no Telegram messages.

## Limits

- Events announced only on LinkedIn, X, Instagram or WhatsApp groups aren't covered.
- Discovery has no fixed date cutoff. It depends on which future listings the feeds expose.
- Luma reads up to five pages of the city feed and of each configured community calendar, plus the Bengaluru AI and Tech category listings. Unstop reads up to 10 pages of 30 open hackathons. Hackbriven reads one page of up to 50 listings per phase across its upcoming and ongoing feeds. A feed can return fewer listings.
- GitHub can delay or drop scheduled runs. Manually run the `poll` workflow on the default branch for an on-demand check.
- Yearly-program dates are approximate; update them in config once the official dates are out.

## Poll coverage

[View feed status on GitHub](state/status.md) for the last usable check, per-feed freshness, hourly coverage, and longest gap as of the latest poll. For live freshness, [download the dashboard](https://github.com/saurabhburnwal/bangalore-event-radar/releases/download/feed-status/radar-status.html) and open it in a browser. It fetches data directly from GitHub and marks feeds stale after 60 minutes even when the workflows are idle. Quiet hours appear here. After the first 168 completed hours, the next poll publishes a first-week coverage review linked from the status snapshot.

Both GitHub workflows can catch up overdue work. The digest workflow polls first if the last usable check is at least an hour old. The first workflow after 09:00 IST sends any due digest once per day and resumes interrupted deliveries. Open the poll workflow and select **Run workflow** for an immediate check.

A partial feed means one or more listing pages failed. Events from readable pages still reach scoring and the next poll retries the configured pages. Counts on the status page describe listings before cross-site de-duplication.

Previously instant-alerted events can trigger one correction when a confirmed venue moves, registration closes earlier, or the organizer explicitly reports cancellation. Missing listings and unconfirmed fields do not trigger corrections. Some feeds remove cancelled events without publishing a cancellation signal.
