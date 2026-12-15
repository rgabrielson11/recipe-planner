# Recipe Planner — Changelog

## Patch 162: a stale page can't undo changes made on another device

### Bug
Confirm saves the week as exactly the list on the page. A planner left open
on a second device still had a meal that was removed elsewhere, so confirming
there put the removed meal back (and back on Mealie's meal plan).

### Fix
- Confirm now sends the week as the page last loaded it
  (`expected_recipe_ids`). If the saved week changed since, the server saves
  nothing and returns **409** with the current list.
- The page then reloads the week, keeps any meals picked on it this session,
  drops meals removed elsewhere, and asks you to check and confirm again.
- After a successful confirm the page refreshes its copy of the week, so a
  second confirm from the same page isn't refused.
- Clients that don't send `expected_recipe_ids` keep the old behavior.

---

## Patch 161: remove a meal from the week

- **Planner → Select Week**: each locked-in meal has **✕ Remove** (asks
  first). **Confirm** step: each meal has **✕ Remove** too; a meal that was
  only picked this session is just deselected, a saved one is removed.
- Removing a meal (here or Past Meals' "Didn't make") now also deletes its
  entry from **Mealie's meal plan** for that week, not just the planner's.
- The shopping list is cleared so it's rebuilt without the removed meal.

---

## Patch 160: import re-links planner entries to the new Mealie copy

Saving an import that matched an existing planner entry by its link kept the
entry's old Mealie slug, so after deleting a recipe in Mealie and importing it
again the planner pointed at the deleted copy. It now updates the slug.

---

## Patch 159: recipe import keeps step and ingredient sections

The importer now keeps a recipe's structure instead of flattening it:

- **Step titles**: labels like "Make the sauce:" or "Bake:" become step
  titles (in Mealie they show as headings above the step). Works for page
  layouts, JSON-LD `HowToSection`s, inline "Title: text" steps, and the
  local-AI fallback.
- **Tips/notes** ("Tip: …") are folded into the step before instead of
  being steps of their own; "Step 1:" prefixes are removed; a closing
  sign-off ("Every bite is bursting…") is dropped.
- **Saving**: new imports and "Replace it with this version" write the step
  titles to Mealie (ingredient sections were already kept).
- **Import page**: the Steps box uses `## Title` lines, like Ingredients.
- **Printed recipes**: ingredient sections ("For the sauce") and step titles
  now appear as headings on single-recipe and Print All Recipes printouts.
- Fix: "Replace it with this version" failed with "Recipe already exists"
  on a duplicate (Mealie names it "… (1)" and rebuilds the slug from the
  name); it now keeps the existing name in that case.

---

## Patch 158: printing works again on iOS

iOS Safari only opens the print dialog during a fresh tap. **Print All
Recipes** downloads every recipe before printing, so by then the tap had
expired and `window.print()` was silently ignored. `printHtml` now checks
`navigator.userActivation`: if the tap is still fresh it prints immediately
(as before); if not, it shows a **Ready to print — 🖨️ Print** prompt, and
tapping it opens the print dialog. Verified with WebKit iPhone emulation.

---

## Patch 157: adding from Recipe Search / Past Meals no longer wipes the week

### Bug
`POST /meal-plan/history/add` (used by Recipe Search and Past Meals) called
the Confirm step's save, which deletes the week's selections and un-rated
meal-plan entries before saving. Adding one recipe therefore replaced the
whole week with just that recipe (and lost servings overrides).

### Fix
Shared logic moved to `_save_selections(..., replace)`.
- Confirm (`POST /selections`) keeps replace semantics.
- `/history/add` now adds: recipes already planned that week are kept,
  only new recipes get a selection + meal-plan entry, and re-adding a planned
  recipe just updates its servings. Mealie import / Mealie meal-plan entries
  run only for the newly added recipes.

---

## Patch 156: printed Pantry Check no longer says "on hand"

The printed shopping list's Pantry Check section had a "✓ on hand" column on
every row — wrong on a list you take to check the pantry. Removed; rows show
the item and amount only.

---

## Patch 155: clearer Pantry Check wording

On the shopping list's Pantry Check, each item showed
"✓ on hand · + Add to buy list", which read as if the item had already been
confirmed in the pantry. It now shows just **+ Add to shopping list**
(and **✕ Remove from shopping list** once added). The Settings staples note
says "shopping list" too, so the app uses one name for the list.

---

## Patch 154: Send Shopping List to Mealie (replaces Home Assistant push); printing opens the print dialog

**Send Shopping List**
- The Shopping List step's button is now **🛒 Send Shopping List** and sends
  the week's items to a Mealie shopping list instead of a Home Assistant todo
  list (the Mealie iOS app syncs that list to Reminders).
- Items are plain text, e.g. "Chicken breast (1.5 lb)", with a Mealie label
  (aisle) when the food or section has one. Pantry-check additions included.
- Appends only: nothing on the Mealie list is removed. Items already on the
  list and not checked off are skipped (matched by name, ignoring quantities,
  units and plurals — "Chicken Breast-1.5 lbs" = "chicken breast"; "red onion"
  does not hide "onion"), so re-sending doesn't duplicate. Items are tagged `extras.recipe_planner_week`.
- Settings → Preferences: the Home Assistant section is replaced by a Mealie
  list picker. Default is the list named "Groceries".
  New column `preferences.mealie_shopping_list_id`;
  `GET /api/config/mealie-shopping-lists`.

**Printing**
- Print recipe, Print All Recipes, Print Shopping List and Print Pantry now
  print from the current page and open the print dialog automatically. The
  old pop-up windows were opened after loading data, which iOS (especially
  the Home Screen app) treats as a blocked pop-up.

---

## Patch 153: Home Screen app refreshes itself + Reload button

iOS Home Screen web apps resume the old page instead of reloading, and have
no refresh control.

- After 5+ minutes in the background, coming back reloads the app if a new
  version was deployed, otherwise re-fetches the current page's data. While
  the Weekly Planner is past Select Week it's left alone (unsaved picks would
  be lost); a new version then shows as a green dot on the Reload button.
- **↻ Reload** button in the top bar (phone) and the sidebar footer (wider
  screens). On the planner mid-flow it asks before clearing unsaved picks.
- The current page is remembered, so a reload returns to it.
- The kitchen display gets the same return-from-background refresh.
- `index.html` is served with `Cache-Control: no-cache` so a reload always
  gets the latest deploy.

---

## Patch 152: Ingredient parsing handles ¹/₂, ½ and "teaspoon (tsp)"

- Lines are normalised before Mealie's parser sees them: superscript /
  subscript fractions (¹/₂) and vulgar fractions (½, 1½) become 1/2, and
  HelloFresh-style unit echoes like "teaspoon (tsp)" lose the parenthetical.
  Mealie scored these 0.53–0.70 (below the 0.7 cut-off, so they stayed as
  plain text); cleaned, the same lines score 1.0.
- Confirmed against the live Mealie: before this, 126 of 165 recipes were
  unparsed and a dry run left 63 lines as text.

---

## Patch 151: Mealie ingredients are parsed (quantity / unit / food)

Mealie's importers store every ingredient as a plain note (quantity 0, no
unit or food), so ~75% of recipes showed as unparsed.

- New `ingredient_parsing.py` runs Mealie's NLP parser
  (`POST /api/parser/ingredients`) on unparsed lines, links the result to
  Mealie foods/units (creating missing ones) and saves the recipe, then reads
  it back to confirm what Mealie stored.
  - Lines under 70% confidence stay as plain text (better unparsed than wrong).
  - A unit is kept only if it appears in the original text (the model turned
    "1 pkg" into kilograms).
  - Prices like "($1.12)" and markdown links are stripped before parsing;
    original text, section titles and step links are kept.
- Runs automatically after every import: planner Lock In, Recipe Search
  import, and the Import Recipe page (save and replace). Replaces the old
  regex quantity patch.
- **Database → Mealie Ingredient Parsing** card: parsed / partly / unparsed
  counts, **Preview** (dry run), **Parse all** (background, with progress) and
  a list of the low-confidence lines left as text.
- API: `GET /api/meal-plan/mealie/ingredient-audit`,
  `POST /api/meal-plan/mealie/parse-ingredients?dry_run=`,
  `GET …/parse-ingredients/status`, `POST …/parse-ingredients/{slug}`.

---

## Patch 150: Home Screen label is "Recipe Planner"

- iOS Home Screen title and the manifest `short_name` changed from "Meals" to
  "Recipe Planner".

---

## Patch 149: App icon (iOS Home Screen) + real version everywhere

- New app icon (plate, fork and knife) in `static/assets/`: favicon (SVG +
  32px PNG), 180px `apple-touch-icon.png` for iOS **Add to Home Screen**, and
  192/512px icons in a new `manifest.webmanifest`. The Home Screen label is
  "Meals"; the page also sets a blue theme colour.
- `main.py` no longer hard-codes `0.8.0`: the FastAPI version, the startup log
  line and `/api/health` now read the `VERSION` file.

---

## Patch 148: Weekly Planner shows locked-in meals when you pick a week

- **Select Week** now lists the recipes already locked in for the chosen week
  (title, time, servings), loaded from `GET /meal-plan/selections`.
- They're pre-selected (with their saved servings), and two shortcuts appear:
  **Review locked meals →** (Confirm step) and **🛒 Shopping list →**.
- Switching weeks clears the previous week's picks, so one week's selections
  no longer carry over into another.

---

## Patch 147: Import Recipe — replace an existing Mealie copy; keep servings/times

