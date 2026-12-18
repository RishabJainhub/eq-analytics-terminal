# 🧪 Private Pilot Guide

How to run the terminal as a private pilot for family and friends: personal access codes, a live forecast track record, and feedback, all stored in a **private** repository.

Without this setup the app runs in **demo mode**: open to anyone, with pilot data kept only in temporary local files.

## What the pilot adds
| Feature | What it does |
| :-- | :-- |
| Access codes | Every person gets their own code; the app shows nothing until one is entered and the disclaimer is accepted. Only SHA-256 hashes are stored. |
| Live track record | `scripts/daily_run.py` records every gold, silver and India forecast (1 day to 1 month) in the CME daily break (17:00–18:00 New York) and scores them once the outcome is known. The app shows how often real prices landed inside the forecast ranges. |
| Feedback | An in-app form saves ratings and comments with the user's name. |
| Usage log | Each sign-in is recorded (user and time). |
| System status | A panel at the bottom shows access control, storage, the last daily run and its errors. |
| Admin-only reset | In pilot mode only admins see "Clear Database". |
| Failure alerts | If the daily job fails, GitHub emails the repository owner. |

## One-time setup (about 20 minutes)

### 1. Deploy the latest version
Merge the pull request into `main`. In Streamlit Community Cloud, open the app's **Settings → General** and choose Python 3.11 or newer.

### 2. Create a private data repository
On GitHub, create a new **private** repository, for example `nexus-pilot-data`, and tick **Add a README** so it has a `main` branch. Pilot data must not go into `eq-analytics-terminal`, which is public.

### 3. Create a token for that repository only
GitHub → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**:
- Repository access: **Only select repositories** → `nexus-pilot-data`
- Permissions → Repository permissions → **Contents: Read and write**
- Expiration: 90 days (put a reminder in your calendar; when it expires the status panel and the daily job show errors)

### 4. Generate access codes
```bash
python scripts/make_access_code.py rishab mom dad
```
It prints a code for each person (shown once) and the `[access]` lines with hashes. Send each person their code privately.

### 5. Add Streamlit secrets
Streamlit Cloud → your app → **Settings → Secrets**. Keep your existing `HF_TOKEN` line and add:
```toml
[access]
rishab = "<hash printed by make_access_code.py>"
mom = "<hash>"
dad = "<hash>"

[pilot]
admins = ["rishab"]

[storage]
repo = "RishabJainhub/nexus-pilot-data"
token = "github_pat_..."
branch = "main"
```
Save. The app restarts and asks for a code.

### 6. Turn on the daily forecast job
In the **eq-analytics-terminal** repository → **Settings → Secrets and variables → Actions → New repository secret**:
- `NEXUS_DATA_REPO` = `RishabJainhub/nexus-pilot-data`
- `NEXUS_DATA_TOKEN` = the same token

Then **Actions → Daily pilot forecasts → Run workflow** once to check it works. Afterwards it runs every weekday by itself. The job's log shows only counts, never forecasts, because logs of a public repository are public.

### 7. Check
Sign in with your own code and open **⚙️ System status** at the bottom of the page. It should show access control on, the private store, and the daily run time.

## Inviting people
Suggested message:

> I've built a market analysis tool and I'd like your honest feedback. Open <app link> and enter your code: `xxxx-xxxx-xxxx`.
> It shows likely price **ranges** for gold, silver, NIFTY and more, and how often past ranges were right. It does **not** tell you what to buy or sell. Please use **💬 Send feedback** at the bottom.

To remove someone, delete their line from `[access]`. To add someone, run `make_access_code.py` again and add the new line.

## Reading the results
Everything lives in the private data repository; every change is a commit, so it's timestamped and can't be edited silently:
- `ledger/YYYY-MM.jsonl`: every forecast as recorded, before its outcome
- `track_record.json`: live scores (also shown in the app)
- `feedback/YYYY-MM.jsonl`: feedback with name, rating and text
- `usage/YYYY-MM.jsonl`: sign-ins

Judge the track record after a few months. Calibrated ranges contain the outcome about 50% / 80% / 90% of the time. With only a few dozen matured forecasts these numbers are noisy.

## Limits to be aware of
- **Data source:** Yahoo Finance data is for personal, non-commercial use. Keep the pilot private and free. A paid or public product needs a licensed data feed.
- **Not investment advice:** keep the pilot to people you know, and don't charge for it. Get legal advice (SEBI research-analyst rules) before any public or paid launch.
- **AI briefs** are written by an 8B model and are not checked against filings. Treat their numbers as unverified.
- **Streamlit Community Cloud** sleeps when idle (first load can take a minute) and has no uptime guarantee.
- **The shared company database** (analysed companies) is local to the app and resets when Streamlit restarts it. Forecast data in the private repository is unaffected.
