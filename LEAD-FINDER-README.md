# Velox AI — Google Maps Lead Finder

## What it does
Finds businesses on Google Maps that are **well-rated but have no website**, and
writes them to a Google Sheet for **manual review**. It sends no messages — the
outreach step is deliberately not automated.

## Why "no website" alone is a weak signal
A 4.5★ business with no website usually means it's thriving on referrals and
WhatsApp — they feel no pain. Expect a low reply rate. The stronger play is a
free audit ("I made you a quick video of what your competitors have that you
don't"), not "do you need a website?".

## Flow
```
Start Lead Search
  → Search Config            (MIN_RATING, MIN_REVIEWS, SPREADSHEET_ID)
  → Expand to Queries        (6 categories × 10 areas = 60 queries)
  → Places Text Search       (Places API v1, 20 results each)
  → Normalize Results        (flatten to 1 item per place)
  → Loop Places              (batchSize 1)
     └─ loop body → Fetch Place Details  (this is where websiteUri appears)
     └─ done      → Filter Qualified    (rating/review/website rules)
  → Write to Google Sheet
```

Places API Text Search caps at 60 results per query and does **not** return
`websiteUri` — that only comes from the per-place Details call. That's why the
loop exists.

## Setup (2 things)

### 1. Google Places API key
1. https://console.cloud.google.com → create a project
2. Enable **Places API (New)**
3. Credentials → Create Credentials → **API key**
4. Restrict it to Places API for safety

Then in n8n, the two HTTP Request nodes read it from
`={{ $env.PLACES_API_KEY }}`. Add it as a variable:
**n8n → Settings → Variables → `PLACES_API_KEY`**, or set it in the container
env. Restart n8n after adding.

### 2. Google Sheet
Create a spreadsheet with a tab named **`Leads`**, then put its ID into the
**Search Config** node's `SPREADSHEET_ID` field.
Sheet ID is the long string in the URL:
`https://docs.google.com/spreadsheets/d/<THIS_PART>/edit`

The sheet needs a header row matching the columns in the Write node:
`business_name, category, area, rating, reviews_count, phone, address, website,
has_website, social_only, maps_url, place_id, lead_score, status, found_at`

## Tuning
Edit **Search Config** (MIN_RATING / MIN_REVIEWS) and **Expand to Queries**
(the `categories` and `areas` arrays). Gulf areas (Riyadh, Jeddah, Dubai,
Kuwait City, Doha) are already easy to add to `areas`.

## Cost
$200/month free credit ≈ 5,000 Places calls. A full 60-query sweep with details
is ~1,700 calls, so a full sweep is well inside free.