- If the link is already in Mealie, the Import page now says so (with the
  existing recipe's name) and offers **Replace it with this version**, which
  overwrites that recipe's ingredients (with section titles), steps,
  servings and times instead of silently keeping a weaker copy.
  `POST /api/import/save` gained `replace_slug`; responses include
  `replaced` and `existing_name`.
- Mealie's html-or-json import drops `recipeYield` and prep/cook/total
  times; they are now set right after creation.

---

## Patch 146: Import Recipe — reads pages Mealie's importer can't

New **Import Recipe** page (sidebar). Paste a link → editable preview →
**Save to Mealie** (also added to the planner catalog / Recipe Search).

Why: Mealie's URL importer needs schema.org Recipe data. Many blogs
(e.g. Wix sites like sivanskitchen.com) have none — the recipe is just
headings, lists and paragraphs — so the import fails.

`recipe_importer.py` tries, in order, keeping the first result with ≥2
ingredients and ≥1 step:
1. schema.org JSON-LD (incl. @graph, HowToSection)
2. recipe-scrapers (site rules, microdata, generic schema)
3. Page layout: "Ingredients" / "Instructions|Method|Preparation" headings,
   bullet lists, bold sub-group labels ("For the sauce"), bold step labels;
   site header/footer/nav/sign-up forms ignored; Prep/Cook/Total time and
   Yields/Serves lines and og:image picked up from the page
4. Local AI (Ollama) reading the page text — last resort, ~2 min
   (`ollama_client.generate` gained a per-call `timeout`; this uses 240 s)

Saving builds a schema.org Recipe and posts it to Mealie's
`POST /api/recipes/create/html-or-json` (Mealie downloads the photo), then
sets ingredient section titles. Existing Mealie recipes with the same link
are reused, not duplicated. API: `POST /api/import/preview`,
`POST /api/import/save`.

---

## Patch 145: Ollama model is now a Settings option (qwen3.5:9b)

- The configured model `qwen3:latest` was no longer installed, so every
  shopping-list name clean-up failed. Default is now `qwen3.5:9b` (code,
  Unraid template `OLLAMA_MODEL`, repo template, README).
- New **Settings → AI Model** tab: pick from the models installed in Ollama,
  set the timeout, toggle thinking, and **Test** (runs the real clean-up
  prompt and shows the time). Saved to `data/ai.yaml`; the container's
  `OLLAMA_MODEL` / `OLLAMA_TIMEOUT` are only fallbacks.
- `GET/PUT /api/config/ollama`, `POST /api/config/ollama/test`.
- Ollama calls now send `think: false` by default. With thinking on,
  qwen3.5:9b ran over 5 minutes on a 25-ingredient list without finishing,
  far beyond the timeout. Models that reject the flag are retried without it.

---

## Patch 144: Past Meals star ratings now reach Mealie

### Bugs
- Ratings were sent with `PATCH /api/recipes/{slug} {"rating": n}`. Mealie v2+
  stores ratings per user and silently ignores that field (returns 200), so
  no rating from the planner ever reached Mealie.
- Only ratings at/above the favorite threshold (4★) were sent at all.
- A recipe rated before its background Mealie import finished had no slug,
  so its rating was skipped and never retried; failures were swallowed.

### Fix
- `mealie_client.set_recipe_rating()` uses
  `POST /api/users/{token user id}/ratings/{slug}`; favorites also set
  `isFavorite`, lower ratings never clear a favorite set in Mealie.
- Every rating is sent (new `rating_sync.push_entry_rating`).
- New `meal_plan_entries.mealie_rating_synced_at` (auto-migrated) records
  delivery. `rating_sync.sync_pending_ratings()` re-sends undelivered ratings
  (latest per recipe) after each background Mealie import, in the nightly job,
  and via `POST /api/meal-plan/ratings/sync-to-mealie`. Delivered ratings are
  never re-sent, so ratings edited directly in Mealie aren't overwritten.

---

## Patch 143: fix excluded/disliked ingredients being lost

### Bug
Five places edit preference lists — suggestion-card and search-result
🚫 Exclude / 👎 Dislike buttons, the reject dialog, the Rejections page and
Settings — and every one sent the WHOLE preferences object from a copy loaded
when that page opened. The card buttons never refreshed their copy, so
excluding a second ingredient wiped the first, and Settings → Save wrote back
whatever lists it had loaded, erasing exclusions added elsewhere since.

### Fix
- New `PATCH /preferences/{household_id}/lists` with
  `{field, add: [...], remove: [...]}` applies the change to the CURRENT stored
  list server-side (case-insensitive, duplicates ignored). Fields: liked,
  disliked and excluded items, available methods and cookware.
- All list edits now use it: card/search Exclude & Dislike, reject dialog
  (ingredients and missing equipment), Rejections page add/remove, and
  Settings list editors and equipment toggles, which now save instantly.
- Settings → Save no longer sends list fields, so it can't overwrite them.

---

## Patch 142: fix `www.` stripping that mangled hosts starting with "w"

`str.lstrip("www.")` strips any leading `w`/`.` characters, not the prefix,
so `www.wellplated.com` became `ellplated.com`. Replaced with
`removeprefix("www.")` in three places:
- Database page per-source stats (showed "ellplated.com").
- Per-source stub deletion by bare host name.
- `_looks_like_recipe_url`: supported-site check failed for any host starting
  with "w", falling back to the stricter generic rule and rejecting valid
  recipe links.

---

## Patch 141: single-household app

Multiple-household support removed. The app now always plans for one
household and never asks which one.

- New `GET /api/households/current` returns the household (oldest, if more
  than one row exists) and creates it, with a default Preference row, on a
  fresh install.
- Removed `POST /households`, `GET /households` and `DELETE /households/{id}`.
  `GET`/`PUT /households/{id}` remain.
- Frontend: the Household Gate (pick/create) screen and the per-browser
  `localStorage.householdId` are gone — any device, including the kitchen
  tablet, opens straight into the app. The Database page's household list and
  delete controls are removed.
- Household name and number of people are now edited in
  Settings → Preferences (they were previously only set at creation).
- Data: 9 meal-history rows (Jul–Aug 2026) belonging to a deleted earlier
  household were reassigned to the current household so they appear in Past
  Meals. DB backup: `data/db/recipe_planner.db.pre-single-household-20261015`.
- `household_id` remains as an internal key on pantry, preferences,
  selections etc.; API query parameters are unchanged.

---

## Patch 140: restore "Push to Home Assistant" on the shopping list

Patch 130 (Bring! removal) deleted the shopping-list push button, but that
button also drove the Home Assistant todo-list push. The button is back on
the Shopping List step as **🏠 Push to Home Assistant**, calling the unchanged
`POST /meal-plan/shopping-list/push` (destination configured in
Settings → Preferences → Home Assistant). Items added from the pantry check
are included.

---

## Patch 139: configurable Kitchen Display links (Pinterest)

- New **Settings → Kitchen Display** tab: add, edit, remove and recolour the
  extra buttons shown in the Kitchen Display header (icon, label, URL, colour),
  with a live preview. Ships with a Pinterest button by default.
- Stored in `backend/app/data/kitchen.yaml` (user-owned, not overwritten on
  update). `GET/PUT /api/config/kitchen-links`; URLs must be http(s).
- `GET /meal-plan/kitchen` now also returns `links`; the Kitchen page renders
  them next to Mealie and Planner.

---

## Patch 138: Kitchen Display page (/kitchen)

Full-screen, touch-first page for a kitchen tablet (Surface Pro 7) at
`http://<server>:8111/kitchen`. Also in the sidebar as **Kitchen Display**.

- Shows the week's confirmed dinners as large photo cards: title, total time,
  servings, protein.  Tapping a card opens the recipe in Mealie (or the
  original site if it was never imported, flagged on the card).
- Header: live clock, This week / Next week toggle, big buttons to open Mealie
  and the Planner.  Auto-refreshes every 10 minutes and rolls over on Monday.
- `?week=YYYY-MM-DD` pins a specific week.
- New `GET /meal-plan/kitchen?household_id=&week_start_date=` returns the
  meals with `mealie_url` and `image_url`.  Mealie recipe ids are cached per
  slug; photos load straight from Mealie's public media endpoint.

---

## Patch 137: minimum scraped reviews lowered to 10

`min_scraped_reviews` (recipe_sources.yaml → discovery; also editable on the
Recipe Sources page) changed from 50 to 10, and the API default in
`routers/config.py` now matches. Food blogs collect far fewer reviews than
HelloFresh, so the 50-review gate rejected most well-rated blog recipes.
Eligible cached recipes: 1,352 → 1,509. The 4.0★ minimum is unchanged.

---

## Patch 136: 14 new recipe sources from the site vetter

Added to `recipe_sources.yaml` (enabled), each with its dinner/main-dish
category page plus pages 2-3, all validated with the app's link extractor
(43 listing URLs, ~1,300 dinner recipe links):

The Recipe Critic, Le Creme de la Crumb, Add a Pinch, Chef Savvy,
Sweet Peas and Saffron, Bowl of Delicious, Just a Taste, Sweet C's Designs,
Tastes of Lizzy T, Gimme Some Oven, Well Plated, Tastes Better From Scratch,
Mel's Kitchen Cafe, Number 2 Pencil.

Each was selected for US weeknight family dinners: 8/8 sampled recipes parsed
with servings, 82%+ ingredient lines with quantities, median 27-47 min.

Note: `backend/app/data/recipe_sources.yaml` is not tracked in git; a backup
of the previous version is at `recipe_sources.yaml.bak-20261012`.

---

## Patch 135: site vetter — US-only scope, better language/unit checks, --merge

- Default scope is US/generic TLDs (.com/.org/.net/...); `--all-regions` to include others.
- New `non-us` verdict for metric-unit sites. A line like "1 cup (120 g)" now
  counts as US, and recipes with no units at all count as US.
- English check also accepts English food words in the title (meal-kit sites
  such as Home Chef list bare ingredient names).
- `--merge` re-vets only `--hosts` and merges into the existing results.

---

## Patch 134: 20x faster suggestions, simplified planner flow, two-phase loading

### Performance fix
`_classify_protein()` re-read and re-parsed `protein_categories.yaml` from
disk on every recipe (~12 ms/call). With ~1,700 cached recipes this cost
~16 s in scoring and ~23 s in the random pool, and the random pool ran
*after* the progress bar showed "Done!", which caused the long blank wait.
- `config_files.get_protein_categories()` is now cached by file mtime
  (cleared on save).
- `_classify_protein()` uses precompiled per-category regexes.
- Result: scored suggestions ~38 s → ~2 s; random picks 23 s → 0.1 s.

### Planner flow
- Removed the **Week Intent** step (and ingredient hints). Steps are now
  Select Week → Pantry Review → Suggestions → Confirm → Shopping List.
- Number of suggestions + **Generate Suggestions** moved to the Pantry step.
- The planner no longer calls `POST /week-intent`; the count is passed
  directly to `/suggest`.

### Two-phase loading
- Generate switches to the Suggestions page immediately with a progress bar.
- `GET /meal-plan/suggest` gains `include_random` (default true, unchanged
  for other callers). The planner fetches scored results with
  `include_random=false`, renders them, then fetches the new
  `GET /meal-plan/suggest/random?exclude=...` and appends the random picks.
- Already-selected recipes for the week are kept across Refresh.
- A stale "Done!" progress message is shown as "Finishing up…".

---

## Patch 133: recipe site vetter tool

New standalone tool at `tools/site_vetter/` that tests every site
recipe-scrapers supports and reports which are viable recipe sources.

- Runs in a throwaway container from the recipe-planner image (`run.sh`),
  with `backend/app` mounted read-only, so it uses the same recipe-scrapers
  version and the app's own `_extract_recipe_urls`, `_scrape_recipe` and
  non-dinner filter.
- Per site: homepage fetch with the app User-Agent (browser-UA retry flags
  bot walls), robots.txt check, listing-page discovery (configured
  `category_urls` first, then dinner/main-dish category links, then sitemaps),
  then scrapes a random sample of 10 recipes at 1 req/s per site.
- Measures parse precision, ingredient-quantity rate, servings/time coverage,
  dinner share, median time and ingredient count, US units, ratings.
- Verdicts: viable, viable-with-changes, low-quality, parse-failed,
  no-recipes-found, robots-disallowed, blocked, non-english, unreachable;
  plus a 0-100 family-dinner fit score.
- Outputs `out/report.md`, `out/results.json` and paste-ready
  `out/suggested_sources.yaml` (git-ignored).

---

## Patch 132: fix suggestions spinner — setTimeout(0) yield instead of flushSync

### Bug fix

Patch 131's `ReactDOM.flushSync()` approach caused a blank screen for the
full API duration (~30 s) because calling `flushSync` inside a React 18 event
handler is unsupported and results in an unpredictable render.

**Root cause:** React 18 automatic batching coalesces all synchronous state
updates that happen before an `await` into a single batch.  That batch IS
committed before the first network request returns, but `flushSync` inside a
React-managed event handler broke that commitment path.

**Fix:** Remove `flushSync`; instead queue the loading state updates normally
then immediately `await new Promise(r=>setTimeout(r,0))`.  Yielding to the
macro-task queue gives React's scheduler time to commit the update and lets
the browser paint the spinner and progress bar before the first fetch starts.
This is the correct pattern for showing loading UI in React 18 async handlers.

---

## Patch 131: fix suggestions spinner — ReactDOM.flushSync for React 18

### Bug fix

The "Generating suggestions…" progress bar and spinner never appeared; the
UI jumped directly from the Done prompt to the fully-loaded suggestions list
because React 18 automatic batching was coalescing the initial loading-state
updates (`setSug([])`, `setStep(3)`, `setLoading(true)`, …) with the final
loaded-state updates into a single render pass.

**Fix:** Wrapped the initial state updates in `ReactDOM.flushSync()`, which
forces a synchronous paint before the async API calls begin.  The progress
bar, step transition, and "Starting…" label are now visible immediately on
click, and the poll-driven progress updates work as intended.

---

## Patch 130: remove Bring! integration

Bring! is no longer used. All related code removed:

- `backend/app/bring_client.py` — deleted
- `meal_plan.py` — removed `/bring/lists` and `/shopping-list/push-to-bring`
  endpoints; removed Bring! push block from `/shopping-list/push`
- `ollama_client.py` — removed `normalize_for_bring()` function
- `models.py` / `schemas.py` — removed `bring_list_name`,
  `bring_shopping_enabled`, `bring_ollama_normalize` columns/fields
- `database.py` — removed Bring! migration entries
- `index.html` — removed Push Shopping List button, pushShopping handler,
  and entire Bring! preferences section (enable toggle, list name, list picker)

---

## Patch 129: fix blank page + Bring! list API compatibility

### Bug fixes

**Frontend**
- `step===3` progress bar had empty `width:` value (from bash `${}` expansion
  stripping the JS template literal during patch 128). Fixed to
  `width:\`${Math.max(progress||0,3)}%\``.
- `h3` title ternary `{loading?'Loading suggestions…':}` had an empty else
  branch, causing a React render error and a blank page on step 3.

**Backend**
- `bring_client.py` `get_lists()`: `resp["lists"]` subscript replaced with
  `resp.lists` — Bring! Python library v1.x changed `load_lists()` return
  type from a plain dict to a `BringListResponse` dataclass.

---

## Patch 128: step 3 shows progress bar while API loads

loadSuggestions now transitions to step 3 immediately before calling the
API. Step 3 shows the same progress bar and label as before while loading,
then reveals the recipe list when data arrives. Completely eliminates the
intermediate Done screen between step 2 and suggestions.

---

## Patch 127: instant step 3 transition — recipes render live

Instead of waiting on the Done screen while React mounts all recipe
cards, the planner now transitions to step 3 immediately with an empty
list. Scored picks are injected on the next animation frame, random
picks 80ms after that. A spinner shows briefly while the list populates.
User sees the suggestions page instantly after the API returns.

---

## Patch 126: blocked recipes moved to own page

Extracted the blocked recipes section from Past Meals into a dedicated
Blocked page (nav: Planning → Blocked). Shows count, source link, and
unblock button per recipe. Past Meals is now focused on weekly history
only. BlockedPage fetches from the same /meal-plan/history endpoint
and reads the blocked array from the response.

---

## Patch 125: fix Mealie ingredient parsing

Mealie recipeIngredient objects have three relevant text fields:
- note: extra annotation only (e.g. 'thinly sliced', '2-3 lb')
- display: full formatted string (e.g. '3 tablespoons olive oil')  
- originalText: original scraped text

The sync was using note first, producing fragments instead of full
ingredient strings. Fixed to prefer display -> originalText -> note
in both the sync endpoint and the nightly scrape_job. Re-synced all
154 Mealie recipes to correct the stored ingredients.

---

## Patch 124: fix Sync from Mealie button

DatabasePage was not receiving hid prop so the sync endpoint call had
undefined as household_id. Added hid to DatabasePage definition and
passed it in the page router.

---

## Patch 123: expand rejection reasons

Added 5 new permanent and 2 new temporary rejection reasons to
rejection_reasons.yaml. No code change required — YAML is read fresh
on every request.

New permanent: wrong_meal_type, not_a_dinner, side_dish,
too_many_servings, not_applicable.

New temporary: too_heavy (2 weeks), already_planned (1 week).

---

## Patch 122: nightly Mealie sync + faster suggestions render

**Nightly Mealie sync**: scrape_job.run_scrape_once now syncs the full
Mealie library after each nightly scrape run. New recipes added to Mealie
during the day are automatically available in search/suggestions by morning.

**Faster suggestions render**: the suggest response is split into scored
picks (rendered immediately on step 3) and random picks (appended 80ms
later in a deferred setState). The page appears as soon as scored results
arrive instead of waiting for all 90 cards to render at once.

---

## Patch 120: static files volume mount in Unraid template

Added /app/app/static path mapping to Unraid template so index.html is served
from appdata, eliminating docker cp after every container restart.

---

## Patch 119: random_per_category preference configurable in Settings

Added random_per_category to Preference model (default 10). Settings page
shows input field (0 to disable). Suggest endpoint reads preference.

---

## Patch 118: fix RejectedRecipe model name + remove WeeklySuggestion response_model

Random pool injection was silently failing due to wrong model name. Also
removed response_model constraint so is_random passes through to frontend.

---

## Patch 114: Pantry Review step embeds full PantryPage

Step 1 now renders full PantryPage inline with add/edit/delete.

---

## Patch 113: remove category and expiry_date from pantry UI

Pantry now shows Name, Qty, Unit only.

---

## Patch 112: fix pantry edit 405 patch to PUT

Pantry edit was calling patch() but backend only has PUT /{item_id}.

---

## Patch 110: fix servings_override key name (plural)

addToWeek sent servings_override but schema expects servings_overrides.

---

## Patch 109: pre-selected recipe shows numPeople servings

Falls back to numPeople rather than base scraped_servings.

---

## Patch 108: print-all uses _base_servings; includes weekSelections

Scale calculation fixed. Print now includes weekSelections recipes too.

---

## Patch 107: pre-selected recipe shows planned servings not base

Card shows servings_override or numPeople instead of scraped base.

---

## Patch 121: Mealie library as recipe source

Adds POST /meal-plan/mealie/sync-recipes which pulls all 154 Mealie
recipes into the local stubs table. Upserts by slug, orgURL, then title
— existing stubs get Mealie slug linked and ingredients/nutrition
updated; new stubs are created. Result: 110 updated, 44 added.

Mealie recipes now appear in recipe search and the suggestions engine
(scoring, random pool, protein category grouping).

Database page gains a “🔄 Sync from Mealie” button.

---

## Patch 117: random recipe pool in suggestions

Adds 10 random recipes per protein category to the suggestions page,
appearing below the scored picks under a dashed "Random picks (N)" divider.
Random picks are excluded from scoring/rejection filtering, giving full
catalogue visibility. The scored section header shows "Chicken (12 + 10 random)".
Rejected/suppressed recipes are excluded from the random pool.
Pool size (RANDOM_PER_CATEGORY=10) is configurable in meal_plan.py.

---

## Patch 116: add Pinch of Yum as recipe source

Pinch of Yum added (dinner, chicken, beef-and-pork, pasta, soups-and-stews,
seafood). Clean robots.txt, 200 OK responses, JSON-LD with full nutrition
data. 100+ recipe links per category page via article-tag extraction.
Single-segment URLs already supported from Budget Bytes patch.

---

## Patch 115: add Budget Bytes as recipe source

**Budget Bytes** added as a source (category/recipes/main-dish/, soup, pasta,
bowl-meals). Recipe pages use JSON-LD schema.org/Recipe markup with full
ingredients, cook time, servings, carbs, and ratings.

Scraper improvements:
- Article-tag link extraction: for WordPress sites that use <article> cards
  (Budget Bytes etc.), links are extracted from article elements only,
  avoiding nav/footer noise.
- Single-segment URL support: Budget Bytes recipes use /recipe-name/ slugs
  (one path segment). The URL validator now allows these when they look like
  real recipe slugs (hyphenated, 4-60 chars).
- Cost annotation stripping: Budget Bytes includes prices in ingredient
  strings like "1 lb chicken (.66*)". These are stripped before storage.

---

## Patch 111: recipe deduplication — cleanup and prevention

**Cleanup**: removed 15 duplicate recipe stubs (same title, different HelloFresh
URL slug from recipe republishing). Kept most complete record per group;
re-pointed WeeklySelection and MealPlanEntry references to the keeper.

**Prevention**: scraper now checks for title match before inserting a new
stub. If a recipe with the same title already exists at a different URL,
the existing record is updated rather than a new duplicate created.

**Database page button**: "Remove Duplicates" button triggers
POST /config/dedup-recipes which finds and collapses all title-duplicate
groups, keeping the most complete stub.

---

## Patch 106: print-all scales ingredients to selected servings

The "Print All Recipes" button on the Confirm step now passes the
servings scale factor to the print-data endpoint. Ingredient quantities
are multiplied by (target_servings / base_servings) for each recipe
before rendering the print view. The servings line on each printed
recipe shows the target count and scale factor (e.g. "4 servings (x2)").

---

## Patch 105: pre-selected recipes now show full ingredient details

The frontend was hardcoding missing_ingredients:[] and pantry_overlap_pct:0
when building pre-selected recipe objects from the selections API response,
ignoring the enriched data the API (patch 103) now returns. Fixed to use
s.missing_ingredients, s.pantry_overlap_pct, and s.protein_category from
the API response, so pre-selected recipes on the suggestions page show
the full RecipeCard with ingredient list and staple/exclude/dislike actions.

---

## Patch 104: merge Review & Confirm with Lock In; remove redundant button

On the Confirm step (step 4), the "Review & Confirm →" button in the
selected-recipes bar now calls confirmSelections() directly, labelled
"✓ Lock In & Import →". The separate standalone "Lock In & Import to
Mealie" green button is removed. On earlier steps the bar button still
navigates to the Confirm step. After import succeeds, the "Generate
Shopping List →" button appears as before.

---

## Patch 103: selections endpoint returns full ingredient data

The GET /meal-plan/selections endpoint now computes missing_ingredients
and pantry_overlap_pct for each recipe using the household pantry and
staples, identical to the search endpoint. Pre-selected recipes on the
suggestions page now show the full RecipeCard UI including ingredient
list with staple/exclude/dislike actions, pantry overlap percentage,
and buy count badge.

---

## Patch 102: pantry check items push to shopping list

Items moved from the pantry check section to the buy list via
"+ Add to buy list" are now included when pushing to Bring! or
Home Assistant. The frontend sends extraBuyItems in the push
request body; the backend merges them into the shopping list
before dispatching to configured destinations.

---

## Patch 98: suggestions page shows search/past-meals selections at top

When reaching step 3 (suggestions), the planner now fetches any
recipes already added to that week (via search or past meals) and:
- Injects them into confirmed so they are pre-selected
- Prepends them to the suggestions list under an "Added to this week"
  green header section
- Merges them into the grouped suggestions when loading via
  loadSuggestions() too

This makes search/past-meals additions fully visible in the
suggestions flow, so the selected-recipes bar, confirm page,
and shopping list all work correctly.

---

## Patch 96: search week picker; confirm page polls backend selections

**Search 'Add to plan' week picker**
The search result card now opens a week picker modal (This week / Next week
/ +2 / +3) before adding a recipe to the plan, consistent with Past Meals.

**Confirm page shows all week selections**
The Confirm step (step 4) now fetches actual weekly selections from the
backend when entered, showing ALL recipes added for that week regardless
of how they were added (suggestions, search, past meals). The local
'confirmed' array is only used as a fallback when no backend selections
exist yet.

**get_selections endpoint enriched**
Now returns recipe details (title, time, servings, carbs, mealie slug)
alongside each selection, so the Confirm page can display full recipe
info without a separate lookup.

---

## Patch 95: week date consistency; clickable steps; skip to confirm

**Week date timezone fix**
weekOptions in the week picker used toISOString() (UTC) while all other
week calculations use localISO() (local time). For users behind UTC this
could produce the wrong date. Fixed to use localISO() everywhere.

**Clickable step bar**
All steps in the planner step bar are now clickable. Steps already completed
(done) can always be revisited. Forward jumps are enabled once planning has
started (step >= 1). The Confirm step (4) is always reachable when recipes
are queued.

**Skip to Confirm button**
When one or more recipes are confirmed (from search, past meals, or
suggestions) and the current step is before Confirm, a "Skip to Confirm
(N recipes queued) →" button appears below the step bar so you can skip
directly without stepping through suggestions.

---

## Patch 93: use_ollama scoping fix; week picker; selected recipes bar; Ollama timeout

- **HA push use_ollama error** fixed: variable was scoped inside Bring! block but used in HA block. Moved to top of function.
- **Ollama timeout** increased from 30s to 60s default.
- **Past Meals + Search — week picker**: "+ This week" replaced with "+ Add to week" which opens a modal to choose This week / Next week / +2 / +3 weeks.
- **Suggestions page — always show selected recipes**: a card at the bottom of step 3 shows all confirmed recipes with ✕ remove buttons and a "Review & Confirm →" button, always visible regardless of how recipes were added (suggestions, past meals, search).

---

## Patch 92: restore package_sizes.yaml; fix patch_recipe_ingredients 500

- **package_sizes.yaml restored** with defaults for common grocery items
- **patch_recipe_ingredients** no longer raises on Mealie 500 — logs warning with response body and returns gracefully

---

## Patch 91: fix Mealie recipe links — use /g/{group}/r/{slug} format

Mealie nightly uses /g/{group_slug}/r/{slug} as the recipe view URL, not
/recipe/{slug}. Updated all Mealie links (Past Meals, Recipe Search) to
use the correct format with the group slug fetched from /config/mealie-url.

---

## Patch 90: Past Meals — In Mealie badge becomes a link

The "In Mealie" badge on Past Meals recipe rows is now a clickable "🥘 Mealie" link
that opens the recipe directly in Mealie. Falls back to a static badge if
the Mealie URL is not configured.

---

## Patch 89: fix search blank page + input sizing + YAML file restoration

### Bug fixes

**Search page blank after results load**
`pantryItems` was referenced in the JSX map call but never declared in
`RecipeSearchPage` — a `ReferenceError` that only fired when results
rendered. Fixed by passing `[]` instead.

**Search input box too small**
The limit `<select>` had no fixed width, competing with the flex input.
Fixed with `width:120px; flexShrink:0` on the select.

**rejection_reasons.yaml and cooking_vocabulary.yaml missing**
Gitignore patch 074 deleted these files. Restored both with full default
content and removed them from `.gitignore` so they stay tracked in git.

**recipe_sources.yaml overwritten on git pull**
`recipe_sources.yaml` was tracked in git so `git pull` reset it to
defaults (HelloFresh + Home Chef only), wiping custom sources. Removed
from git tracking and added to `.gitignore`. Only `protein_categories.yaml`
remains code-owned.

**Entrypoint merge for pantry staples**
`pantry_staples.yaml` entrypoint now merges (adds missing defaults) rather
than copy-if-missing, preserving user customisations across container restarts.

---

## Patch 88: search result count selector; ingredient actions; YAML robustness

### New features

**Recipe search — full ingredient actions parity with suggestions page**
Expanded search result cards now include: 🖨️ Print, 🛒 Need to buy list
with tap-to-action (📌 Staple / 🚫 Exclude / 👎 Dislike), pantry overlap %,
View original + View in Mealie links, Block/Unblock toggle.

Backend: `GET /api/recipes/search` now computes `missing_ingredients` and
`pantry_overlap_pct` per result using household pantry + staples.

**Result count selector (10/25/50/100/200, default 50)**
Dropdown in search bar; ↺ refresh button re-runs with current limit.

---

## Patch 87: .gitattributes — normalise line endings LF

Added `.gitattributes` with `* text=auto eol=lf` to prevent CRLF/LF
conflicts when applying patches from Windows machines.

---

## Patch 86: fix merge conflict in config.py

`delete_source_stubs()` had unresolved conflict markers causing
`SyntaxError` on startup. Resolved by keeping HEAD version.

---

## Patch 83: search result count selector; robust YAML loading

### Changes

**Result count selector** (10 / 25 / 50 / 100 / 200, default 50) added to
the search bar alongside a ↺ refresh button. Subtitle shows "showing up to
N results" once loaded.

**Search endpoint robust to pantry_staples.yaml failures** — wraps
`get_staples()` in try/except so a corrupt or missing YAML file returns
empty staples set instead of a 500, keeping the search page working.

---

## Patch 81: recipe search — full ingredient actions parity with suggestions

### New features

Recipe search result cards now have full ingredient action parity with the
suggestions page:

- **🖨️ Print** — opens a print-ready page with ingredients and instructions
- **🛒 Need to buy** — lists missing ingredients (vs household pantry + staples)
  with tap-to-action popup:
  - 📌 **Staple** — add to pantry staples so it's excluded from future lists
  - 🚫 **Exclude** — add to excluded ingredients in preferences
  - 👎 **Dislike** — add to disliked ingredients in preferences
- **Pantry overlap %** — shown on header when > 0

Backend: `GET /api/recipes/search` now computes `missing_ingredients` and
`pantry_overlap_pct` for each result using the household's pantry items and
staples, same as the suggestion engine.

---

## Patch 79: add .gitattributes to fix CRLF line-ending issue

### Bug fix

Applying patches from Windows caused CRLF line endings to be mixed into
LF-only source files on the Linux server. This produced massive spurious
diffs (4000+ lines in index.html) and a merge conflict in
pantry_staples.yaml, requiring a hard reset to recover.

Added `.gitattributes` with `* text=auto eol=lf` so git always normalises
to LF on commit and checkout, regardless of the client OS.

---

## Patch 78: fix recipe search blank screen — hooks violation

### Bug fix

Recipe search showed a spinner then blank screen when results loaded.
Root cause: `React.useState` was called inside a `.map()` callback in the
search results renderer — a React hooks violation (hooks must only be
called at the top level of a component, never inside loops or callbacks).

Fix: extracted the result card into a proper `SearchResultCard` component
with its own `useState` for the expand/collapse toggle. The map now
renders `<SearchResultCard>` elements, which is correct React.

---

## Phase 11 — Patch 5: restore pantry_staples.yaml; merge-safe entrypoint

### Bug fix

Patch 074 (gitignore) deleted `pantry_staples.yaml` from the repo via
`git rm --cached`, which generates a deletion in the patch diff. Applying
the patch removed the file from disk; container restart then restored image
defaults.

Fixes:
- `pantry_staples.yaml` restored to git tracking with a comprehensive
  60-item default list (oils, vinegars, dairy, spices, canned goods, dry goods)
- Removed from `.gitignore` — tracked in git so patches can update the defaults
- `entrypoint.sh` updated to **merge** pantry staples rather than copy-if-missing:
  on each container start, any default staple not already in the live file is
  appended. Custom additions and deletions are never overwritten.

VERSION bumped to 11.4.

---

## Phase 11 — Patch 4: Bring! enable toggle; generic AI normalisation; no list clearing

### Changes

**Bring! enable/disable toggle**
Bring! now has an explicit on/off toggle in Settings, consistent with HA.
New preference field `bring_shopping_enabled` (default true). The push
endpoint respects this flag before sending to Bring!.

**Generic AI ingredient normalisation**
Renamed from "Use AI to map ingredient names when pushing to Bring!" to
"Use AI to normalise ingredient names". Moved into a "Shopping List Options"
section above the per-service blocks. Description clarifies it applies to
ALL enabled destinations.

**Items added, not replaced**
HA todo list push no longer clears the list before adding items.
Items are appended to whatever is already there. The `clear_first`
parameter is removed from `ha_client.push_shopping_list()`.

**Settings layout**
Three clear sections: Shopping List Options → Bring! → Home Assistant.
Bring! list name field shown only when Bring! is enabled.
HA entity field shown only when HA is enabled.

VERSION bumped to 11.3.

---

## Phase 11 — Patch 3: Home Assistant shopping list integration

### New feature

**Single "🛒 Push Shopping List" button**

The separate "Push to Bring!" button is replaced with a single unified
button that routes to whichever destinations are configured — Bring!,
Home Assistant, or both simultaneously.

**Home Assistant todo list integration**

Settings → Preferences → "Home Assistant Shopping List" section:
- Toggle to enable HA push
- Text field for the HA todo entity ID (e.g. `todo.shopping_list`)
- "Show HA lists" button — fetches all `todo.*` entities from HA and
  displays their friendly names + entity IDs so you can copy the right one

The HA list is cleared then refilled on each push. Bring! and HA can both
be active; the push button sends to all enabled destinations in one click.

**New backend files/endpoints:**
- `backend/app/ha_client.py` — HA REST API client
- `GET /api/config/ha-lists` — lists available HA todo entities
- `POST /api/meal-plan/shopping-list/push` — combined push endpoint
  (replaces `/push-to-bring`; checks prefs and pushes to Bring! and/or HA)

New preference fields (auto-migrated):
- `ha_shopping_enabled` BOOLEAN DEFAULT 0
- `ha_shopping_list_entity` TEXT

New container env vars required for HA:
- `HA_BASE_URL` — e.g. `http://192.168.111.x:8123`
- `HA_API_TOKEN` — long-lived HA access token

VERSION bumped to 11.2.

---

## Phase 11 — Patch 2: gitignore all user YAML files; fix delete-stubs load error

### Bug fixes

**"load is not defined" on stub delete**
The delete-stubs button in the Database page called `load()` on success,
but DatabasePage uses `loadStats()` as its refresh function. Fixed to call
`loadStats()`, which correctly refreshes the stubs-by-source table after
deletion.

**Gitignore all user-owned YAML data files**
Following the `recipe_sources.yaml` fix (Patch 11.0), the remaining
user-owned data files were still git-tracked, meaning `git pull` could
reset them to repo defaults. Added to `.gitignore` and removed from
tracking:
- `backend/app/data/pantry_staples.yaml`
- `backend/app/data/package_sizes.yaml`
- `backend/app/data/rejection_reasons.yaml`
- `backend/app/data/cooking_vocabulary.yaml`

All four files remain on disk and the entrypoint continues to copy
defaults when files are missing. Only `protein_categories.yaml` remains
code-owned (synced from image because it has a UI editing flow).

VERSION bumped to 11.1.

---

## Phase 11 — Patch 1: recipe_sources.yaml removed from git tracking

### Bug fix

`recipe_sources.yaml` was tracked in git, meaning every `git pull` reset
it to the repo defaults (HelloFresh + Home Chef only), silently wiping any
custom sources added via the UI (Just A Pinch, Chopped, etc.).

Fixes:
- `backend/app/data/recipe_sources.yaml` added to `.gitignore`
- Removed from git tracking (`git rm --cached`) — file stays on disk
- `entrypoint.sh` updated: `recipe_sources.yaml` moved from code-owned
  (always overwrite) to user-owned (copy only if missing/empty)

Future `git pull` operations will never touch the live sources config.
Custom sources now survive restarts and updates permanently.

VERSION bumped to 11.0 — beginning Phase 11.

---

## Phase 10 — Patch 95: fix delete-source-stubs accepts domain or name

### Bug fix

The Database page delete button passes the domain (`justapinch.com`) as
`source_name`, but `DELETE /api/config/source-stubs` only matched against
the source's configured name (`Just A Pinch`), returning 404.

Fixed: the endpoint now accepts either the configured name OR a bare domain.
When the name doesn't match a configured source, it treats the value as a
domain string and deletes stubs whose `source_url` contains that domain.

VERSION bumped to 10.95.

---

## Phase 10 — Patch 94: fix recipe_sources.yaml overwrite on container restart

### Bug fix

`recipe_sources.yaml` was classified as **code-owned** in `entrypoint.sh`,
meaning the container overwrote it with image defaults (HelloFresh + Home Chef
only) on every restart where the file differed. Any sources added via the UI
(Just A Pinch, Chopped, etc.) were silently lost.

Fixed: `recipe_sources.yaml` moved to the **user-owned** tier — the entrypoint
now only copies it from image defaults when the file is missing or empty, never
overwriting a customised version. `protein_categories.yaml` remains code-owned
(it has a UI-based editing flow that survives the sync).

**Requires a container rebuild** to deploy the updated entrypoint.sh.

VERSION bumped to 10.94.

---

## Phase 10 — Patch 93: blocked section cleanup; recipe search full card

### Changes

**Past Meals — blocked section: Unblock only**
The blocked recipes card now shows only ✅ Unblock. Removed the
"+ This week" and "✕ Didn't make" buttons which don't make sense
for permanently blocked recipes.

**Recipe Search — full card parity with suggestions page**
Search result cards now expand/collapse like suggestion cards. Expanded view shows:
- 🔗 View original source link
- 🥘 View in Mealie link (when recipe is in Mealie)
- Servings input + **+ Add to plan** button (when not already in plan)
- ✓ In this week's plan badge (when already planned)
- 🚫 Block / ✅ Unblock toggle
- Protein badge, cook time, carbs, servings in header row

Prefs (for Mealie URL) and current week's plan loaded on page mount.

VERSION bumped to 10.93.

---

## Phase 10 — Patch 92: fix STEPS array + Didn't make placement

### Bug fixes

**STEPS array still had 'Last Week'** — the write was aborted by an assertion
error in the previous patch, leaving the nav bar showing the wrong step labels.
Fixed: STEPS is now `['Select Week','Pantry Review','Week Intent','Suggestions','Confirm','Shopping List']`.

**"Didn't make" was in blocked section, not weekly rows** — the button landed
inside the blocked recipes card instead of each planned recipe row. Fixed:
"✕ Didn't make" now appears in every weekly recipe row alongside Rate/Block/+ This week.

VERSION bumped to 10.92.

---

## Phase 10 — Patch 91: six queued improvements

### 1. Single-source scrape — Phase 2 now scoped to source
`collect_and_scrape(source_name=...)` already filtered Phase 1 discovery
but Phase 2 stale-stub re-scrape iterated all stubs. Now filters to only
stubs whose URL domain matches the source's category URLs.

### 2. Remove Last Week Feedback from planning flow
Feedback step (step 1) removed from the planner. Continue on Select Week
now goes directly to Pantry Review. Steps renumbered: Pantry=1, Intent=2,
Suggestions=3, Confirm=4, Shopping List=5. Feedback remains on Past Meals.

### 3. Stub count per source on Sources page
Each source card shows a "N stubs" blue badge. Loaded via
`GET /config/source-stub-counts` alongside sources on page mount.

### 4. Delete stubs by source on Database page
Each row in the stubs-by-source table gets a 🗑️ button.
Calls `DELETE /config/source-stubs?source_name=X` with confirm dialog.

### 5. "Didn't make" on Past Meals
Each planned recipe in the history weeks shows "✕ Didn't make" button.
Calls `DELETE /meal-plan/selections/{recipe_id}?household_id=&week_start_date=`
which removes `WeeklySelection` and `MealPlanEntry` without blocking the recipe.

### 6. Mealie ingredient PATCH — in-place quantity update
`patch_recipe_ingredients` rewritten to update `quantity` in-place on
Mealie's existing ingredient objects, preserving food UUIDs/references.
Only updates ingredients with `quantity=0` or `null`. Prevents 500 errors
from sending food objects without Mealie UUIDs.

VERSION bumped to 10.91.

---

## Phase 10 — Patch 90: fix recipe search page blank — searchServings in wrong component

### Bug fix

`searchServings` state was declared inside `HistoryPage` but used inside
`RecipeSearchPage`, causing `ReferenceError: searchServings is not defined`
and a blank search page. Moved to `RecipeSearchPage` where it belongs.

VERSION bumped to 10.90.

---

## Phase 10 — Patch 89: patch Mealie ingredient structure after import

### New feature

When recipes are imported to Mealie via URL, Mealie's own scraper stores
`quantity: 0.0` and dumps everything into the `note` field. The Mealie
recipe view shows no quantities or units.

Fix: after import, `patch_recipe_ingredients()` re-parses our
`scraped_ingredients_json` strings and PATCHes the Mealie recipe with
properly structured `quantity`, `unit.name`, and `food.name` fields.

Example: `"1 teaspoon Italian Seasoning"` →
`{quantity: 1.0, unit: {name: "teaspoon"}, food: {name: "Italian Seasoning"}}`.

Handles Unicode fractions (¼ → 0.25, ½ → 0.5, ¾ → 0.75), unit aliases
(tsp → teaspoon, oz → ounce, lb → pound), and strips size modifiers
(parenthetical units like "(15 oz)").

**Backfill endpoint:** `POST /api/meal-plan/mealie/patch-ingredients?household_id=`
patches all existing Mealie recipes that have scraped data, fixing
recipes imported before this patch.

VERSION bumped to 10.89.

---

## Phase 10 — Patch 88: fix Mealie meal plan endpoint

### Bug fix

`POST /api/groups/mealplans/` returned `405 Method Not Allowed` — this
endpoint no longer accepts POST in Mealie nightly. The correct endpoint
confirmed via live API testing is `POST /api/households/mealplans` (no
trailing slash).

Also confirmed: Mealie ingredient `note` field contains the full ingredient
text ("18 ounce Italian Chicken Sausage") and `quantity` is stored as `0.0`
not `null` when Mealie couldn't parse the structured value. The note-string
parsing approach from Patch 86 is correct.

VERSION bumped to 10.88.

---

## Phase 10 — Patch 87: fix Mealie ingredient field + meal plan logging

### Bug fixes

**Ingredient parsing: use display/originalText not note**

The Pool A improvement (Patch 86) used Mealie's `note` field as the primary
raw ingredient text source. However Mealie's `note` field is for user-added
notes and is typically empty. The correct fields are:
- `display` — Mealie's computed display string, always populated (e.g. "10 oz Chicken Breast")
- `originalText` — the raw text from the scrape (when present)

Updated priority: `display` → `originalText` → reconstruct from quantity+unit+food.name → `note`.

**Meal plan: raise logging to WARNING so failures are visible**

The meal plan `add_to_mealie_meal_plan` function was logging failures at
DEBUG level, making them invisible in the default Logs view. Raised to
WARNING so the response body is visible when the API call fails, making
it easy to diagnose format/auth issues.

VERSION bumped to 10.87.

---

## Phase 10 — Patch 86: improve Mealie ingredient parsing via note strings

### Improvement

Pool A (Mealie-native) recipes use `_extract_ingredients()` which relies on
Mealie's structured `quantity`/`unit`/`food.name` fields. These are often
`null` when Mealie's own scraper couldn't parse the structured data — leading
to "as needed" quantities and poor ingredient names.

Mealie **always** populates the `note` field on each ingredient with the
original raw text (e.g. `"10 oz chicken breast"`, `"1 tablespoon olive oil"`).

Fix: Pool A now extracts `note` strings from all Mealie ingredients and runs
them through `_extract_ingredients_from_raw()` — the same parser used for
Pool B discovered recipes. This handles fractions, unit abbreviations, and
multi-word ingredient names correctly.

Fallback chain:
1. note strings via `_extract_ingredients_from_raw` (primary)
2. Reconstruct note from structured qty+unit+food if note is empty
3. `_extract_ingredients` structured extraction (last resort)

VERSION bumped to 10.86.

---

## Phase 10 — Patch 85: add planned recipes to Mealie meal planner

### New feature

After confirming recipe selections, all recipes are now added to Mealie's
built-in meal planner for the Monday of the planned week (`entryType: dinner`).

- **Pool A** (already in Mealie) — added to meal plan immediately on confirm
- **Pool B** (newly imported) — added to meal plan in the background import
  task, after the recipe URL import completes

Duplicate detection: before creating an entry, the endpoint checks whether
the recipe is already on the meal plan for that date and skips if so.

New function `mealie_client.add_to_mealie_meal_plan(slug, date_str)` uses
`GET /api/groups/mealplans/?start_date=...` to check for duplicates, then
`POST /api/groups/mealplans/` to create the entry. Both calls are best-effort
— failure is logged at DEBUG and never blocks the shopping list flow.

VERSION bumped to 10.85.

---

## Phase 10 — Patch 84: fix unscaled shopping list when recipe not yet in Mealie

### Bug fix

The shopping list showed unscaled quantities (base recipe amounts) for
recipes that hadn't been imported to Mealie yet (Mealie import is async
background task, so the slug may not exist when the shopping list is
generated immediately after confirming).

Root cause: a Patch 15 fallback path at `if not recipe.mealie_slug:` used
`ingredient_utils.parse_scraped_ingredient()` per-ingredient with no scale
factor, then continued — bypassing the main Pool B scaling code entirely.

Fix: the fallback now applies the same scaling as Pool B —
`_extract_ingredients_from_raw(ing_strings, servings, scale)` where
`target_servings = sel.servings_override or household.num_people`.
The warning message updated to show scale factor and target servings
rather than claiming "not household-scaled".

VERSION bumped to 10.84.

---

## Phase 10 — Patch 83: tighten Bring! Ollama normalization prompt

### Bug fix

The Ollama pre-normalization was too aggressive — collapsing specific
varieties into generic terms:
- "snow peas" → "peas" (wrong — different product)
- "roma tomatoes" → "tomatoes" (wrong — specific variety needed)
- "cherry tomatoes" → "tomatoes" (wrong)
- "arborio rice" → "rice" (wrong — specific for risotto)

Updated prompt with explicit rules: KEEP variety distinctions (snow peas,
roma tomatoes, cherry tomatoes, sweet potato, red onion, spring onion).
Only simplify truly interchangeable verbose names: strip cooking modifiers
("boneless skinless"), map foreign/regional names ("herbes de provence" →
"mixed herbs", "pancetta" → "bacon"), remove grade qualifiers ("extra-virgin
olive oil" → "olive oil"). When in doubt, keep the original name unchanged.

VERSION bumped to 10.83.

---

## Phase 10 — Patch 82: Bring! Ollama normalization toggle + import fix

### New feature

**Settings → Preferences: "Use AI to map ingredient names when pushing to Bring!"**

Checkbox to enable/disable the Ollama pre-normalization pass before Bring!
catalog matching. On by default. Disable if the AI is making ingredient names
too generic (e.g. mapping "fresh rosemary" → "herbs" losing specificity).

Stored as `bring_ollama_normalize BOOLEAN` on the Preference row (auto-migrated,
defaults to `true`). The setting is read in `push_shopping_list_to_bring` and
passed as `use_ollama` to `bring_client.push_shopping_list()`.

### Bug fix

Missing `from app import ollama_client as _oc` in `bring_client.py` caused
`NameError: name '_oc' is not defined` on every Bring! push (Patch 59 omission).

VERSION bumped to 10.82.

---

## Phase 10 — Patch 81: Ollama pre-normalization for Bring! catalog matching

### New feature

Before pushing items to Bring!, an Ollama call now maps specialty and
foreign ingredient names to their common generic equivalents, improving
catalog match rate:

- `"herbes de provence"` → `"mixed herbs"` → matches catalog
- `"arborio rice"` → `"rice"` → matches catalog
- `"demi-baguette"` → `"baguette"` → matches catalog
- `"pancetta"` → `"bacon"` → matches catalog
- `"creme fraiche"` → `"sour cream"` → matches catalog

The normalized name is tried first for catalog lookup; if it still doesn't
match, the original name is tried as a fallback. Only fires when
`OLLAMA_BASE_URL` is set — no-op if Ollama is not configured.

New function: `ollama_client.normalize_for_bring(names)` — separate from
the shopping list normalizer so the prompt is specifically tuned for
grocery catalog matching rather than deduplication.

VERSION bumped to 10.81.

---

## Phase 10 — Patch 80: fix bring-api v1.x dataclass API

### Bug fix

`load_lists()` in bring-api v1.x returns a `BringListResponse` dataclass,
not a dict. Accessing `["lists"]` raised `TypeError: 'BringListResponse'
object is not subscriptable`.

Fixed all access patterns:
- `resp["lists"]` → `resp.lists`
- `l["name"]` → `l.name` (with hasattr fallback for compatibility)
- `l["listUuid"]` → `l.listUuid`

Also fixed `list_bring_lists()` helper which had the same issue.

VERSION bumped to 10.80.

---

## Phase 10 — Patch 79: upgrade bring-api to v1.x — enables catalog loading

### Bug fix

`requirements.txt` pinned `bring-api==0.5.7`. The methods used for catalog
loading (`reload_article_translations`, `reload_user_list_settings`) were
added in v1.0.0 and don't exist in v0.5.7, causing `AttributeError` on
every Bring! push and falling back to own-items for all entries.

Upgraded to `bring-api>=1.0.0`. All existing methods (`login`, `load_lists`,
`save_item`) are backward-compatible in v1.x. Requires a **container
rebuild** to install the updated package.

After rebuild the catalog loading sequence should succeed:
1. `reload_user_list_settings()` — populates list locale settings
2. `reload_article_translations()` — downloads locale catalog
3. If empty, direct HTTP fetch of `articles.en-US.json` as fallback
4. Items matched to article_ids → sent to Bring! → auto-categorised

VERSION bumped to 10.79.

---

## Phase 10 — Patch 78: fix Bring! catalog load — remove non-existent method

### Bug fix

Log revealed: `'Bring' object has no attribute 'set_list_article_language'`
— the method call in the catalog loading try block caused an exception that
was caught and suppressed, leaving `catalog_lookup` empty and all items as
"own items".

Fix:
1. Removed the `set_list_article_language()` call (doesn't exist in this
   version of bring-api).
2. Added direct en-US fallback: if `reload_article_translations()` returns
   nothing (e.g. list locale is de-CH which the library skips), fetches
   `articles.en-US.json` directly using the authenticated Bring! session
   headers.
3. Catalog sample logged at INFO so article_id format is visible in Logs.

VERSION bumped to 10.78.

---

## Phase 10 — Patch 77: Bring! catalog diagnostic logging

### Diagnostic

Added INFO-level logging to diagnose why items arrive as "own items":

- **Catalog sample** — logs first 8 entries after loading so we can see
  the actual article_id format (`name→article_id`)
- **Per-item matching** — logs `matched: 'chicken breast' → 'article_id'`
  or `NO MATCH for 'chicken breast'` at INFO level for every item pushed

Check the Logs page after the next Bring! push to see what the catalog
contains and whether items are matching. This will confirm whether the
issue is the catalog not loading, wrong article_id format, or no name matches.

VERSION bumped to 10.77.

---

## Phase 10 — Patch 76: fix Bring! categorisation — send article_id not name

### Bug fix

Items in Bring! were still all "own items" with no grocery section. Root cause:
`_build_catalog_lookup` built `{name: name}` — we sent the translated name
("Chicken Breast") as `itemId`. Bring! treats any unrecognised string as an
"own item" even when it looks like a catalog name.

The correct approach: build `{name_lower: article_id}` and send the
**article_id** (the key from `articles.en-US.json`) as `itemId`. Bring! maps
article IDs to their catalog entries with predefined grocery sections
(Meat & Fish, Produce, Dairy, Bakery, etc.).

`_match_catalog` now returns `Optional[str]` (the article_id, or None on no
match). The send loop uses `article_id` when found and falls back to the
raw ingredient name (own item) when not. Debug logging added to diagnose
matches and misses per item.

VERSION bumped to 10.76.

---

## Phase 10 — Patch 75: confirm step servings redesign

### Improvement

**Confirm step recipe cards completely redesigned for servings clarity:**

Each recipe now shows:
- **Base servings** — the recipe's original yield (e.g. "Base: 4")  
- **Target servings stepper** — large +/− buttons with the serving count
  prominently displayed; defaults to household size, adjustable per recipe
- **Scale badge** — green ×1.5 (scaling up) or amber ×0.8 (scaling down);
  "×1 (as written)" when no scaling needed
- Cook time, carbs, and shopping count in the subtitle row

The scale factor is calculated live as `round(target / base, 1)` and shown
inline so it's clear what the shopping list will receive. After locking in,
the confirmed servings count shows next to each recipe in the import results
panel.

The header note explains: "Adjust servings per recipe — the shopping list
will scale ingredients accordingly."

VERSION bumped to 10.75.

---

## Phase 10 — Patch 74: fix blank page — numPeople state undeclared

### Bug fix

Patch 73 added `numPeople` state to `PlannerPage` but the `useState(4)`
declaration and the household load (`GET /households/{hid}`) were missing
from the committed file — only the `useEffect` that used `numPeople` was
written, causing an immediate `ReferenceError` and a blank page.

Added:
- `const [numPeople, setNumPeople] = useState(4)` in PlannerPage
- `get('/households/${hid}').then(h => setNumPeople(h.num_people))`
  in the mount useEffect

VERSION bumped to 10.74.

---

## Phase 10 — Patch 73: auto-scale recipe servings to household size

### Improvement

The confirm step serving inputs now default to the household's `num_people`
setting rather than the recipe's base serving count. When a recipe is added
to the confirmed list, a `useEffect` pre-populates `servingOverrides` for
all confirmed recipes with the household size — so the shopping list scales
correctly immediately without any manual adjustment.

The household's `num_people` is loaded at PlannerPage mount via
`GET /households/{hid}` and stored as `numPeople` state (defaults to 4
while loading). Users can still override per-recipe from the confirm step.

The base serving count ("base: 4 servings") is still shown as a reference
alongside the adjustable input.

VERSION bumped to 10.73.

---

## Phase 10 — Patch 72: fix Bring! catalog loading — items now categorised

### Bug fix

Bring! items were still showing as uncategorised "own items" despite the
catalog matching code added in Patch 62. Root cause: 

`reload_article_translations()` builds its list of locales to load from
`user_list_settings`, which was never populated (we hadn't called
`reload_user_list_settings()` first). With empty settings the list fell
back to just `[user_locale]`. The library then **skips** `de-CH` (the
Bring! default locale) because it expects a local file — so if the account
locale was `de-CH`, zero catalog files were downloaded and
`_Bring__translations` stayed empty.

Fix: before loading translations, call
`set_list_article_language(listUuid, "en-US")` to explicitly set the
list's item language, then `reload_user_list_settings()` to reflect it,
then `reload_article_translations()`. This forces the English catalog to
be downloaded. Added logging for catalog size and a warning if it's empty.

VERSION bumped to 10.72.

---

## Phase 10 — Patch 71: fix confirm step blank — servingOverrides in wrong component

### Bug fix

`servingOverrides` state was declared inside `RecipeSearchPage` but used
inside `PlannerPage` — causing a `ReferenceError` that crashed the confirm
step with a blank page and no console output.

Fixed: `servingOverrides` / `setServingOverrides` moved to `PlannerPage`
where it belongs (lines 608 and 868 use it). `RecipeSearchPage` gets its
own separate `searchServings` / `setSearchServings` local state for the
serving adjustment on the search add flow.

VERSION bumped to 10.71.

---

## Phase 10 — Patch 70: fix _make_yaml scope; fix confirm page blank

### Bug fixes

**`_make_yaml` not defined — protein category loading failed**
`load_yaml()` was updated to call `_make_yaml()` for a fresh ruamel
instance, but `_make_yaml` was never defined in the file. Added the
function definition before `load_yaml` so it's in scope at call time.

**Confirm step blank — wrong prefs field name**
The serving input default used `prefs?.default_num_people` which doesn't
exist on the Preferences object (the field is `num_people` on Household,
not Preferences). Changed to plain `4` as the safe fallback when no
scraped servings are available — the user can still adjust the input.

VERSION bumped to 10.70.

---

## Phase 10 — Patch 69: per-recipe servings adjustment on confirm step

### New feature

**Servings input on the Confirm step**

Each recipe on the Confirm step (Step 5) now shows a "Servings:" number
input. The default is the recipe's scraped serving count (or household
size if unknown). Adjust before clicking "Lock In" to scale that recipe's
shopping quantities independently — useful for making a double batch of one
dish or a smaller portion of another.

The override is stored as `servings_override INTEGER` on `WeeklySelection`
(auto-migrated) and applied in the shopping list generator: if an override
is set, it replaces `household.num_people` as the target when calculating
the ingredient scale factor. Works for both Pool A (Mealie) and Pool B
(scraped) recipes.

The serving adjustment in Recipe Search (Patch 67) also stores its value
via the same `servings_overrides` field in the `WeeklySelectionCreate`
payload.

VERSION bumped to 10.69.

---

## Phase 10 — Patch 68: fix confirm_selections — mealie_client.is_configured missing

### Bug fix

`confirm_selections` called `mealie_client.is_configured()` which didn't
exist — the module only had `_check_configured()` which raises rather than
returns. Added `is_configured() -> bool` as a public function that returns
`True` when both `MEALIE_BASE_URL` and `MEALIE_API_TOKEN` are set.
`_check_configured()` now delegates to it.

VERSION bumped to 10.68.

---

## Phase 10 — Patch 67: fix blank search page; servings display; YAML fix

### Bug fixes

**Recipe search page was blank**
`inPlan` state (`useState(new Set())`) and its `useEffect` loader were
missing from `RecipeSearchPage` — the JSX used `inPlan.size` which crashed
the component before anything rendered. Added the missing state, effect,
and button logic from Patch 66.

**ruamel.yaml state leakage causing warnings on unrelated files**
`load_yaml()` reused the module-level `_yaml` singleton. When one file
caused a ruamel exception that left the parser in a bad internal state,
the next file load inherited that state and also failed. Fixed by calling
`_make_yaml()` inside `load_yaml()` to create a fresh parser per call —
warnings on `rejection_reasons.yaml` and `cooking_vocabulary.yaml` should
now stop.

### New features

**🍽 Servings shown on recipe cards and search results**
`scraped_servings` now appears next to ⏱ cook time and 🌾 carbs on
suggestion cards and in Recipe Search results. Added to `SuggestedRecipe`
schema and all Pool A/B outputs.

**Serving count adjustment in Recipe Search add flow**
When a recipe has servings data, a small number input appears next to
"+ Add to plan" in Recipe Search. The default is the scraped serving count;
change it to adjust how many servings are added to the shopping list for
that recipe. The value is passed as `servings_override` in the
`history/add` payload.

VERSION bumped to 10.67.

---

## Phase 10 — Patch 66: recipe search marks current week plan status

### Improvement

The Recipe Search page now loads the current week's confirmed selections on
mount (`GET /meal-plan/selections`). Recipes already in this week's plan
show a **"✓ In this week's plan"** green badge immediately — no need to add
them again. The subtitle shows how many recipes are already planned.

After clicking **+ Add to plan**, the recipe is added to the `WeeklySelection`
table (via `history/add`) and the button updates to the green badge
immediately — the status persists when searching for other recipes in the
same session.

The button is now styled as `btn-primary` (blue) for not-yet-added recipes
to make it more prominent.

VERSION bumped to 10.66.

---

## Phase 10 — Patch 65: global recipe search page

### New feature

**🔍 Recipe Search page** (Planning → Recipe Search in nav)

Searches the full recipe database by title — all scraped stubs from
HelloFresh, Home Chef, and Mealie — not just the current week's suggestions.

- Type and press Enter or click Search
- Results ranked: exact word matches first, then alphabetical
- Each result shows cook time, carbs, protein category badge, Mealie badge,
  star rating, blocked status, and source link
- **+ This week** — add directly to the current week's plan
- **🚫** — block the recipe (same as feedback step)

Backend: `GET /api/recipes/search?q=...&household_id=...&limit=50`
searches `Recipe.title` with SQLAlchemy `contains`, over-fetches and
re-ranks by exact word boundary match, returns rejection/rating status
for the household.

VERSION bumped to 10.65.

---

## Phase 10 — Patch 64: suggestion search; unblock from Past Meals

### New features

**🔍 Search on Suggestions page**

A search input appears in the suggestions step header. Typing filters
recipes by title in real-time — protein category groups update to reflect
only matching recipes. Clearing the search (✕ button) restores the full
list. The filter is client-side so it works instantly without a re-fetch.

**✅ Unblock recipes from Past Meals page**

The 📆 Past Meals page now shows a "🚫 Blocked Recipes" card at the bottom
listing all permanently blocked recipes. Each row has:
- **✅ Unblock** — removes the permanent rejection record so the recipe can
  appear in suggestions again
- **+ This week** — optionally add it directly to the current week's plan

The history endpoint (`GET /meal-plan/history`) now returns
`{weeks: [...], blocked: [...]}` instead of a plain array. The frontend
handles both formats for backwards compatibility.

New backend endpoint: `DELETE /api/recipes/{recipe_id}/reject?household_id=`
removes all permanent rejections for a recipe+household pair.

VERSION bumped to 10.64.

---

## Phase 10 — Patch 63: fix carb scraping; fix week picker timezone; TZ env var

### Bug fixes

**Carb data never populated — nutrition not extracted from recipe-scrapers**

`_scrape_recipe()` called `scraper.title()`, `scraper.ingredients()`, etc.
but never called `scraper.nutrients()`. The returned dict had no `nutrition`
key, so `_update_row_from_detail()` always got an empty dict and
`scraped_carbs` was never set. Fixed: `scraper.nutrients()` is now called
and the result included in the returned dict as `nutrition`. Existing stubs
need a re-scrape (nightly job or manual ⚡ Scrape) to populate carb data.

**Week picker starts on wrong day — UTC vs local timezone**

All date calculations used `d.toISOString().split('T')[0]` which always
returns the UTC date. Users in UTC-5 to UTC-12 saw Tuesday instead of
Monday because the UTC date was ahead of their local date. Fixed by
introducing `localISO(d)` — a helper that formats dates using local time
(`getFullYear/getMonth/getDate`) rather than UTC. Applied to:
- `weekMonday()` — default week initialisation
- Week picker offset buttons
- Pantry expiry `today` comparison
- Pantry expiry "soon" (7-day) threshold

**TZ environment variable added to Unraid template**

New "Timezone" field (default `America/Los_Angeles`, Display: always) so
the container's system timezone matches the host. This also fixes the
nightly scrape schedule (3 AM runs in the correct local timezone) and any
Python `datetime` comparisons in the backend that depend on local time.

VERSION bumped to 10.63.

---

## Phase 10 — Patch 62: Bring! catalog matching for ingredient categorisation

### Bug fix

Shopping list items pushed to Bring! were all appearing as uncategorised
"own items" (no Produce / Dairy / Meat section). Bring! only auto-categorises
items when the name exactly matches an entry in their article catalog — our
parsed ingredient names ("boneless chicken breast", "garlic cloves") didn't
match exactly.

**Fix:** after login, `reload_article_translations()` is called to load
Bring!'s article catalog for the user's locale. `_build_catalog_lookup()`
inverts this into a `{lower_name: canonical_name}` reverse index.
`_match_catalog()` then tries three strategies in order:

1. Exact match (case-insensitive)
2. Catalog entry contained in our name — e.g. "boneless chicken breast" →
   "Chicken Breast" (picks the longest/most specific match)
3. Our name contained in a catalog entry — e.g. "garlic" → "Garlic"

If no match is found the original name is used (becomes an "own item" as
before). Matched names are logged at DEBUG level for diagnostics.

The catalog contains ~1,000+ entries per locale and loads in ~200 ms;
it runs once per push operation.

VERSION bumped to 10.62.

---

## Phase 10 — Patch 61: background Mealie import + recipe categories

### New features

**Background Mealie import**

`POST /meal-plan/selections` (confirm) now saves `WeeklySelection` and
`MealPlanEntry` rows synchronously then schedules the Mealie import as a
FastAPI `BackgroundTask`. The response returns immediately with status
`"queued"` for recipes pending import — the user can proceed to the
shopping list without waiting. The shopping list uses scraped ingredients
for Pool B recipes so it works before the import completes.

Background import uses a separate `SessionLocal` DB session so the
request session can close cleanly.

**Mealie recipe categories**

When a recipe is imported, two categories are set:
- **Dinner** — always applied
- **Protein category** (Chicken, Pork, Beef, Pasta, Fish, Shellfish,
  Vegetarian) — derived from `_classify_protein()`, skips "Other"

`mealie_client.set_recipe_categories(slug, names)` and
`_get_or_create_category(name)` added — mirrors the tag find-or-create
pattern. Both are best-effort (log + continue on failure).

The `⏳ Importing in background…` status shows in the import results
panel on the Confirm step. `history/add` endpoint updated to also pass
`BackgroundTasks` through to `confirm_selections`.

VERSION bumped to 10.61.

---

## Phase 10 — Patch 60: remove artificial suggestion count cap

### Bug fix

`GET /meal-plan/suggest` had `le=50` on the `num` query parameter, causing
a 422 validation error for any request with `num > 50`. The Load More button
increments by 5 each click, so the 55th request would always fail.

Fixes:
- Backend `num` query param raised from `le=50` to `le=500`
- Frontend numSug input `max={30}` removed (no upper limit on suggestions step)
- Default suggestions preference input raised from `max={30}` to `max={200}`

VERSION bumped to 10.60.

---

## Phase 10 — Patch 59: carbs NA display; protein categories always sync; settings page move

### Bug fixes + improvements

**Carbs always shown on recipe cards**
Previously `🌾 Xg carbs` only appeared when data was present. Now always
shows `🌾 NA` when `carbs_per_serving` is null so the card layout is
consistent and the missing data is visible rather than silently absent.

**Protein categories always sync from image (code-owned)**
`protein_categories.yaml` was user-owned (only copied if missing), so
containers running before Patch 57 kept the old 7-category file and the
Sources page showed stale categories. Moved to code-owned: the entrypoint
now always syncs it from the image defaults on every container start,
same as `recipe_sources.yaml`. New categories (Pasta, Fish, Shellfish)
will appear immediately on next container restart without needing a rebuild.

**Protein category ordering moved to Preferences page**
The "🥩 Protein Category Order" UI has moved from the Sources page to the
Preferences page (Settings → Protein Groups tab). Ordering is still global
(writes to `protein_categories.yaml`), just displayed in a more logical
location alongside other household-level preferences.

VERSION bumped to 10.59.

---

## Phase 10 — Patch 58: pasta/fish/shellfish categories; scrape block; auto-skip feedback; concurrent discovery

### New features

**Pasta + Fish/Shellfish split protein categories**

Seven categories become nine:
- 🍝 Pasta (order 5) — pasta, spaghetti, fettuccine, gnocchi, noodle, ramen, udon, pad thai, lo mein, etc.
- 🐟 Fish (order 6) — salmon, tuna, cod, tilapia, halibut, trout, mahi, sea bass, haddock, swordfish, snapper, etc.
- 🦐 Shellfish (order 7) — shrimp, prawn, crab, lobster, scallop, clam, mussel, squid, calamari, oyster, etc.

Final order: Chicken → Pork → Turkey → Beef → Pasta → Fish → Shellfish → Vegetarian → Other.

**Block planning while scraping**

`GET /meal-plan/suggest` now returns `503 Service Unavailable` if a scrape
is currently running. The Generate Suggestions button checks scrape status
before firing and shows a warning banner if a scrape is active, with a
"Check" button to re-poll. Button is disabled until scraping completes.

**Auto-skip Last Week Feedback if nothing to review**

If `pending-feedback` returns zero items, Step 1 is skipped automatically
and the planner advances directly to Step 2 (Pantry Review). No flash of
the empty-state card. On error, also skips forward gracefully.

**Concurrent category page discovery**

Phase 1 (fetching category/directory pages) now uses `ThreadPoolExecutor`
with one worker per source (capped at 4). Category pages from different
sources hit different domains so there is no rate-limit risk. Expected
speedup: 3–4× for the discovery phase (57 pages across 2 sources).
Recipe scraping (Phase 2) remains sequential to respect per-site limits.

New helper `recipe_discovery.is_scraping()` uses a non-blocking lock
acquire to check if a scrape is in progress without blocking the caller.

VERSION bumped to 10.58.

---

## Phase 10 — Patch 57: vegetarian default classification + carbs on recipe cards

### Bug fix

**Unclassified recipes default to Vegetarian, not Other**

The protein classifier now distinguishes between:
- **No animal protein detected** → `vegetarian` (pasta, salads, soups, grain bowls)
- **Unlisted animal protein detected** → `other` (lamb, duck, venison, bison, etc.)

`_OTHER_PROTEIN_KEYWORDS` catches proteins not in the standard categories.
If none of these appear in the title or tokens either, the recipe defaults
to vegetarian — which is correct for plant-based dishes.

The hardcoded `_PROTEIN_DEFAULTS` in `config_files.py` updated to include
unlisted protein keywords on the "Other" category.

Vegetarian keyword matching is unchanged; explicit vegetarian keywords still
trigger the vegetarian category first.

### New feature

**🌾 Carbs per serving on recipe cards**

Displayed next to score, cook time, and shopping count on every recipe
suggestion card. Populated from the `carbohydrateContent` field in the
recipe's JSON-LD nutrition block (scraped at discovery time).

New DB column `scraped_carbs REAL` (auto-migrated). Existing stubs will
show carbs after the next nightly re-scrape. Added to `SuggestedRecipe`
schema and both Pool A and Pool B suggestion outputs.

VERSION bumped to 10.57.

---

## Phase 10 — Patch 56: fix Past Meals rating and block not persisting

### Bug fixes

**Rating called wrong endpoint — 404 on every star click**

The rate buttons on the Past Meals page and Last Week Feedback step were
calling `POST /meal-plan/entries/{id}/rate` but the correct endpoint is
`POST /meal-plan/entries/{id}/review`. The 404 response was caught by the
error handler so the toast never fired, and `historyDone` was never set —
clicks appeared to do nothing.

Fixed in both places: feedback step (Step 1) and Past Meals page.

**`entry_id` null for some recipes — rating silently skipped**

The history endpoint looked up `MealPlanEntry` by exact `(household_id,
recipe_id, week_start_date)` match. For older data where the entry's
week might not match the selection's week, the lookup returned `None`
→ `entry_id: null` → the frontend guard `if(!r.entry_id)` returned early.

Added a fallback: if the exact-week query returns nothing, look up any
`MealPlanEntry` for the same recipe and household (most recent first).

VERSION bumped to 10.56.

---

## Phase 10 — Patch 55: fix protein grouping — field stripped by Pydantic schema

### Bug fix

All suggestions were showing under "Other" despite correct classification.

Root cause: `GET /meal-plan/suggest` uses `response_model=schemas.WeeklySuggestion`
→ `SuggestedRecipe`. `protein_category` was not in the `SuggestedRecipe`
schema, so Pydantic silently stripped it from every response. The frontend
received `undefined` for every recipe and fell back to `'other'`.

Fix: added `protein_category: Optional[str] = "other"` to `SuggestedRecipe`.
Classification now flows through correctly: Chicken, Pork, Beef, Seafood,
Vegetarian, Other.

VERSION bumped to 10.55.

---

## Phase 10 — Patch 54: fix protein classification — hardcoded fallback defaults

### Bug fix

All recipes were being grouped under "Other" because `get_protein_categories()`
returned an empty list when `protein_categories.yaml` wasn't present in the
running container (containers built before Patch 22 lack the file).

Fixed by adding `_PROTEIN_DEFAULTS` — a hardcoded list of the 7 standard
categories — as a fallback when the YAML file is missing or empty.
Classification now works immediately on any running container without
requiring a rebuild. After a rebuild the YAML file takes precedence and
user edits from the Sources page are honoured.

---

## Phase 10 — Patch 53: fix default suggestions count + feedback dedup

### Bug fixes

**Default number of suggestions not applied**

`numSug` was hardcoded to `useState(10)` — the household preference
`default_num_suggestions` was never used for the initial value because it
loads asynchronously. Fixed: the prefs fetch callback now calls
`setNumSug(p.default_num_suggestions)` immediately after `setPrefs(p)`,
so the configured default is applied as soon as prefs resolve.

**Rated/blocked meals still appearing in planner feedback**

`pending-feedback` filtered `MealPlanEntry.rating.is_(None)` on individual
entries. If a recipe was selected in multiple weeks, rating one week's entry
left other entries (same recipe, different week) still appearing as
unreviewed. Also, ratings set on the Past Meals page weren't suppressing
the recipe in the planner feedback step.

Fixed: the query now pre-computes `rated_ids` — the set of all recipe_ids
that have ANY rated MealPlanEntry for this household — and excludes them
entirely via `recipe_id NOT IN (...)`. Combined with `blocked_ids`, the
`processed_ids` set ensures a recipe disappears from the feedback step as
soon as it's rated or blocked anywhere in the app.

---

## Phase 10 — Patch 52: continuous feedback across all past meals

### Changes

**`GET /meal-plan/pending-feedback` — all unreviewed meals, not just last week**

The feedback step now returns every past meal that hasn't been rated or
permanently blocked, sorted most-recent-week first and deduped by recipe
(same dish served across multiple weeks appears once). The current planning
week is excluded.

**Past Meals page — rate and block actions**

Each recipe on the 📆 Past Meals page now shows:
- ⭐ Star rating (1–5) — pushes to Mealie, marks as favourite if ≥ threshold
- 🚫 Block — permanently rejects from future suggestions  
- Already-rated recipes show their star badge; already-blocked show 🚫 Blocked

History endpoint enhanced with `entry_id`, `rating`, and `is_blocked` fields.

**Feedback step — shows week date per card**

Each card in the Step 1 feedback list now shows the week the meal was
served (📅 Mon dd mmm yyyy) so it's clear which meals are being reviewed.
Description updated from "last week" to "all meals not yet rated".

---

## Phase 10 — Patch 51: fix blocked recipes not removed from feedback list

### Bug fix

After clicking 🚫 Block or 🔄 Make again this week in the Last Week
Feedback step, the recipe card remained visible (only showing a badge).
Fixed: both actions now remove the card from the feedback list after a
400 ms delay (enough time for the toast to appear and the user to see the
confirmation before it disappears).

Rating (⭐) keeps the card visible so the user can adjust stars.

---

## Phase 10 — Patch 50: protein category grouping in suggestions

### New feature

**Suggestions grouped by protein type**

Recipes in the suggestion list are now grouped under category headers
(🍗 Chicken, 🐷 Pork, 🦃 Turkey, 🥩 Beef, 🐟 Seafood, 🥦 Vegetarian,
🍽️ Other) based on keyword matching against the recipe title and
ingredient tokens.

Classification priority:
1. Title keyword match (strongest signal, first-match wins by category order)
2. Ingredient token match (most hits wins)
3. Falls back to "Other"

**Configurable order via Sources page**

The "🥩 Protein Category Order" section on the Sources page lets you:
- Reorder categories with ↑↓ buttons or by editing the order number
- Toggle categories on/off (hidden categories merge into "Other")
- Save changes to `protein_categories.yaml`

Default order: Chicken (1) → Pork (2) → Turkey (3) → Beef (3) →
Seafood (4) → Vegetarian (5) → Other (6).

**New files / endpoints:**
- `backend/app/data/protein_categories.yaml` — default config (code-owned)
- `GET /config/protein-categories` / `PUT /config/protein-categories`
- `config_files.get_protein_categories()` / `save_protein_categories()`
- `recipe_discovery._classify_protein(title, tokens)` used in both Pool A
  (Mealie favourites) and Pool B (discovered) suggestion outputs

`protein_categories.yaml` is user-owned — copied to `/data/` on first
container start, never overwritten by the entrypoint.

**VERSION bumped to 10.50**

---

## Phase 10 — Patch 49: fix Block action in Last Week Feedback

### Bug fix

The 🚫 Block button on the Last Week Feedback step was sending
`{reason: 'disliked', permanent: true}` but the reject endpoint expects
`{reason_category: 'dislike'}` (the key from `rejection_reasons.yaml`).
Fixed the payload to use `reason_category: 'dislike'` which is the
permanent rejection key.

---

## Phase 10 — Patch 48: fix print pantry list blank output

### Bug fix

Print Pantry List on the shopping list page was generating a blank table.
Root cause: the button relied on the `pantry` React state loaded at mount,
which could be empty or stale by the time the user reaches the shopping list
step.

Fixed: the onClick is now `async` and fetches fresh pantry data directly
from `GET /pantry?household_id=...` at print time. Falls back to cached
state on error. Shows a warning toast if there are no items to print, and
adds an item count line under the heading.

---

## Phase 10 — Patch 47: week picker + last week feedback step

### New features

**Step 0 — Select Week**
The planner now opens with a week picker showing the current week plus the
next 3 Mondays as buttons. Selecting a week sets it as the planning target
for the entire session. The week display in the page header updates live.

**Step 1 — Last Week Feedback**
After selecting a week, the planner fetches meals from the PREVIOUS week
(`GET /meal-plan/pending-feedback`) and shows them for review before
planning begins. For each meal:
- ⭐ **Rate (1–5 stars)** — calls `POST /meal-plan/entries/{id}/rate`,
  pushed to Mealie; 4★+ marks the recipe as a favourite
- 🚫 **Block** — calls `POST /recipes/{id}/reject` with `permanent: true`;
  recipe is suppressed from future suggestions
- 🔄 **Make again this week** — calls `POST /meal-plan/history/add` to
  add the recipe directly to the current week's confirmed plan

All existing steps shift up by 2:
- Pantry Review → Step 2
- Week Intent → Step 3
- Suggestions → Step 4
- Confirm → Step 5
- Shopping List → Step 6

New backend endpoint: `GET /meal-plan/pending-feedback?household_id=&week_start_date=`

---

## Phase 10 — Patch 45: Ollama integration for ingredient normalisation

### New feature

**Optional local LLM ingredient normalisation via Ollama**

When `OLLAMA_BASE_URL` is set, the shopping list generator calls the local
Ollama instance after ingredient aggregation (Step 3b) to canonicalise
ingredient names before pantry matching and package rounding:

- `"boneless skinless chicken breast"` → `"chicken breast"`
- `"yellow onion"` → `"onion"`
- `"parmigiano-reggiano"` → `"parmesan"`
- Meaningful distinctions preserved: `"cherry tomato"` ≠ `"roma tomato"`

The call is a single batch request per shopping list (not per ingredient),
returning a JSON mapping. If Ollama is unavailable or returns malformed
output, the code falls back to the existing deterministic behaviour
silently.

**New module** `backend/app/ollama_client.py`:
- `is_configured()` — checks if `OLLAMA_BASE_URL` is set
- `is_available()` — health check against `/api/tags`
- `generate(prompt, model, expect_json)` — raw completion
- `normalize_ingredient_names(names)` — ingredient normalisation

**New environment variables** (all optional):
- `OLLAMA_BASE_URL` — e.g. `http://192.168.111.189:11434`
- `OLLAMA_MODEL` — default `qwen3:latest`
- `OLLAMA_TIMEOUT` — default `30` seconds

**Unraid template** — three new advanced fields added for the above.
Ollama status (URL, model, available) now included in `GET /config/version`
response so the UI can surface it.

Recommended model: `qwen3:latest` (already installed). `gemma3:4b` is a
fast fallback. No new model installation required.

---

## Phase 10 — Patch 44: fix unit words appearing in ingredient names

### Bug fix

Unit words like "teaspoon", "tablespoon", "ounce" were leaking into the
ingredient name on the shopping list. Root cause: the previous regex
approach in `_extract_ingredients_from_raw` used two separate operations
(strip qty+unit, then extract unit separately) that could get out of sync,
especially for formats like `"1 Teaspoon(s) Salt"` where the `(s)` suffix
broke the unit-stripping regex.

Replaced with a single `_ING_FULL_RE` regex that captures `qty`, `unit`,
and `name` in one match, handling:
- `"2 unit(s) Garlic Cloves"` → garlic cloves (unit/each → no unit)
- `"1 Teaspoon(s) Salt"` → 1 tsp salt
- `"3 tablespoons of butter"` → 3 tbsp butter ("of" stripped)
- `"1 (15 oz) can black beans"` → 1 can black beans (paren qty stripped first)
- `"2 cloves garlic, minced"` → 2 cloves garlic (comma suffix stripped)
- `"salt and pepper to taste"` → no qty, name preserved as-is

All 12 test cases pass.

---

## Phase 10 — Patch 43: use scraped ingredients for shopping list (bypass Mealie re-scrape)

### Architecture change

The shopping list generator now uses the ingredient strings stored in
`Recipe.scraped_ingredients_json` (captured by recipe-scrapers at
discovery time) as the primary source for ingredient data, instead of
re-fetching from Mealie.

**Why:** Mealie's URL importer does its own scraping pass which often
stores `quantity: null` on ingredients it can't parse structurally.
recipe-scrapers captures the full raw note string ("2 cups flour",
"1/2 tsp salt") which is far more reliably parseable.

**New function** `_extract_ingredients_from_raw()` parses raw ingredient
strings: strips leading quantity (including fractions like 1/2), extracts
unit keyword, normalizes the ingredient name using the same pipeline as
the scoring engine.

**Logic:**
- Pool B / discovered recipes — have `scraped_ingredients_json` →
  use raw strings directly, no Mealie API call needed
- Pool A / Mealie-native recipes — no local scrape → fall back to
  Mealie as before

Also adds `_parse_servings_str()` to parse our stored `scraped_servings`
value (e.g. "4 servings") for the scale calculation.

---

## Phase 10 — Patch 42: fix shopping list "as needed" quantities

### Bug fix

Shopping list items showing "as needed" instead of quantities.

Root cause: when Mealie imports a recipe from URL and the scraper cannot
parse the structured ingredient format, it stores `quantity: null` on the
ingredient row. The shopping list extractor treated null as 0, which
`_round_to_package` converted to `None`, producing "as needed" in the UI.

Fix: `_extract_ingredients` now falls back to parsing the `note` field
(the raw ingredient string Mealie always stores) when `quantity` is null.
The fallback regex extracts a leading number (including fractions like
½, 1/2) and a unit keyword (cups, tbsp, tsp, oz, g, cloves, etc.) from
strings like `"2 cups flour"`, `"1/2 tsp salt"`, `"3 cloves garlic"`.
Ingredients with genuinely no quantity (e.g. `"salt and pepper"`) still
correctly show "as needed".

---

## Phase 10 — Patch 41: fix missing close button on print windows

### Bug fix

The Patch 39 regex substitution used to add "← Close print window" links
used a pattern that didn't match the escaped `<\/script>` sequence inside
JavaScript template literals. As a result, only the pantry print window
had the close button; the single recipe, print-all, and shopping list
print windows did not.

All four print windows now have a "← Close print window" link inserted
directly before the `window.print()` call. The link is hidden by
`@media print` so it doesn't appear on the printed page itself.

---

## Phase 10 — Patch 40: fix extraBuyItems + client error logging

### Bug fixes

**`setExtraBuyItems` not defined** — Shopping list "Add to buy list" feature
was broken because the `extraBuyItems` state declaration was lost during a
sync. Re-added `const [extraBuyItems, setExtraBuyItems] = useState([])` to
`PlannerPage`.

### New feature

**All UI errors forwarded to the Logs page**

A new `logError(message, context)` helper POSTs every API error to
`POST /api/logs/client`, which writes it into the backend ring buffer at
the appropriate log level. This means any failed API call (import, scrape,
shopping list generation, etc.) now appears on the **Logs** page with label
`client` alongside backend errors, making it much easier to diagnose issues
without opening the browser console.

`POST /api/logs/client` added to `main.py` — accepts `{level, message,
context}` and logs via the Python `client` logger.

---

## Phase 10 — Patch 39: print UX, print pantry move, past meals page, version link

### Bug fixes

**Print windows now have a "← Close print window" link**
All four print functions (single recipe card, print-all recipes, print
shopping list, print pantry) now include a "← Close print window" link
inside the printed page. After the print dialog closes the link is visible
and navigates back. The main app tab is always preserved since all print
windows open with `window.open('','_blank')`.

**Print Pantry moved to Shopping List page (Step 4)**
The 🖨️ Print Pantry List button has been moved from the Confirm step
(Step 3) to the Shopping List step (Step 4), alongside the existing print
shopping list button. This is a more natural placement — you'd want to
print your pantry reference while reviewing the shopping list.

### New feature

**📆 Past Meals page**
A new "Past Meals" page (under Planning in the nav) shows every recipe
selected in previous weeks, grouped by week date. Each recipe shows title,
cook time, Mealie status, and a source link. Clicking **+ Add to this
week** imports the recipe directly into the current week's plan (same
import flow as confirm-selections) without needing to go through the
suggestion engine.

Backend: `GET /meal-plan/history` returns past selections grouped by week,
deduped. `POST /meal-plan/history/add` reuses the confirm-selections flow
to import and tag the recipe.

### Improvement

**Version indicator — brighter color + GitHub hyperlink**
The version string in the sidebar footer and mobile topbar now renders in
`#60a5fa` / `#93c5fd` (blue, readable against the dark nav) and links to
`https://github.com/rgabrielson11/recipe-planner` in a new tab.

---

## Phase 10 — Patch 38: remove Marley Spoon source

### Change

Marley Spoon removed as a discovery source.

Investigation showed that individual recipe pages are JavaScript-rendered
and return an empty shell to the scraper — no ingredients or instructions
are available without either a headless browser or a `remember_spree_user_token`
subscriber cookie. A public Contentful API exists (used in Marley Spoon's
hiring coding challenges) but contains only a small historical catalog
unrelated to the current weekly menu.

Without ingredients, Marley Spoon recipes cannot be used for pantry
scoring, shopping list generation, or recipe printing — the core
functions of the app.

Removed:
- `_MARLEYSPOON_MEAL_RE` regex and `_is_marleyspoon_host()` function
- Marley Spoon branch in `_looks_like_recipe_url()`
- `_ms_week_urls()` dynamic week expansion in `collect_and_scrape()`
- Marley Spoon entry in `recipe_sources.yaml`

HelloFresh and Home Chef remain as the two discovery sources.

---

## Phase 10 — Patch 37: fix circular JSON error on Generate Suggestions

### Bug fix

**"Converting circular structure to JSON" crash on Generate Suggestions and Refresh**

Root cause: in Patch 35 `loadSuggestions` was given a `countOverride`
parameter so the Load More button could pass the new count directly. Two
buttons still used the bare `onClick={loadSuggestions}` pattern (no arrow
wrapper), which causes React to pass the SyntheticEvent as the first
argument. Since `countOverride ?? numSug` evaluates the event as truthy,
`n` became the SyntheticEvent object instead of a number. That object was
then included in the POST body — `num_suggestions: event` — and
`JSON.stringify` hit the circular reference: SyntheticEvent →
nativeEvent.target → HTMLButtonElement → __reactFiber$ → circular.

Fix: wrapped both bare `onClick={loadSuggestions}` calls in arrow
functions (`onClick={()=>loadSuggestions()}`) so no argument is passed and
`countOverride` defaults to `undefined`, falling back to `numSug` as
intended.

Affected buttons: **Generate Suggestions** and **↺ Refresh**.

---

## Phase 10 — Patch 36: version display in nav

### New feature

**Version string shown in the sidebar and mobile topbar**

- `backend/VERSION` file tracks the current version (`10.35`)
- `GET /api/version` endpoint reads `VERSION` from `/app/VERSION`
  (baked into the Docker image) and also returns the git short hash
  when running from a git checkout
- Desktop: version shown at the bottom of the sidebar nav in small text
  (e.g. `v10.35 (a4998aa)`)
- Mobile: version shown in the topbar next to the page label
- `backend/Dockerfile` now copies `VERSION` to `/app/VERSION` at build
  time so the correct version is always available inside the container

To update the version with each future patch, bump `backend/VERSION`.

---

## Phase 10 — Patch 35: fix Load More suggestion count

### Bug fix

The **➕ Load N suggestions** button was always loading 5 fewer recipes
than its label promised. Root cause: `setNumSug(next)` schedules a React
state update asynchronously, but `loadSuggestions()` fired immediately
after in the same closure, still reading the stale `numSug` value.

Fixed by giving `loadSuggestions` an optional `countOverride` parameter.
The Load More button now passes the new count directly:
`loadSuggestions(numSug + 5)` — so the API calls always use the intended
number regardless of when React flushes the state update.

---

## Phase 10 — Patch 34: fix mobile layout — missing state declarations

### Bug fix

The mobile layout patch (Patch 33) was applied from an incomplete patch
file. The deployed commit was missing three pieces:

- `const [navOpen,setNavOpen]=useState(false)` — App state for tracking
  whether the drawer is open
- `const pageLabel=NAV.find(n=>n.key===page)?.label||''` — current page
  label shown in the mobile top bar
- `Nav` component signature updated from `({page,setPage})` to
  `({page,setPage,navOpen,onClose})` with the overlay `<div>` and
  `nav-open` class toggling

Without these the app crashed on load on both desktop and mobile.

---

## Phase 10 — Patch 33: mobile-responsive layout

### New feature

**Full mobile support — hamburger drawer navigation**

On screens ≤ 639 px wide:
- The sidebar hides off-screen (`transform: translateX(-100%)`)
- A dark top bar appears with a ☰ hamburger button, the app name, and
  the current page label
- Tapping ☰ slides the nav in as a drawer overlay; tapping the overlay
  or any nav item closes it
- `.main` expands to full width (`margin-left: 0`, reduced padding)

Responsive grid fixes applied via `@media(max-width:639px)`:
- `.form-row` and `.grid2` collapse to single column
- `.table` uses smaller padding and font size
- `.card` padding reduced; `.step` bar text shrinks
- `.modal` caps at 95 vw

`Nav` component updated to accept `navOpen` and `onClose` props and
render the overlay `<div>` alongside the `<nav>`.
`App` gains `navOpen` state, `pageLabel` for the top bar, and passes
both to `Nav`.

---

## Phase 10 — Patch 32: household delete on Database page

### New feature

**🏠 Households section on the Database page**

Lists all households with name, people count, and ID. Each row has a 🗑️
button that expands inline to a "Delete all data?" / Cancel confirmation
before calling `DELETE /households/{id}`.

Deleting a household removes its pantry items, preferences, weekly
selections, intents, and meal plan history (all cascade via FK). The
shared recipe stub cache is unaffected.

If the deleted household is the currently active one (matches
`localStorage.householdId`), the entry is cleared and the page reloads
so the household gate re-appears for a fresh selection or creation.

The `DELETE /households/{household_id}` endpoint already existed in the
backend — this patch adds the UI only.

---

## Phase 10 — Patch 31: Marley Spoon source + dynamic week URLs

### New features

**Marley Spoon added as a third discovery source**

`recipe_discovery.py` — new `_MARLEYSPOON_MEAL_RE` regex recognises
`/menu/{numeric-id}-{slug}` recipe URLs. `_is_marleyspoon_host()` and a
new branch in `_looks_like_recipe_url` route Marley Spoon URLs through
the meal pattern, rejecting the bare `/menu` hub page and marketing pages.

`recipe_sources.yaml` — single base URL `https://marleyspoon.com/menu`.
The weekly menu page is server-rendered and returns 100+ recipe links per
week with no login required. Individual recipe pages are tried with
`recipe-scrapers` JSON-LD fallback; failures are silent.

**Dynamic week URL expansion — no stale dates**

At scrape time `_ms_week_urls()` computes the most recent Monday and
expands the base URL into 4 weekly URLs (current week + 3 upcoming
Mondays). The YAML never needs manual date updates.

---

## Phase 10 — Patch 30: servings shown on recipe prints

### New feature

Recipe print views (single card and print-all) now show serving size in
the header line alongside cook time and source URL — e.g. `⏱ 35 min · 🍽 4 servings`.

Added `scraped_servings TEXT` column to the `Recipe` model (auto-migrated).
`_update_row_from_detail` stores the value from `scraper.yields()`.
`get_print_data` returns it from the DB and overrides with Mealie's
`recipeServings` / `recipeYield` when the recipe has been imported there.

Existing stubs will show servings after the next nightly re-scrape.

---

## Phase 10 — Patch 29: ingredient token fix + pantry buy list + pantry print

### Bug fixes

**Ingredient tokens cleaned at display time (no re-scrape needed)**

Old stubs scraped before the regex fix still stored tokens like `"unit egg"`
or `"garlic (tsp)"`. A new `_clean_stored_token()` helper is now applied
when loading `scraped_tokens_json` at score time, stripping leading
`unit`/`each` prefixes and parenthetical unit annotations from every token
before it hits the missing-ingredients list. No re-scrape required.

### New features

**"+ Add to buy list" on Pantry Check rows (Step 4 — Shopping List)**

Each item in the green "✓ on hand" Pantry Check section now has a clickable
"+ Add to buy list" action. Clicking it moves the item to a new
**🛒 Added from Pantry** section at the top of the shopping list — useful
when stock is low and you want to buy more. Click again to remove it.
Added-from-pantry items are included in the print output.

**🖨️ Print Pantry List button (Step 3 — Confirm Selections)**

A print button appears above "Lock In & Import to Mealie" that opens a
clean printable pantry snapshot (item, quantity, category, expiry) for the
current week's review.

---

## Phase 10 — Patch 28: print all selected recipes

### New feature

**🖨️ Print All Recipes button on the confirm step**

After confirming selections and importing to Mealie, a **🖨️ Print All
Recipes (N)** button appears above the Mealie Import Status card.

- Fetches full print data for all selected recipes in parallel
- Opens a single print-optimised page with a cover page ("This Week's
  Recipes") followed by each recipe on its own separate page
- Each recipe shows: title, cook time, source URL, description,
  full ingredient list, and numbered instructions
- Fires `window.print()` automatically
- Recipes missing scraped instructions fall back to title + source link
- Page breaks use both `page-break-before` (legacy) and `break-before`
  (modern) so separation works across all browsers

---

## Phase 10 — Patch 27: pantry delete inline confirmation

### Bug fix

**Pantry delete button now works reliably**

The delete button used `window.confirm()` which is silently blocked or
returns `undefined` in many browser/iframe contexts — causing the delete
to never execute. Replaced with an inline two-step confirmation in the
table row: clicking 🗑️ reveals **Yes, delete** and **Cancel** buttons
in-place. No dialog dependency, no blocking.

---

## Phase 10 — Patch 26: strip parenthetical units from ingredients

### Bug fix

`_ingredient_names_from_text()` now strips parenthetical unit annotations
that appear anywhere in the ingredient string, e.g.:

- `"garlic (tsp)"` → `"garlic"`
- `"salt (to taste)"` → `"salt"`
- `"egg (each)"` → `"egg"`
- `"butter (optional)"` → `"butter"`
- `"1 (tsp) garlic powder"` → `"garlic powder"`

The new `_paren_unit_re` pattern matches `(unit)`, `(tsp)`, `(oz)`, `(g)`,
`(optional)`, `(to taste)`, bare numbers like `(2)`, and all other common
unit/modifier annotations in parentheses. Non-unit parentheticals (e.g.
`"chicken (diced)"`) are left in place since `diced` is not in the match list.

---

## Phase 10 — Patch 25: ingredient token cleanup

### Bug fix

**Ingredient pills no longer show "unit" or leading punctuation**

`_ingredient_names_from_text()` in `recipe_discovery.py` had two issues:

- **"unit" not stripped** — Home Chef uses `unit`/`units`/`each` as the
  unit-of-measure for countable items (e.g. `"1.0 unit Eggs"`). These were
  not in the stripping regex so the pill displayed `"unit eggs"`. Fixed by
  adding `units?|each` to the unit alternation.

- **Word boundary missing** — short units like `g` (grams) were greedily
  matching the first letter of ingredient names (e.g. the `g` in `garlic`).
  Added `\b` after the unit group so it only matches standalone units.

- **Leading punctuation not stripped** — after quantity removal some strings
  started with `, `, `. `, `- ` etc. Added a secondary regex
  `^[,\.;:\-\s]+` to strip those before lowercasing.

Existing stubs will show corrected ingredient names after the next nightly
re-scrape (or manual ⚡ Scrape on the Sources page).

---

## Phase 10 — Patch 24: ingredient pill click fix

### Bug fix

**Ingredient pills now open and close correctly on a single click**

`onMouseDown` was firing on initial press, making it feel like the popup
only appeared while holding. Switched back to `onClick` on all pill buttons.
The expanded pill container now has its own `onClick={e=>e.stopPropagation()}`
so clicks on any action button never bubble up to the card's close handler.

---

## Phase 10 — Patch 23: ingredient pill popup — close + recipe removal

### Bug fix

After selecting an action from the ingredient pill popup, the popup was
staying visible. Fixed by calling `setActiveIngPop(null)` before awaiting
the API call in every action handler.

**Exclude / Dislike now removes the recipe from the suggestion list
immediately** via a new `onRemove` prop passed from `PlannerPage`:
`onRemove={id=>setSug(s=>s.filter(x=>x.recipe_id!==id))}`. No page
refresh required — the card disappears as soon as the preference is saved.

---

## Phase 10 — Patch 22: ingredient pill inline horizontal options

### Changed

Replaced the dropdown popup (hidden by card overflow) with an inline
horizontal expansion. Clicking a pill now replaces it in-place with a
yellow bar showing three colour-coded action buttons on the same line:
📌 Staple (green) · 🚫 Exclude (red) · 👎 Dislike (amber) · ✕ dismiss.

---

## Phase 10 — Patch 21: ingredient pill — add to staples / exclude / dislike

### New feature

Clicking any red "Need to buy" ingredient pill now opens an inline option
bar. Three actions available:

- **📌 Pantry staple** — `POST /pantry/staples`; ingredient assumed always
  on hand, excluded from future shopping lists
- **🚫 Never suggest** — appends to `prefs.excluded_items`; hard filter,
  recipe never shown again
- **👎 Soft dislike** — appends to `prefs.disliked_items`; −15 pts
  scoring penalty, recipe deprioritised but not hidden

---

## Phase 10 — Patch 20: ruamel YAML separator fix

### Bug fix

`recipe_sources.yaml` was triggering two ruamel warnings on every load:
- "expected a single document in the stream" — ruamel was writing a `---`
  document separator on round-trip saves then failing to re-read it
- "string index out of range" — a separate ruamel round-trip bug

Fixed in `config_files.py`:
- `_yaml.explicit_start = False` — prevents ruamel from ever writing `---`
- `_yaml.load_all(f)` takes only the first document, silently tolerating
  existing files that already have the stray separator

---

## Phase 10 — Patch 19: Database page — recipe cache stats + wipe

### New features

**🗄️ Database page** added to the Tools nav section.

**📊 Recipe Cache stats panel** — loads on page open; shows three summary
tiles (Total stubs / Mealie-linked / Rejections) and a breakdown table of
stub counts grouped by source domain with percentage share. Refreshes
automatically after a wipe.

**🧹 Wipe Recipe Cache** — two-step confirmation (click → red confirm box
→ confirm) calls `DELETE /config/recipe-cache`. Deletes all unconfirmed
stubs (`mealie_slug IS NULL`) and all rejection records; leaves preferences,
pantry, meal plan history, and Mealie-linked recipes untouched. Reports
counts in a green success banner and auto-refreshes the stats.

New endpoints: `GET /config/recipe-stats`, `DELETE /config/recipe-cache`.

---

## Phase 10 — Patch 18: print recipe shows full instructions

### Bug fix

The print view was showing ingredients only — instructions were always
empty for unconfirmed recipe stubs because:
1. `_scrape_recipe()` never called `scraper.instructions_list()`
2. No `scraped_instructions_json` column existed on the `Recipe` model
3. `get_print_data` only fetched instructions from Mealie (unavailable
   for unconfirmed stubs)

Fixed:
- `recipe_discovery.py` — `_scrape_recipe()` now calls
  `scraper.instructions_list()` with a newline-split fallback;
  `_update_row_from_detail()` stores steps to `scraped_instructions_json`
- `models.py` — new `scraped_instructions_json TEXT` column
- `database.py` — migration for the new column (auto-applied on startup)
- `routers/recipes.py` — `get_print_data` loads `scraped_instructions_json`
  as the baseline; Mealie instructions still override when available

Existing stubs will gain instructions after the next nightly re-scrape.

---

## Phase 10 — Patch 17: UNIQUE constraint hardening + Home Chef source

### Bug fixes

**UNIQUE constraint crash hardened in two places**

`matching_engine.py` — Pool A (Mealie favourites) now does a pre-check
query by `mealie_slug` before creating a local stub row. If a concurrent
suggest request already created the stub, the existing row is reused
instead of hitting the UNIQUE constraint on `recipes.source_url`. If the
flush still fails for any reason, the exception is caught, the pending
row is expunged, and the race winner is fetched instead.

`recipe_discovery.py` — the `db.flush()` for newly scraped recipes is
now wrapped in try/except with the same recovery pattern. Also added
URL trailing-slash normalization in `_extract_recipe_urls` so
`/meals/foo-bar` and `/meals/foo-bar/` are treated as the same canonical
URL and never both enter the scrape pipeline.

### New features

**Home Chef added as a second discovery source**

`recipe_discovery.py` — new `_is_homechef_host()` and `_HOMECHEF_MEAL_RE`
recognise Home Chef's `/meals/{slug}` URL pattern. Category index pages
(`/recipes/chicken`, `/recipes/beef` etc.) are correctly rejected; only
individual meal pages pass through to the scrape budget.

`recipe_sources.yaml` — 32 dinner-focused category page URLs added across
13 categories: Chicken (3 pages), Beef (3), Pork (3), Steak (2),
Poultry (2), Seafood (2), Fish (2), Shrimp, Salmon, Cod, Pasta (2),
Vegetarian (2), Customer Favorites (2), Staff Picks (2),
Calorie-Conscious (2), Carb-Conscious, Lamb. Breakfast, Dessert,
Smoothie, Salad, and Protein Packs are deliberately excluded.
Estimated ~300–400 unique dinner recipe candidates after dedup.

## Phase 10 — Patch 16: push shopping list to Bring!

### Added

**"📤 Push to Bring!" on the shopping list**

Pushes every BUY item (not pantry_check, not using_from_pantry — those
are already on hand) to a [Bring!](https://www.getbring.com) shopping
list, so the list shows up natively on your phone in a purpose-built,
multi-user, checkable grocery app instead of only in this UI. Considered
and ruled out: a direct push to Apple Reminders (no public API exists —
would require either a self-hosted CalDAV server or an on-device
Shortcut, both heavier than this) and AnyList (its only Python client is
Rust-based bindings around a reverse-engineered API — more fragile to
containerize than Bring!'s pure-Python library).

- New `backend/app/bring_client.py` — thin wrapper around the `bring-api`
  PyPI package (unofficial; also what Home Assistant's own Bring!
  integration is built on). Verified against the actual installed
  package (0.5.7) rather than assumed from its README, since the
  published release lags the docs — notably its top-level `bring_api`
  package doesn't re-export `Bring`/exceptions like the README implies;
  they're imported from submodules instead.
- `BRING_EMAIL` / `BRING_PASSWORD` env vars (`.env`, `docker-compose.yml`)
  — same pattern as `MEALIE_BASE_URL` / `MEALIE_API_TOKEN`. Leave blank to
  disable; the push button then returns a clear "not configured" error
  instead of failing silently.
- New `Preference.bring_list_name` column + migration — only needed if
  your Bring! account has more than one list; a single-list account is
  auto-selected with no configuration. Settings → Preferences has a
  "Show my Bring! lists" button (`GET /meal-plan/bring/lists`) to check
  exact spelling.
- `POST /meal-plan/shopping-list/push-to-bring` — builds the shopping
  list the same way `GET /shopping-list` does, then pushes it. Safe to
  run twice for the same week: Bring!'s add-item call updates an
  existing item's quantity in place rather than duplicating it.
- Item "specification" (the subtitle Bring! shows under each item name)
  prefers the rounded package quantity ("2 x 12 oz can") over the raw
  combined quantity ("2.33 tbsp") when a package size is configured —
  literally what to pick up off the shelf.

## Phase 10 — Patch 15: combine same ingredients in the shopping list

### Added

**New `backend/app/ingredient_utils.py`**

- `normalize_name()` — reduces a raw ingredient name or free-text line to
  a canonical grouping key: strips a leading quantity/unit, leading
  prep-instruction words ("finely chopped", "large"), a parenthetical
  aside ("(15 oz can)"), a trailing comma-appended prep note (", diced"),
  and lightly singularises. So `"Yellow Onion"`, `"yellow onions"`, and
  `"2 large yellow onions, diced"` all collapse to `"yellow onion"`
  instead of producing three separate shopping-list lines.
- `to_base()` / `from_base()` / `unit_family()` — light unit conversion
  within the volume family (tsp/tbsp/fl oz/cup/pt/qt/gal) and the mass
  family (g/kg/oz/lb) only. `"2 tbsp olive oil"` in one recipe and
  `"1 tsp olive oil"` in another now combine into one `"2.33 tbsp olive
  oil"` line instead of two. Units outside those families, or a
  name/unit combination that doesn't share a family with another entry,
  are never force-combined.
- `parse_scraped_ingredient()` — best-effort quantity/unit/name split for
  a raw scraped ingredient line, e.g. `"2 1/2 cups chopped yellow
  onion"`. Recipes not yet imported into Mealie previously stored each
  ingredient as an opaque string with no parsed quantity, so they could
  never combine with anything, in the shopping list or with each other.
  They now feed into the same aggregation as Mealie-sourced ingredients.
- `names_match()` — shared "is this the same shopping-list item?" check
  used for staple detection, tracked-pantry matching, and package-size
  rounding.

### Fixed

**Ingredients weren't combining across recipes**

- `_aggregate()` in `shopping_list.py` now groups by normalized name
  first, then merges quantities within a compatible unit family, instead
  of keying strictly on the raw (name, unit) pair straight from Mealie —
  which meant `"Onion"` and `"onions"`, or `2 tbsp` + `1 tsp` of the same
  ingredient, always produced separate buy-list lines.

**Found while testing this patch — staple/pantry matching could silently
drop a real ingredient from the buy list**

- The old staple check (`"garlic powder" in "garlic" or "garlic" in
  "garlic powder"`) is a plain substring test, so a raw ingredient like
  `"garlic"` was incorrectly classified as covered by the `"garlic
  powder"` staple entry and silently removed from the buy list, even
  though they're different products. `names_match()` now recognises the
  adjective-before-noun cases the substring check was originally meant to
  catch (`"kosher salt"` ~ `"salt"`, `"extra virgin olive oil"` ~ `"olive
  oil"`) while excluding cases where a name is followed by a
  product-changing suffix (`powder`, `extract`, `paste`, `sauce`,
  `broth`, `stock`, `seasoning`, `flakes`, `juice`, `spray`). Applied to
  staple detection, tracked-pantry matching, and package-size rounding.

## Phase 10 — Patch 14: fix blank Preferences tab

### Fixed

**Settings → Preferences/Equipment tabs rendered completely blank for any household with no `Preference` row**

- There was never a UI flow that called `POST /preferences` for a newly
  created household — only the deployment-interview docstring implied one
  existed. Any household without a row (including one recreated after a
  clean DB reset) got a silent 404 from `GET /preferences/{household_id}`,
  and the frontend swallowed it with `.catch(()=>{})`, leaving `prefs` as
  `null` forever.
- `{tab==='prefs'&&prefs&&<div>...}` (and the same pattern on the Equipment
  tab) had no fallback branch for a null `prefs` — so the tab area rendered
  nothing at all: no spinner, no error, no call to action.

### Changed

- `POST /households` now also creates a default `Preference` row for the
  new household in the same request.
- `GET /preferences/{household_id}` now auto-creates a default row on first
  read instead of 404ing, so any household that predates this patch (e.g.
  yours, recreated after the Patch 11 DB reset) self-heals the moment the
  Settings page loads — no manual DB fix needed.
- `SettingsPage` now shows a spinner while preferences are loading and a
  "Couldn't load preferences: ... [Retry]" message on genuine failure,
  instead of rendering nothing, as defense-in-depth if `GET /preferences`
  ever fails for an unrelated reason (e.g. backend down).

## Phase 10 — Patch 13: fix rating/review filter for HelloFresh; filter at score time

### Fixed

**`min_scraped_rating` / `min_scraped_reviews` were silently inert for every HelloFresh recipe**

- `recipe-scrapers`'s `HelloFresh` class implements `.ratings()` but not
  `.ratings_count()` — calling it raised `AttributeError`. The old quality
  gate wrapped both calls in one `try/except`, so that exception caused the
  entire check to be skipped and every recipe silently passed regardless of
  rating.  Since HelloFresh is now the only source, this setting has had
  zero effect since Patch 11.
- New `_extract_rating_and_reviews()`: rating and review count are now
  extracted independently, each wrapped in its own `try/except`. When
  `ratings_count()` fails, it falls back to reading the review count
  straight from the page's schema.org JSON-LD
  (`aggregateRating.ratingCount`), which HelloFresh does populate correctly
  — confirmed live (4.19★ / 1834 reviews on a sample recipe).

### Changed

**Rating/review filtering moved from scrape time to score time**

- `_scrape_recipe()` no longer rejects recipes based on rating — it always
  returns the scraped detail (with `_rating`/`_reviews` populated when
  available) so a low-rated recipe still gets written to the DB cache
  instead of being silently discarded.
- New `recipes.scraped_rating` (Float) and `recipes.scraped_reviews`
  (Integer) columns (migration included), populated at scrape time.
- `score_cached()` now applies `min_scraped_rating` / `min_scraped_reviews`
  against each stub's stored values before scoring it. This means:
  - Changing the threshold in Discovery Settings takes effect on the
    **entire cached catalog on the very next suggest run** — no waiting for
    a re-scrape cycle.
  - A stub with no rating data yet (not backfilled) passes through rather
    than being dropped, so nothing vanishes while the background job catches
    up.
  - No more wasted scrape budget repeatedly re-fetching a URL that will
    always fail the same threshold — it's scraped once, cached with its
    rating, and simply excluded from results until the threshold changes or
    the rating does.
- Stubs scraped before this patch (no `scraped_rating` yet) are now treated
  as "stale" by `collect_and_scrape()`'s refresh loop so they get their
  rating backfilled within one scrape budget instead of waiting a full
  `stub_rescrape_days` cycle.

### Where to change the threshold

Recipe Sources page → **Discovery Settings** card → "Min rating (0=off)" /
"Min reviews (0=off)". Both were already present in the UI (Patch 10-era) but
had no real effect for HelloFresh until this patch. Default remains 4.0★ /
50 reviews; set either to `0` to disable that check.

## Phase 10 — Patch 12: nightly background scraping + fast cached scoring

### Added

**Nightly background scrape job (`scrape_job.py`)**

- Daemon scheduler thread runs `collect_and_scrape()` once per day at
  `background_scrape_hour` (default 03:00 server time). Config in
  `recipe_sources.yaml` (`background_scrape_enabled`, `background_scrape_hour`,
  `background_max_scraped`) is re-read every 5 minutes — edits apply without
  restart. Shared lock guarantees no concurrent scrapes.
- Last-run stats persisted to `scrape_status.json` next to the DB; exposed
  via `GET /api/config/scrape-status`. Manual trigger via
  `POST /api/config/scrape-now` and a "Scrape Now" button + status line on
  the Recipe Sources page.

**Scrape-time ingredient tokenization**

- New `recipes.scraped_tokens_json` column (migration included): canonical
  ingredient tokens computed once at scrape time. Scoring now does
  set-intersection against the pantry instead of re-parsing ingredient text
  every run — 10K stubs score in well under a second, so DB growth doesn't
  degrade suggest latency.

**SQLite tuning (`tune_sqlite()`)**

- `PRAGMA journal_mode=WAL` so the nightly writer never blocks daytime
  suggest reads; indexes on `recipes.last_scraped_at` and
  `recipe_rejections.recipe_id`.

### Changed

**Discovery split: scraping and scoring are now decoupled**

- `discover_and_score()` is now cache-first: warm cache (any stub scraped
  within `stub_rescrape_days`) → `score_cached()` only, pure CPU, no network
  I/O, returns in ~1s. Cold cache → synchronous `collect_and_scrape()` with
  the usual progress bar, then scoring.
- `collect_and_scrape()`: crawl directory pages → refresh stale/token-less
  stubs (½ budget) → scrape new URLs (½ budget) → commit. No household
  context, no scoring.
- Timing instrumentation: `score_cached: scored N of M stubs in X ms` logged
  every suggest run so growth-vs-latency stays visible.

## Phase 10 — Patch 11: HelloFresh source; RSS discovery removed

### Changed

**Discovery now uses exactly two sources: HelloFresh + local Mealie**

- `recipe_sources.yaml` rewritten: all RSS blog sources removed; single
  `HelloFresh` source crawled via its 25 server-rendered A–Z recipe
  directory pages (`/pages/sitemap/recipes-a` … `-z`, no X). HelloFresh has
  no RSS feed and bot-gated XML sitemaps, but the HTML directory pages are
  plain link lists that fetch cleanly. The Mealie "proven favourite" pool
  is unchanged (`mealie_min_rating` / `mealie_favorites_count`).

**All RSS functionality removed**

- `recipe_discovery.py`: removed feedparser import, `_clean_feed_url`,
  `_is_valid_feed_url`, `_fetch_feed_urls_with_entries`, `_fetch_feed_urls`,
  `_is_dinner_entry`, and the entire RSS collection phase. The HTML phase is
  now Phase 1 with per-page progress reporting (5–45%).
- `routers/config.py`: removed `feed_urls` from source payloads,
  `feed_pages` from discovery settings, and the `/config/sources/discover`
  RSS autodiscovery endpoint.
- Frontend: "RSS Sources" page renamed "Recipe Sources"; feed-URL form
  field, Discover Feeds modal, and "RSS pages/feed" setting removed; copy
  updated throughout.
- `requirements.txt`: `feedparser` dropped.
- `feed_pages` config key no longer read; stale keys in deployed YAML are
  ignored harmlessly.

### Added

**HelloFresh URL validation (Gap A)**

- `_HELLOFRESH_RECIPE` pattern: HelloFresh recipe URLs must end in the
  24-char hex recipe ID (`/recipes/<slug>-651320e7…`). Hub/category pages
  (`/recipes/american-recipes`, `/eat/top-recipes`) linked from directory
  pages no longer leak into the scrape budget.

**Slug-based non-dinner filter on the HTML path (Gap B)**

- `_is_dinner_url()`: candidate URL slugs (recipe name is in the slug,
  trailing hex ID stripped, hyphens → spaces) are screened against
  `non_dinner_title_keywords` before scraping — the HTML-path equivalent of
  the old RSS title filter. Applies to every HTML source.

## Phase 10 — Patch 6: real-time progress bar via polling endpoint

### Changed

**Progress bar now shows actual backend progress (not fake stages)**

Previous: a `setInterval` cycling through 6 hardcoded labels every 900ms,
completely disconnected from real work. Stuck at "Almost done..." for minutes
on large RSS runs.

New architecture:
- `recipe_discovery.py` — thread-safe in-memory progress store
  (`_progress: dict[household_id → {pct, message}]`) with `set_progress()`,
  `get_progress()`, and `clear_progress()` helpers. `discover_and_score()`
  writes to the store at every meaningful milestone:
  - 3%  — "Building recipe catalog..."
  - 5–45% — "Fetching {source name} ({n} of {total} feeds)..." per RSS feed
  - 47%  — "Scoring {n} known recipes against your pantry..."
  - 48–54% — "Re-scraping stale recipe: {title}..." (only stale stubs)
  - 57%  — "Discovering new recipes (0 of {budget})..."
  - 57–90% — "Scraping recipe {n} of {total}: {slug}..." per new URL
  - 93%  — "Ranking and filtering suggestions..."
  - 100% — "Done!"
- `routers/meal_plan.py` — new `GET /meal-plan/suggest/progress?household_id=`
  endpoint returns the current `{pct, message}` for a household
- `index.html` — `loadSuggestions` polls the progress endpoint every 800ms
  while the main `GET /suggest` call is in-flight, updating the bar with real
  messages. Polling clears immediately when the response arrives.


## Phase 10 — Patch 5: progress bar fix + UNIQUE constraint crash

### Bug fixes

**Progress bar caused blank screen (index.html)**
The `progress` and `progressLabel` state variables were referenced in the JSX
render but never declared — the `useState` declarations and the updated
`loadSuggestions` body were both missing from the previous patch due to a
failed string replacement. React threw a ReferenceError at render time,
unmounting the entire page tree. Fixed by adding both `useState` declarations
and replacing `loadSuggestions` with the staged progress version.

**UNIQUE constraint crash on recipe suggestions (recipe_discovery.py)**
`IntegrityError: UNIQUE constraint failed: recipes.source_url` was thrown
during `GET /meal-plan/suggest` when a previously-rejected recipe's URL
re-appeared in an RSS feed. Root cause: `existing_stubs` was filtered by
`excluded_recipe_ids` (correct for Pool X scoring), but `all_known` was derived
from that same filtered list — so rejected stubs' URLs were silently absent
from the dedup set. Pool Y then treated the URL as new and tried to INSERT a
duplicate row.

Fix (two parts):
- Decoupled `all_stub_urls` (used for Pool Y dedup, includes ALL stubs) from
  `existing_stubs` (used for Pool X scoring, excludes rejected recipes)
- Added a safety-net DB lookup in `_process` before any blind INSERT: if the
  URL already exists despite passing the dedup check, the existing row is
  updated instead of crashing


## Phase 10 — Patch 4: six-fix update

### Bug fixes

**#6 — RSS Sources 500 "string index out of range"**
Added a PyYAML fallback in `config_files.load_yaml()`. If ruamel.yaml raises
any non-YAML exception during load (common ruamel round-trip bugs trigger bare
`IndexError` etc.), the loader retries with `yaml.safe_load` and logs a warning.
The config always loads now; ruamel is still used for writes so comments survive.
Added `pyyaml` to `requirements.txt`.

### New features

**#1 — Progress bar when generating suggestions**
The Generate Suggestions button now shows a staged animated progress bar while
the backend scores recipes. Six stage labels cycle at 900ms intervals
("Checking pantry...", "Scoring recipe matches...", etc.) and the bar jumps to
100% + "Done!" when the response arrives, then fades out. No backend changes.

**#2 — RSS feed discovery**
New "🔍 Discover Feeds" button on the RSS Sources page opens a modal where you
enter any food blog URL. The backend (`POST /config/sources/discover`) fetches
the page, parses `<link rel="alternate">` autodiscovery tags, and probes 10
common feed path patterns (`/feed/`, `/rss/`, `/atom.xml`, etc.). Found feeds
appear as a list; clicking "Use" pre-fills the Add Source form.

**#3 — Non-dinner keywords from rejection**
Rejecting a recipe as "Not applicable" or "Side dish" now opens a modal showing
clickable chips extracted from the recipe title (single words and bigrams, minus
stop-words). Selected chips are appended to the `non_dinner_title_keywords` list
in `recipe_sources.yaml` via `PUT /config/non-dinner-keywords`, so similar
recipes are pre-filtered from future RSS imports automatically.

**#4 — Mealie favourites at bottom of suggestions**
The final sort in `matching_engine.py` now uses `(is_favorite_int, -score)` as
the key, so newly discovered Pool B recipes float above Mealie favourites within
the same score range. Pool A (Mealie) still appears — just below new discoveries.

**#5 — Print / Save PDF shopping list**
A "🖨️ Print / Save PDF" button now appears at the bottom of the Shopping List
step. Clicking it opens a new tab with a clean print-ready HTML layout (all UI
chrome hidden via `@media print`) and immediately triggers the browser's print
dialog. Works for printing or saving as PDF via "Save as PDF" in the dialog.


## Phase 10 — Patch 3: sources 500 fix, load-more button

### Bug fixes

**RSS Sources page — Internal Server Error on load**
`DiscoverySettingsIn` schema was missing `stub_rescrape_days` (added in Phase 10).
If the user saved Discovery Settings from the UI after Phase 10 was deployed,
that field was silently stripped from the YAML on the PUT. Subsequent reads of
the config could then fail depending on downstream code paths, surfacing as an
opaque 500. Fix:
- Added `stub_rescrape_days: int = 7` to `DiscoverySettingsIn`
- Added `disc["stub_rescrape_days"]` to the PUT handler so the field survives saves
- Added `stub_rescrape_days` to the Discovery Settings form in the UI (editable)
- Wrapped `list_sources()` and `get_discovery_settings()` in try/except so any
  YAML or filesystem error surfaces as a meaningful message instead of a generic 500

### New features

**Load more suggestions when all are rejected**
When every suggestion in the pool has been rejected, a yellow banner now appears
below the last card with two buttons:
- **Load N+5 suggestions** — increments the suggestion count by 5 and re-runs
  the scoring engine, pulling a larger slice from the known recipe pool
- **Refresh same pool** — re-runs the engine with the same count (useful if
  you want a different random sample without increasing the batch size)


## Phase 10 — Patch 2: YAML-driven UI lists

### Bug fixes & improvements

All hardcoded lists in the frontend now read from their YAML sources via API.
Adding, removing, or relabelling items in any YAML file is immediately reflected
in the UI with no code change.

**Rejection reasons (`rejection_reasons.yaml`)** — previously hardcoded 6 options;
now fetched from `GET /recipes/rejection-reasons` on page load. All 14 reasons
(including `not_applicable` and `side_dish` added in Patch 1) appear automatically.
The modal trigger was also fixed: the old code checked for `'missing_equipment'`
(a key that doesn't exist in the YAML). It now uses `_EQUIP_KEYS` and
`_DISLIKE_KEYS` sets keyed to the actual YAML keys
(`cook_method_unavailable`, `cookware_unavailable`, `dislike`, `allergy`,
`disliked_ingredient`).

**Cooking methods (`cooking_vocabulary.yaml`)** — removed two hardcoded
`KNOWN_METHODS`/`METHODS` constants. Both the rejection feedback modal and the
Settings Equipment tab now fetch from `GET /config/cooking-methods`.

**Cookware (`cooking_vocabulary.yaml`)** — was entirely absent from the UI.
Added a Cookware section to the Settings → Equipment tab (renamed from
"Cooking Methods") showing all 16 items from the YAML as checkboxes backed
by `prefs.available_cookware`.

**Skill level (`cooking_vocabulary.yaml`)** — `skill_level` existed on the
Preference model but was never editable. Added a Skill level dropdown to
the Settings → Preferences tab, populated from `vocab.skill_levels`.


## Phase 10 — Scraper cache, rejection fix, dedup import, failed-import links

### New features

**Scraper caching — Pool X no longer re-scrapes fresh stubs**
Added `last_scraped_at` (DATETIME) column to the `recipes` table. Pool X now
checks this timestamp against a configurable TTL (`stub_rescrape_days`, default 7)
in `recipe_sources.yaml`. Stubs scraped within the TTL window are scored entirely
from cached DB columns (`scraped_ingredients_json`, `scraped_time_minutes`,
`scraped_description`) with no HTTP request. Only stale or never-scraped stubs
hit the network. Logged as `Pool X CACHE HIT` at DEBUG level.

**Failed import deep links**
When a recipe fails to import into Mealie, the Import Status card now shows two
links: "↗ Import in Mealie" (opens Mealie's import-by-URL form pre-filled with
the recipe URL) and "🔗 View original" (direct link to the source page for
manual copy/paste). Requires `GET /config/mealie-url` (new endpoint) which
returns `MEALIE_BASE_URL` and `group_slug` so the frontend can build deep links
without hardcoding the Mealie address.

**Duplicate import prevention**
Before importing a recipe, `confirm_selections` now calls
`mealie_client.find_recipe_by_url()` which queries Mealie's `orgURL` field.
If Mealie already holds that recipe (e.g. after a DB reset), the existing slug
is synced back to our DB and the import is skipped. Prevents duplicate recipes
accumulating in Mealie across re-runs.

### Bug fixes

**Rejecting one Mealie recipe rejected all Mealie recipes**
Pool A recipes that had no local DB row were assigned `recipe_id = None`.
All such recipes shared `None` as their ID, so rejecting any one caused all
others to visually flip to the rejected state in the UI (the frontend
`rejected` array contained `null`, which matched every other `null` recipe_id).
Fix: `matching_engine.py` now creates a minimal local `Recipe` stub for any
Mealie recipe that lacks one, assigning a real unique ID before building the
suggestion dict. The title is backfilled once the Mealie detail response
arrives.

### Migration
`database.py` `run_migrations()` automatically adds `recipes.last_scraped_at`
on first startup — no manual action needed.


## Phase 9 — Patch 2: fix Mealie PATCH full-body requirement

### Bug fix

**`mealie_client.py` — 422 on tag and cost-strip PATCH calls**

Mealie's `PATCH /api/recipes/{slug}` has PUT semantics: it replaces the entire
recipe with the body sent.  Two places were sending partial payloads:

- `add_tag_to_recipe` sent `{"tags": […]}` — caused `422 Unprocessable Entity`
  because required recipe fields were absent.  Now sends the full recipe detail
  dict (from `get_recipe()`) with the `tags` key updated in-place.

- The cost-strip step in `import_recipe_from_url` sent
  `{"recipeIngredient": […]}` — same issue.  Now sends the full `cleaned`
  detail dict.



## Phase 9 — Patch: additional rejection reasons

### Changes
- **`rejection_reasons.yaml`** — two new permanent rejection reasons added:
  - `not_applicable` — "Not applicable for dinner (e.g. dessert, breakfast, snack)"
  - `side_dish` — "Side dish — not a main course"
  
  Both are `permanent: true` so rejected recipes are never surfaced again.
  No code change required — the YAML file is the single source of truth for the rejection vocabulary.



## Phase 7 — Suggestion fixes, quality gate, and live log viewer

### Bug fixes

**Critical: suggestions empty after first run (Pool B stub loop)**
The discovery engine previously added ALL Recipe table URLs to `known_urls`,
which excluded stubs created in earlier runs from future scraping.  After the
first discovery run, Pool B (new recipes) would return nothing because every
URL it had ever seen was already in the DB.

Fix: `known_urls` now contains only Mealie-imported URLs (recipes with a
`mealie_slug`).  Stubs (in DB, not yet in Mealie) are queued for re-scraping
each week in Pool X (up to `max_scrape // 2` per run), ensuring they are
always scored and eligible for suggestion.

**Mealie dinner-tag hard filter removed (issue 1 — featured items restrict too much)**
Pool A previously hard-filtered to only Mealie recipes tagged with
`mealie_dinner_tag`.  If no recipes in Mealie carried that tag, Pool A was
always empty.  The filter is now a soft **+10 pt score boost** — tagged
recipes are prioritised but un-tagged ones are still eligible.

**Pool B discovery slot calculation fixed**
`discovery_slots` was computed as `n - mealie_fav_cnt` (a constant), which
could cap Pool B even when Pool A delivered fewer than `mealie_fav_cnt`
results.  Pool B now always fills `n - len(actual_mealie_favs)` slots.

### New features

**Live log viewer — GET /api/logs**
All application log records (DEBUG level and above) are captured in a
1 000-entry in-memory ring buffer.  The `/api/logs` endpoint exposes them
without requiring Docker log access:

```
GET /api/logs                              # last 200 records, all levels
GET /api/logs?level=WARNING                # warnings + errors only
GET /api/logs?logger_filter=discovery      # filter by module name
GET /api/logs?level=DEBUG&last_n=500       # last 500 debug lines
```

Docker logs (`docker logs recipe-planner-backend`) also remain active.

**Recipe quality gate for scraped recipes (issue 4)**
Newly scraped recipes from community-rated sites (AllRecipes, Food Network,
Skinnytaste…) are now subject to a quality gate:

  - `min_scraped_rating: 4.0`   — reject recipes rated below 4 stars
  - `min_scraped_reviews: 100`  — reject recipes with fewer than 100 ratings

Both thresholds are configurable in `recipe_sources.yaml`.

Editorial / blog sources (Serious Eats, Budget Bytes, Half Baked Harvest,
Simply Recipes, Cookie and Kate, etc.) do not embed structured rating data in
their markup, so the gate does not apply to them — all their recipes pass
through to the scoring engine as before.

### Configuration changes

`backend/app/data/recipe_sources.yaml` — two new keys under `discovery:`:

```yaml
min_scraped_rating: 4.0     # stars, applies when structured data present
min_scraped_reviews: 100    # review count, applies when structured data present
```

Set both to `0` to disable the quality gate entirely.

---

## Phase 6b — Recipe discovery + Mealie integration

- Pool A/B matching engine
- dinner_tag support
- Shopping list PDF/Apple Reminders export

## Phase 5 — Shopping list engine

## Phase 4 — Weekly selection + review workflow

## Phase 3 — Matching engine skeleton

## Phase 2 — Pantry tracking + household preferences

## Phase 1 — Project scaffold
