"""
Meal plan router — selections, suggestions, shopping list, ratings.

Weekly workflow:
  1. GET  /meal-plan/pantry-review/{household_id}
  2. POST /meal-plan/week-intent/{household_id}/{week_start_date}
  3. GET  /meal-plan/suggest
  4. (Optional) POST /recipes/{id}/reject for skipped recipes
  5. POST /meal-plan/selections   ← locks in chosen recipes
  6. GET  /meal-plan/shopping-list
  7. (End of week) POST /meal-plan/entries/{id}/review
"""

from collections import defaultdict
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

import logging
from app import models, schemas, mealie_client, matching_engine, recipe_discovery, shopping_list as sl

log = logging.getLogger(__name__)
from app.database import get_db

router = APIRouter(prefix="/meal-plan", tags=["meal-plan"])


# ── 1. Pantry review snapshot ─────────────────────────────────────────────────

@router.get("/pantry-review/{household_id}")
def pantry_weekly_review(household_id: str, db: Session = Depends(get_db)):
    """
    Categorized snapshot of the household's current pantry and staples.
    Use this at the start of each weekly planning session to review what's
    on hand, flag expired items, and decide what to update before generating
    suggestions.

    Pantry updates use the existing PATCH /pantry/{item_id} and POST /pantry
    endpoints. This endpoint is read-only.
    """
    from app import config_files

    household = db.query(models.Household).filter(
        models.Household.id == household_id
    ).first()
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")

    items = db.query(models.PantryItem).filter(
        models.PantryItem.household_id == household_id
    ).order_by(models.PantryItem.category, models.PantryItem.name).all()

    today       = date.today()
    by_category: dict[str, list[dict]] = defaultdict(list)

    for item in items:
        expired = item.expiry_date is not None and item.expiry_date < today
        by_category[item.category or "uncategorized"].append({
            "id":          item.id,
            "name":        item.name,
            "quantity":    float(item.quantity) if item.quantity is not None else None,
            "unit":        item.unit,
            "expiry_date": item.expiry_date.isoformat() if item.expiry_date else None,
            "expired":     expired,
        })

    staples = config_files.get_staples()

    return {
        "household_id":        household_id,
        "as_of_date":          today.isoformat(),
        "pantry_by_category":  dict(by_category),
        "total_tracked_items": len(items),
        "expired_items": [
            i["name"]
            for group in by_category.values()
            for i in group
            if i["expired"]
        ],
        "staples":      staples,
        "staples_note": (
            "Staples are always assumed on hand and never added to shopping lists. "
            "Edit backend/app/data/pantry_staples.yaml or use POST/DELETE /pantry/staples."
        ),
        "next_steps": [
            "Update expired or depleted items via PATCH /pantry/{item_id}",
            "Add new on-hand items via POST /pantry",
            "Then record this week's intent via POST /meal-plan/week-intent/{household_id}/{week_start_date}",
        ],
    }


# ── 2. Weekly intent ──────────────────────────────────────────────────────────

@router.post(
    "/week-intent/{household_id}/{week_start_date}",
    response_model=schemas.WeeklyIntentOut,
)
def set_week_intent(
    household_id: str,
    week_start_date: date,
    payload: schemas.WeeklyIntentCreate,
    db: Session = Depends(get_db),
):
    """
    Records the household's intent for this week — what they want to feature
    and how many suggestions to generate.

    ingredient_hints: free-text keywords (proteins, cuisines, themes) that
    boost matching recipe scores by +15 pts each (max +45) for this week only.
    Stronger than the permanent liked_items signal (+5 each) so the week's
    theme dominates. e.g. ["chicken thighs", "salmon", "bbq", "quick weeknight"]

    num_suggestions: how many recipes to pull in the flat suggestion list.
    Varies week to week — some weeks you want 5 options, some 15.
    Omit to use the household's default_num_suggestions preference (default 10).

    Calling this again replaces the existing intent for that week.
    """
    household = db.query(models.Household).filter(
        models.Household.id == household_id
    ).first()
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")

    existing = db.query(models.WeeklyIntent).filter(
        models.WeeklyIntent.household_id == household_id,
        models.WeeklyIntent.week_start_date == week_start_date,
    ).first()

    if existing:
        if payload.ingredient_hints is not None:
            existing.ingredient_hints = payload.ingredient_hints
        if payload.num_suggestions is not None:
            existing.num_suggestions = payload.num_suggestions
        if payload.pantry_snapshot_notes is not None:
            existing.pantry_snapshot_notes = payload.pantry_snapshot_notes
        existing.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(existing)
        return existing

    intent = models.WeeklyIntent(
        household_id=household_id,
        week_start_date=week_start_date,
        **payload.model_dump(),
    )
    db.add(intent)
    db.commit()
    db.refresh(intent)
    return intent


@router.get(
    "/week-intent/{household_id}/{week_start_date}",
    response_model=schemas.WeeklyIntentOut,
)
def get_week_intent(
    household_id: str,
    week_start_date: date,
    db: Session = Depends(get_db),
):
    """Returns the recorded weekly intent for the given household and week."""
    intent = db.query(models.WeeklyIntent).filter(
        models.WeeklyIntent.household_id == household_id,
        models.WeeklyIntent.week_start_date == week_start_date,
    ).first()
    if not intent:
        raise HTTPException(
            status_code=404,
            detail=(
                f"No weekly intent found for week {week_start_date}. "
                "Create one with POST /meal-plan/week-intent/{household_id}/{week_start_date}"
            ),
        )
    return intent


# ── 3. Suggestions (flat ranked list) ────────────────────────────────────────

@router.get("/suggest/progress")
def suggest_progress(household_id: str):
    """Poll while GET /suggest is in-flight — returns {pct, message}."""
    return recipe_discovery.get_progress(household_id)


@router.get("/suggest")
def suggest(
    household_id: str,
    week_start_date: date,
    num: Optional[int] = Query(
        default=None,
        ge=1,
        le=500,
        description=(
            "Override the number of suggestions for this request only. "
            "Priority: this param > WeeklyIntent.num_suggestions > "
            "Preference.default_num_suggestions > 10."
        ),
    ),
    include_random: bool = Query(
        default=True,
        description="Append random discovery picks. The planner passes false and "
                    "fetches them from /suggest/random so scored results render first.",
    ),
    db: Session = Depends(get_db),
):
    """
    Runs the matching engine and returns a flat ranked list of dinner
    recipe suggestions for the household to review and choose from.

    The engine automatically picks up this week's WeeklyIntent (hints +
    num_suggestions) if one has been recorded — no extra parameters needed.

    After reviewing the list:
      • Choose your recipes → POST /meal-plan/selections
      • Reject skipped recipes (optional) → POST /recipes/{id}/reject
        Use permanent reasons (dislike, allergy, cookware) to remove a recipe
        forever. Use temporary reasons (not_this_week, already_made_recently)
        to suppress it for a few weeks and let it resurface later.
    """
    if recipe_discovery.is_scraping():
        raise HTTPException(
            status_code=503,
            detail="Recipe scraping is in progress — suggestions will be available once the scrape completes. Check the Sources page for progress.",
        )

    try:
        result = matching_engine.build_suggestions(
            household_id=household_id,
            week_start=week_start_date,
            db=db,
            num_override=num,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    if not include_random:
        return result
    existing_ids = {s["recipe_id"] for s in result["suggestions"]}
    random_picks = _random_pool(household_id, db, existing_ids)
    if random_picks is not None:
        result["suggestions"] = result["suggestions"] + random_picks
        result["random_pool_added"] = len(random_picks)
    return result


@router.get("/suggest/random")
def suggest_random(
    household_id: str,
    exclude: str = Query(default="", description="Comma-separated recipe IDs already shown"),
    db: Session = Depends(get_db),
):
    """
    Random discovery picks only.  The planner calls this right after the scored
    suggestions render so random picks load in as a second batch.
    """
    ids = {x for x in exclude.split(",") if x}
    return {"suggestions": _random_pool(household_id, db, ids) or []}


def _random_pool(household_id: str, db: Session, existing_ids: set) -> Optional[list]:
    """
    Up to Preference.random_per_category random cached recipes per protein
    category, excluding existing_ids and rejected recipes.  These surface
    variety beyond the top-scored items.  Returns None if the pool is disabled.
    """
    prefs_obj = db.query(models.Preference).filter(models.Preference.household_id == household_id).first()
    RANDOM_PER_CATEGORY = (prefs_obj.random_per_category if prefs_obj and prefs_obj.random_per_category is not None else 10)
    if RANDOM_PER_CATEGORY == 0:
        return None
    try:
        import random as _random
        import json as _json

        # Get rejected/suppressed IDs to exclude
        rejected_ids = {
            r.recipe_id for r in db.query(models.RecipeRejection).filter(
                models.RecipeRejection.household_id == household_id
            ).all()
        }
        exclude_ids = existing_ids | rejected_ids

        # Load pantry + staples for missing_ingredients calculation
        from app import config_files as _cf
        try:
            staples_set = set(s.lower() for s in _cf.get_staples())
        except Exception:
            staples_set = set()
        pantry_rows = db.query(models.PantryItem).filter(
            models.PantryItem.household_id == household_id
        ).all()
        pantry_set = set(p.name.lower() for p in pantry_rows) | staples_set

        # Find all eligible stubs with scraped data
        all_stubs = db.query(models.Recipe).filter(
            models.Recipe.id.notin_(exclude_ids),
            models.Recipe.scraped_tokens_json.isnot(None),
            models.Recipe.title.isnot(None),
        ).all()

        # Group by protein category
        from app.recipe_discovery import _classify_protein
        cat_buckets: dict = {}
        for stub in all_stubs:
            cat = _classify_protein(stub.title, [])
            cat_buckets.setdefault(cat, []).append(stub)

        random_picks = []
        for cat, stubs in cat_buckets.items():
            sample = _random.sample(stubs, min(RANDOM_PER_CATEGORY, len(stubs)))
            for stub in sample:
                try:
                    tokens = set(_json.loads(stub.scraped_tokens_json))
                    missing = sorted(t for t in tokens if t not in pantry_set)[:15]
                    overlap = len(tokens & pantry_set) / len(tokens) if tokens else 0
                except Exception:
                    missing, overlap = [], 0
                random_picks.append({
                    "rank": 9999,
                    "recipe_id": stub.id,
                    "title": stub.title,
                    "source_url": stub.source_url,
                    "mealie_slug": stub.mealie_slug,
                    "scraped_servings": stub.scraped_servings,
                    "total_time_minutes": stub.scraped_time_minutes,
                    "carbs_per_serving": stub.scraped_carbs,
                    "protein_category": cat,
                    "score": 0,
                    "pantry_overlap_pct": round(overlap * 100, 1),
                    "missing_ingredients": missing,
                    "is_random": True,
                })

        log.info("Random pool: added %d recipes across %d categories",
                 len(random_picks), len(cat_buckets))
        return random_picks
    except Exception as e:
        log.warning("Random pool injection failed: %s", e)
        return []


# ── 5. Confirm selections ─────────────────────────────────────────────────────

@router.post("/selections", response_model=schemas.WeeklySelectionSummary)
def confirm_selections(
    payload: schemas.WeeklySelectionCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Confirm step: the week's selections become exactly this list.

    If the page sends expected_recipe_ids (the week as it last loaded it) and
    the saved week no longer matches — another device added or removed a meal
    meanwhile — nothing is saved and 409 is returned with the current list, so
    a stale page can't undo a change made elsewhere.
    """
    if payload.expected_recipe_ids is not None:
        current = {
            s.recipe_id for s in db.query(models.WeeklySelection).filter(
                models.WeeklySelection.household_id == payload.household_id,
                models.WeeklySelection.week_start_date == payload.week_start_date,
            ).all()
        }
        if current != set(payload.expected_recipe_ids):
            log.info(
                "Selections save refused for %s week %s: page expected %d meal(s), "
                "week now has %d (changed elsewhere)",
                payload.household_id, payload.week_start_date,
                len(set(payload.expected_recipe_ids)), len(current),
            )
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "This week's meals were changed on another device. "
                               "The plan has been reloaded — check it and confirm again.",
                    "current_recipe_ids": sorted(current),
                },
            )
    return _save_selections(payload, background_tasks, db, replace=True)


def _save_selections(
    payload: schemas.WeeklySelectionCreate,
    background_tasks: BackgroundTasks,
    db: Session,
    replace: bool,
):
    """
    Locks in the household's chosen recipes for the week.

    Replaces any prior selections for that week. Also creates a MealPlanEntry
    row for each selected recipe so the end-of-week rating flow works unchanged.

    The shopping list (GET /meal-plan/shopping-list) generates from ONLY these
    selections — not from the full suggestion pool.

    For recipes you're passing on, optionally call POST /recipes/{id}/reject
    with a reason category so the matching engine learns your preferences over
    time. Temporary reasons suppress for a few weeks; permanent reasons remove
    the recipe from future suggestions entirely.
    """
    household = db.query(models.Household).filter(
        models.Household.id == payload.household_id
    ).first()
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")

    # Validate all recipe IDs exist
    recipes = db.query(models.Recipe).filter(
        models.Recipe.id.in_(payload.recipe_ids)
    ).all()
    found_ids = {r.id for r in recipes}
    missing   = [rid for rid in payload.recipe_ids if rid not in found_ids]
    if missing:
        raise HTTPException(
            status_code=404,
            detail=f"Recipe IDs not found: {missing}",
        )

    if replace:
        # Clear prior selections for this week
        db.query(models.WeeklySelection).filter(
            models.WeeklySelection.household_id == payload.household_id,
            models.WeeklySelection.week_start_date == payload.week_start_date,
        ).delete()

        # Clear any existing meal plan entries created by a prior selection pass
        db.query(models.MealPlanEntry).filter(
            models.MealPlanEntry.household_id == payload.household_id,
            models.MealPlanEntry.week_start_date == payload.week_start_date,
            models.MealPlanEntry.rating.is_(None),  # only un-reviewed entries
        ).delete()
    else:
        # Add mode (Recipe Search / Past Meals): keep everything already planned
        # for this week and only add recipes that aren't in it yet.  A recipe
        # that's already planned just gets its servings updated.
        existing = {
            s.recipe_id: s for s in db.query(models.WeeklySelection).filter(
                models.WeeklySelection.household_id == payload.household_id,
                models.WeeklySelection.week_start_date == payload.week_start_date,
            ).all()
        }
        for rid, servings in (payload.servings_overrides or {}).items():
            if rid in existing and servings:
                existing[rid].servings_override = servings
        new_ids = list(dict.fromkeys(r for r in payload.recipe_ids if r not in existing))
        recipes = [r for r in recipes if r.id in new_ids]
        payload = payload.model_copy(update={"recipe_ids": new_ids})

    db.commit()

    # Create new selections + meal plan entries
    new_selections:  list[models.WeeklySelection] = []
    entry_ids:       list[str]                    = []

    for recipe_id in payload.recipe_ids:
        sel = models.WeeklySelection(
            household_id=payload.household_id,
            week_start_date=payload.week_start_date,
            recipe_id=recipe_id,
            servings_override=(payload.servings_overrides or {}).get(recipe_id),
        )
        db.add(sel)
        new_selections.append(sel)

        entry = models.MealPlanEntry(
            household_id=payload.household_id,
            recipe_id=recipe_id,
            week_start_date=payload.week_start_date,
        )
        db.add(entry)
        db.flush()  # get the generated ID
        entry_ids.append(entry.id)

    db.commit()

    prefs = db.query(models.Preference).filter(
        models.Preference.household_id == payload.household_id
    ).first()
    dinner_tag = (prefs.mealie_dinner_tag if prefs else "") or "dinner-planner"

    # Separate recipes that need Mealie import from those already there
    to_import   = [r for r in recipes if not r.mealie_slug]
    already_in  = [r for r in recipes if r.mealie_slug]

    # Add already-in-Mealie recipes to the meal plan immediately (no import needed)
    if mealie_client.is_configured():
        for r in already_in:
            try:
                mealie_client.add_to_mealie_meal_plan(r.mealie_slug, str(payload.week_start_date))
            except Exception as _e:
                log.debug("Meal plan add failed for '%s': %s", r.title, _e)

    import_results: list[dict] = [
        {"title": r.title, "status": "already_in_mealie", "slug": r.mealie_slug}
        for r in already_in
    ] + [
        {"title": r.title, "status": "queued", "slug": None}
        for r in to_import
    ]

    # ── Background Mealie import ──────────────────────────────────────────
    # Selections are already saved. Start the Mealie import as a background
    # task so the user can proceed immediately to the shopping list.
    # The shopping list uses scraped ingredients (not Mealie) for Pool B
    # recipes so it works before the import completes.
    if to_import and mealie_client.is_configured():
        recipe_ids  = [r.id for r in to_import]
        household_id_ = payload.household_id

        def _background_import() -> None:
            from app.database import SessionLocal
            bg_db = SessionLocal()
            try:
                bg_recipes = bg_db.query(models.Recipe).filter(
                    models.Recipe.id.in_(recipe_ids)
                ).all()
                for recipe in bg_recipes:
                    if recipe.mealie_slug:
                        continue
                    try:
                        log.info("[BG] Importing '%s' from %s", recipe.title, recipe.source_url)
                        existing_slug = mealie_client.find_recipe_by_url(recipe.source_url)
                        if existing_slug:
                            recipe.mealie_slug = existing_slug
                            bg_db.commit()
                            log.info("[BG] Already in Mealie: '%s' slug=%s", recipe.title, existing_slug)
                            _apply_mealie_metadata(existing_slug, dinner_tag, recipe, str(payload.week_start_date))
                            continue

                        slug = mealie_client.import_recipe_from_url(recipe.source_url)
                        recipe.mealie_slug = slug
                        bg_db.commit()
                        log.info("[BG] Imported and slug saved: '%s' → %s", recipe.title, slug)
                        _apply_mealie_metadata(slug, dinner_tag, recipe, str(payload.week_start_date))
                    except Exception as e:
                        log.warning("[BG] Mealie import FAILED for '%s': %s", recipe.title, e)
                try:
                    from app import rating_sync
                    rating_sync.sync_pending_ratings(bg_db)
                except Exception as e:
                    log.warning("[BG] rating sync failed: %s", e)
            finally:
                bg_db.close()

        background_tasks.add_task(_background_import)
        log.info("Mealie import queued for %d recipe(s)", len(to_import))

    db.commit()

    return {
        "week_start_date":     payload.week_start_date,
        "household_id":        payload.household_id,
        "selected_recipes":    recipes,
        "meal_plan_entry_ids": entry_ids,
        "mealie_imports":      import_results,
    }


def _apply_mealie_metadata(slug: str, dinner_tag: str, recipe: models.Recipe,
                           week_date: str = "") -> None:
    """Apply tag + categories + meal plan to a newly imported Mealie recipe. Best-effort."""
    try:
        mealie_client.add_tag_to_recipe(slug, dinner_tag)
    except Exception as e:
        log.debug("Tag failed for '%s': %s", slug, e)

    if week_date:
        try:
            mealie_client.add_to_mealie_meal_plan(slug, week_date)
        except Exception as e:
            log.debug("Meal plan add failed for '%s': %s", slug, e)

    # Parse any still-unparsed ingredient lines with Mealie's NLP parser so the
    # recipe has real quantities/units/foods (patch 151 — replaces the old
    # regex quantity patch). No-op for recipes that are already parsed.
    try:
        from app import ingredient_parsing
        from app.shopping_list import _parse_servings_str
        base_servings = _parse_servings_str(recipe.scraped_servings or "") or None
        ingredient_parsing.parse_recipe_safe(slug, base_servings)
    except Exception as e:
        log.debug("Ingredient parsing failed for '%s': %s", slug, e)

    # Set Mealie recipe categories: Dinner + protein group
    try:
        protein = recipe_discovery._classify_protein(recipe.title, [])
        # Map our internal keys to human-readable category names
        _PROTEIN_LABELS = {
            "chicken": "Chicken", "pork": "Pork", "turkey": "Turkey",
            "beef": "Beef", "pasta": "Pasta", "fish": "Fish",
            "shellfish": "Shellfish", "vegetarian": "Vegetarian", "other": "Other",
        }
        categories = ["Dinner"]
        cat_label = _PROTEIN_LABELS.get(protein)
        if cat_label and cat_label not in ("Other",):
            categories.append(cat_label)
        mealie_client.set_recipe_categories(slug, categories)
    except Exception as e:
        log.debug("Category set failed for '%s': %s", slug, e)


@router.get("/selections")
def get_selections(
    household_id: str,
    week_start_date: date,
    db: Session = Depends(get_db),
):
    """Returns the confirmed recipe selections for the given week with recipe details."""
    sels = db.query(models.WeeklySelection).filter(
        models.WeeklySelection.household_id == household_id,
        models.WeeklySelection.week_start_date == week_start_date,
    ).all()

    # Compute pantry + staples set for missing ingredient calculation
    from app import config_files as _cf
    import json as _json
    from app.recipe_discovery import _classify_protein
    try:
        staples_set = set(s.lower() for s in _cf.get_staples())
    except Exception:
        staples_set = set()
    pantry_rows = db.query(models.PantryItem).filter(
        models.PantryItem.household_id == household_id
    ).all()
    pantry_set = set(p.name.lower() for p in pantry_rows) | staples_set

    result = []
    for s in sels:
        r = s.recipe
        if not r:
            result.append({"recipe_id": s.recipe_id, "servings_override": s.servings_override,
                           "title": s.recipe_id, "source_url": None, "scraped_servings": None,
                           "total_time_minutes": None, "carbs_per_serving": None,
                           "mealie_slug": None, "missing_ingredients": [], "pantry_overlap_pct": 0,
                           "protein_category": "other", "score": 0})
            continue
        missing = []
        pantry_overlap_pct = 0
        if r.scraped_tokens_json:
            try:
                tokens = set(_json.loads(r.scraped_tokens_json))
                missing = sorted(t for t in tokens if t not in pantry_set)[:15]
                overlap = len(tokens & pantry_set) / len(tokens) if tokens else 0
                pantry_overlap_pct = round(overlap * 100, 1)
            except Exception:
                pass
        result.append({
            "recipe_id": s.recipe_id,
            "servings_override": s.servings_override,
            "title": r.title,
            "source_url": r.source_url,
            "scraped_servings": r.scraped_servings,
            "total_time_minutes": r.scraped_time_minutes,
            "carbs_per_serving": r.scraped_carbs,
            "mealie_slug": r.mealie_slug,
            "missing_ingredients": missing,
            "pantry_overlap_pct": pantry_overlap_pct,
            "protein_category": _classify_protein(r.title, []),
            "score": 0,
        })
    return result


# ── Kitchen display ───────────────────────────────────────────────────────────

# mealie_slug -> (mealie recipe id, image version). Recipe ids never change and
# the image version only changes when a photo is replaced, so a process-lifetime
# cache keeps the kitchen page to zero Mealie calls after the first load.
_kitchen_mealie_cache: dict = {}


@router.get("/kitchen")
def kitchen_view(
    household_id: str,
    week_start_date: date,
    db: Session = Depends(get_db),
):
    """
    The week's confirmed meals for the kitchen display page (/kitchen):
    title, time, servings, protein, plus a Mealie deep link and photo URL for
    recipes that have been imported into Mealie.  Mealie's media endpoint is
    public, so the browser loads photos directly from Mealie.
    """
    import os
    base = os.getenv("MEALIE_BASE_URL", "").rstrip("/")
    sels = (
        db.query(models.WeeklySelection)
        .filter(
            models.WeeklySelection.household_id == household_id,
            models.WeeklySelection.week_start_date == week_start_date,
        )
        .order_by(models.WeeklySelection.created_at)
        .all()
    )
    from app.recipe_discovery import _classify_protein

    meals = []
    for s in sels:
        r = s.recipe
        if not r:
            continue
        mealie_url = image_url = None
        if r.mealie_slug and base:
            mealie_url = f"{base}/g/home/r/{r.mealie_slug}"
            info = _kitchen_mealie_cache.get(r.mealie_slug)
            if info is None:
                try:
                    d = mealie_client.get_recipe(r.mealie_slug)
                    info = (d.get("id"), d.get("image"))
                    if info[0]:
                        _kitchen_mealie_cache[r.mealie_slug] = info
                except Exception as e:
                    log.warning("Kitchen: Mealie lookup failed for %s: %s", r.mealie_slug, e)
                    info = (None, None)
            if info[0]:
                image_url = f"{base}/api/media/recipes/{info[0]}/images/min-original.webp"
                if info[1]:
                    image_url += f"?version={info[1]}"
        meals.append({
            "recipe_id":          r.id,
            "title":              r.title,
            "total_time_minutes": r.scraped_time_minutes,
            "servings":           s.servings_override,
            "scraped_servings":   r.scraped_servings,
            "protein_category":   _classify_protein(r.title or "", []),
            "mealie_url":         mealie_url,
            "image_url":          image_url,
            "source_url":         r.source_url,
        })
    from app import config_files as _cf
    return {"week_start_date": str(week_start_date), "mealie_base_url": base,
            "links": _cf.get_kitchen_links(), "meals": meals}


# ── 6. Shopping list ──────────────────────────────────────────────────────────

@router.get("/shopping-list", response_model=schemas.ShoppingList)
def get_shopping_list(
    household_id: str,
    week_start_date: date,
    db: Session = Depends(get_db),
):
    """
    Generates the shopping list for the week from confirmed selections only.

    Pipeline:
      1. Fetch ingredient details for each selected recipe from Mealie
      2. Scale all quantities to household size (recipe yield → num_people)
      3. Aggregate totals across all recipes (sum first, round once)
      4. Subtract pantry on-hand quantities (same unit) and staples
      5. Round remainder UP to nearest real package size (package_sizes.yaml)
      6. Group by store section

    Requires at least one confirmed selection (POST /meal-plan/selections).
    Any recipes without Mealie slugs or unreachable Mealie entries appear
    in the warnings field and are excluded from the ingredient calculation.
    """
    try:
        result = sl.build_shopping_list(
            household_id=household_id,
            week_start=week_start_date,
            db=db,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return result


# ── 7. End-of-week review ─────────────────────────────────────────────────────

@router.get("/entries", response_model=list[schemas.MealPlanEntryOut])
def list_entries(
    household_id: str,
    week_start_date: Optional[date] = None,
    db: Session = Depends(get_db),
):
    query = db.query(models.MealPlanEntry).filter(
        models.MealPlanEntry.household_id == household_id
    )
    if week_start_date:
        query = query.filter(models.MealPlanEntry.week_start_date == week_start_date)
    return query.order_by(models.MealPlanEntry.week_start_date.desc()).all()


@router.post("/entries/{entry_id}/review", response_model=schemas.MealPlanEntryOut)
def review_entry(
    entry_id: str,
    payload: schemas.MealPlanEntryReview,
    db: Session = Depends(get_db),
):
    """
    Records a 1–5 star rating for a recipe cooked this week.

    If the rating meets or exceeds the household's favorite_rating_threshold
    (default 4 stars), the recipe is marked a favorite and synced to Mealie.
    The matching engine boosts favorites in future suggestion pools (+25 pts).
    """
    if not 1 <= payload.rating <= 5:
        raise HTTPException(status_code=422, detail="rating must be between 1 and 5")

    entry = db.query(models.MealPlanEntry).filter(
        models.MealPlanEntry.id == entry_id
    ).first()
    if not entry:
        raise HTTPException(status_code=404, detail="Meal plan entry not found")

    prefs     = db.query(models.Preference).filter(
        models.Preference.household_id == entry.household_id
    ).first()
    threshold = prefs.favorite_rating_threshold if prefs else 4

    entry.rating      = payload.rating
    entry.is_favorite = payload.rating >= threshold
    entry.reviewed_at = datetime.utcnow()
    db.commit()
    db.refresh(entry)

    # Send every rating to Mealie (favorites also get Mealie's favorite flag).
    # If the recipe isn't in Mealie yet or Mealie is down, sync_pending_ratings()
    # retries after the background import and nightly.
    from app import rating_sync
    rating_sync.push_entry_rating(db, entry)
    db.refresh(entry)
    return entry


@router.post("/ratings/sync-to-mealie")
def sync_ratings_to_mealie(db: Session = Depends(get_db)):
    """Push any Past Meals ratings Mealie hasn't received yet."""
    from app import rating_sync
    return rating_sync.sync_pending_ratings(db)


@router.get("/favorites", response_model=list[schemas.RecipeOut])
def list_favorites(household_id: str, db: Session = Depends(get_db)):
    """All recipes this household has rated at or above their favorite threshold."""
    recipe_ids = (
        db.query(models.MealPlanEntry.recipe_id)
        .filter(
            models.MealPlanEntry.household_id == household_id,
            models.MealPlanEntry.is_favorite.is_(True),
        )
        .distinct()
    )
    return db.query(models.Recipe).filter(models.Recipe.id.in_(recipe_ids)).all()


@router.get("/weekly-review", response_model=list[schemas.MealPlanEntryOut])
def weekly_review(
    household_id: str,
    week_start_date: date,
    db: Session = Depends(get_db),
):
    """Returns the week's meal plan entries with current review status."""
    return db.query(models.MealPlanEntry).filter(
        models.MealPlanEntry.household_id == household_id,
        models.MealPlanEntry.week_start_date == week_start_date,
    ).all()


# ── Pending feedback ──────────────────────────────────────────────────────────

@router.get("/pending-feedback")
def get_pending_feedback(household_id: str, week_start_date: str, db: Session = Depends(get_db)):
    """
    Return ALL past meals that haven't been rated or permanently blocked,
    sorted most-recent-week first. Excludes:
      - Entries with a rating already set
      - Entries whose recipe has a permanent rejection for this household
    week_start_date is used only to exclude the current planning week itself.
    """
    from datetime import date as _date
    try:
        current = _date.fromisoformat(week_start_date)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid week_start_date")

    # Recipe IDs that have been permanently blocked for this household
    blocked_ids = {
        r.recipe_id for r in db.query(models.RecipeRejection).filter(
            models.RecipeRejection.household_id == household_id,
            models.RecipeRejection.is_permanent == True,
        ).all()
    }

    # Recipe IDs that have been rated at least once — exclude entirely so that
    # rating via the Past Meals page removes the recipe from this list even if
    # the same recipe appeared in multiple weeks.
    rated_ids = {
        e.recipe_id for e in db.query(models.MealPlanEntry).filter(
            models.MealPlanEntry.household_id == household_id,
            models.MealPlanEntry.rating.isnot(None),
        ).all()
    }

    processed_ids = blocked_ids | rated_ids

    entries = (
        db.query(models.MealPlanEntry)
        .join(models.Recipe)
        .filter(
            models.MealPlanEntry.household_id == household_id,
            models.MealPlanEntry.week_start_date < current,
            models.MealPlanEntry.recipe_id.notin_(processed_ids) if processed_ids else True,
        )
        .order_by(models.MealPlanEntry.week_start_date.desc())
        .all()
    )

    result = []
    seen = set()
    for e in entries:
        if e.recipe_id in seen:   # dedup — show each recipe once
            continue
        seen.add(e.recipe_id)
        r = e.recipe
        result.append({
            "entry_id":       e.id,
            "recipe_id":      e.recipe_id,
            "title":          r.title if r else "Unknown",
            "source_url":     r.source_url if r else None,
            "mealie_slug":    r.mealie_slug if r else None,
            "week_start_date": str(e.week_start_date),
            "rating":         e.rating,
            "reviewed_at":    e.reviewed_at.isoformat() if e.reviewed_at else None,
        })
    return result


# ── Meal history ──────────────────────────────────────────────────────────────

@router.get("/history")
def get_meal_history(household_id: str, db: Session = Depends(get_db)):
    """
    Return past weekly selections grouped by week, most recent first.
    Each entry includes recipe title, source URL, and mealie slug so the
    frontend can display a link and offer re-selection.
    """
    rows = (
        db.query(models.WeeklySelection)
        .join(models.Recipe)
        .filter(models.WeeklySelection.household_id == household_id)
        .order_by(models.WeeklySelection.week_start_date.desc())
        .all()
    )

    # Group by week
    from collections import defaultdict
    weeks: dict[str, list[dict]] = defaultdict(list)
    seen: set[tuple] = set()   # (week, recipe_id) dedup

    for sel in rows:
        key = (str(sel.week_start_date), sel.recipe_id)
        if key in seen:
            continue
        seen.add(key)
        recipe = sel.recipe
        # Find the MealPlanEntry for this selection (for rating).
        # Try exact week match first; fall back to any entry for the recipe.
        entry = db.query(models.MealPlanEntry).filter(
            models.MealPlanEntry.household_id == household_id,
            models.MealPlanEntry.recipe_id == sel.recipe_id,
            models.MealPlanEntry.week_start_date == sel.week_start_date,
        ).first()
        if not entry:
            entry = db.query(models.MealPlanEntry).filter(
                models.MealPlanEntry.household_id == household_id,
                models.MealPlanEntry.recipe_id == sel.recipe_id,
            ).order_by(models.MealPlanEntry.created_at.desc()).first()
        # Check if permanently blocked
        is_blocked = db.query(models.RecipeRejection).filter(
            models.RecipeRejection.household_id == household_id,
            models.RecipeRejection.recipe_id == sel.recipe_id,
            models.RecipeRejection.is_permanent == True,
        ).first() is not None
        weeks[str(sel.week_start_date)].append({
            "recipe_id":          recipe.id,
            "entry_id":           entry.id if entry else None,
            "title":              recipe.title,
            "source_url":         recipe.source_url,
            "mealie_slug":        recipe.mealie_slug,
            "total_time_minutes": recipe.scraped_time_minutes,
            "rating":             entry.rating if entry else None,
            "is_blocked":         is_blocked,
        })

    # Also fetch permanently blocked recipes so the Past Meals page can show
    # them with an Unblock button — they aren't in WeeklySelection but the
    # user may want to review and unblock them.
    blocked_rows = (
        db.query(models.RecipeRejection)
        .join(models.Recipe)
        .filter(
            models.RecipeRejection.household_id == household_id,
            models.RecipeRejection.is_permanent == True,
        )
        .order_by(models.RecipeRejection.created_at.desc())
        .all()
    )
    blocked_recipes = []
    seen_blocked = set()
    for rej in blocked_rows:
        if rej.recipe_id in seen_blocked:
            continue
        seen_blocked.add(rej.recipe_id)
        r = rej.recipe
        blocked_recipes.append({
            "recipe_id":    rej.recipe_id,
            "entry_id":     None,
            "title":        r.title if r else "Unknown",
            "source_url":   r.source_url if r else None,
            "mealie_slug":  r.mealie_slug if r else None,
            "rating":       None,
            "is_blocked":   True,
            "total_time_minutes": r.scraped_time_minutes if r else None,
        })

    return {
        "weeks": [
            {"week_start_date": week, "recipes": recipes}
            for week, recipes in weeks.items()
        ],
        "blocked": blocked_recipes,
    }


@router.post("/history/add")
def add_from_history(
    payload: schemas.WeeklySelectionCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Add recipes (from Recipe Search or Past Meals) to a week's plan WITHOUT
    removing what's already planned, importing them to Mealie if needed.
    Returns import results in the same shape as confirm-selections.
    """
    return _save_selections(payload, background_tasks, db, replace=False)


@router.post("/mealie/patch-ingredients")
def backfill_mealie_ingredients(household_id: str, db: Session = Depends(get_db)):
    """Kept for compatibility: now runs the Mealie NLP parse over ALL Mealie
    recipes in the background. See /mealie/parse-ingredients."""
    from app import ingredient_parsing
    return ingredient_parsing.start_backfill(dry_run=False)


@router.get("/mealie/ingredient-audit")
def mealie_ingredient_audit():
    """Count Mealie recipes whose ingredients are parsed / partial / unparsed."""
    from app import ingredient_parsing
    if not mealie_client.is_configured():
        raise HTTPException(status_code=400, detail="Mealie is not configured")
    return ingredient_parsing.audit_all()


@router.post("/mealie/parse-ingredients")
def mealie_parse_ingredients(dry_run: bool = True):
    """Start a background parse of every Mealie recipe (dry_run previews only)."""
    from app import ingredient_parsing
    if not mealie_client.is_configured():
        raise HTTPException(status_code=400, detail="Mealie is not configured")
    return ingredient_parsing.start_backfill(dry_run=dry_run)


@router.get("/mealie/parse-ingredients/status")
def mealie_parse_ingredients_status():
    from app import ingredient_parsing
    return ingredient_parsing.backfill_status()


@router.post("/mealie/parse-ingredients/{slug}")
def mealie_parse_one(slug: str, dry_run: bool = False):
    """Parse one Mealie recipe's ingredients now and report the result."""
    from app import ingredient_parsing
    try:
        return ingredient_parsing.parse_recipe(slug, dry_run=dry_run)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.delete("/selections/{recipe_id}")
def didnt_make(recipe_id: str, household_id: str, week_start_date: str, db: Session = Depends(get_db)):
    """
    Remove a recipe from this week's plan without blocking it.
    "Didn't make" — removes WeeklySelection and MealPlanEntry for the recipe+week
    so it can naturally resurface as a suggestion in future weeks.
    """
    from datetime import date as _date
    try:
        week = _date.fromisoformat(week_start_date)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid week_start_date")

    deleted_sel = db.query(models.WeeklySelection).filter(
        models.WeeklySelection.household_id == household_id,
        models.WeeklySelection.recipe_id == recipe_id,
        models.WeeklySelection.week_start_date == week,
    ).delete(synchronize_session=False)

    deleted_entry = db.query(models.MealPlanEntry).filter(
        models.MealPlanEntry.household_id == household_id,
        models.MealPlanEntry.recipe_id == recipe_id,
        models.MealPlanEntry.week_start_date == week,
    ).delete(synchronize_session=False)

    db.commit()
    mealie_removed = 0
    rec = db.get(models.Recipe, recipe_id)
    if rec and rec.mealie_slug:
        try:
            from app import mealie_client as _mc
            mealie_removed = _mc.remove_from_mealie_meal_plan(rec.mealie_slug, str(week))
        except Exception as e:
            log.warning("Removing %s from Mealie meal plan failed: %s", rec.mealie_slug, e)
    log.info("Removed recipe %s from plan for household %s week %s (Mealie entries: %d)",
             recipe_id, household_id, week, mealie_removed)
    return {"removed": recipe_id, "selections": deleted_sel, "entries": deleted_entry,
            "mealie_entries": mealie_removed}


class PushShoppingListRequest(BaseModel):
    extra_items: list[str] = []

@router.post("/shopping-list/push")
async def push_shopping_list(
    household_id: str,
    week_start_date: str,
    body: PushShoppingListRequest = PushShoppingListRequest(),
    db: Session = Depends(get_db),
):
    """
    Send the shopping list to the household's Mealie shopping list
    (Settings -> Preferences; defaults to "Groceries"). Re-sending a week
    replaces that week's unchecked planner items.
    """
    from datetime import date as _date

    prefs = db.query(models.Preference).filter(
        models.Preference.household_id == household_id
    ).first()

    # Build the shopping list once
    result = sl.build_shopping_list(household_id, _date.fromisoformat(week_start_date), db)

    # Merge any extra items added from the pantry check in the UI
    if body.extra_items:
        extra_section = result.setdefault('shopping_by_section', {}).setdefault('Added from Pantry', [])
        existing = {i['item'].lower() for sec in result.get('shopping_by_section', {}).values() for i in sec}
        for name in body.extra_items:
            if name.lower() not in existing:
                extra_section.append({'item': name, 'quantity': None, 'unit': '', 'package_label': ''})
                existing.add(name.lower())

    # ── Mealie shopping list (Patch 154 — replaced the Home Assistant push) ──
    if not mealie_client.is_configured():
        raise HTTPException(status_code=400, detail="Mealie is not configured.")
    list_id = (prefs.mealie_shopping_list_id if prefs else None) or mealie_client.default_shopping_list_id()
    if not list_id:
        raise HTTPException(status_code=400,
                            detail="Choose a Mealie shopping list in Settings → Preferences.")
    names = {l["id"]: l["name"] for l in mealie_client.get_shopping_lists()}
    if list_id not in names:
        raise HTTPException(status_code=400,
                            detail="The chosen Mealie shopping list no longer exists — pick another in Settings → Preferences.")
    try:
        r = mealie_client.push_shopping_list(list_id, result, week_start_date)
    except Exception as e:
        log.warning("Mealie shopping push failed: %s", e)
        raise HTTPException(status_code=502, detail=f"Couldn't send to Mealie: {e}")
    destinations = [f"Mealie ({names[list_id]})"]
    results = {"mealie": {"status": "ok", "list": names[list_id], **r}}

    return {
        "destinations": destinations,
        "results": results,
        "pushed_to": len([r for r in results.values() if r.get("status") == "ok"]),
    }


@router.post("/mealie/sync-recipes")
def sync_mealie_recipes(household_id: str, db: Session = Depends(get_db)):
    """Pull all recipes from Mealie into the local stubs table so they
    appear in search results and suggestions.  Existing rows are updated
    (not duplicated) by matching on mealie_slug."""
    from app import mealie_client as _mc
    import json as _json, re as _re

    if not _mc.MEALIE_BASE_URL or not _mc.MEALIE_API_TOKEN:
        raise HTTPException(400, "Mealie not configured")

    added = updated = skipped = 0
    page = 1

    while True:
        try:
            data = _mc.list_recipes(page=page, per_page=50)
        except _mc.MealieError as e:
            raise HTTPException(502, str(e))

        items = data.get("items", [])
        if not items:
            break

        for item in items:
            slug = item.get("slug")
            name = item.get("name")
            if not slug or not name:
                continue

            # Fetch full detail for ingredients + nutrition
            try:
                detail = _mc.get_recipe(slug)
            except Exception:
                skipped += 1
                continue

            # Build ingredient string list
            ings = detail.get("recipeIngredient", [])
            ing_strings = []
            for i in ings:
                # Prefer display (full formatted string) or originalText over note (which is just extra annotation)
                text = i.get("display") or i.get("originalText") or i.get("note") or ""
                if text.strip():
                    ing_strings.append(text.strip())

            # Tokenise for scoring
            from app.recipe_discovery import _classify_protein
            tokens = set()
            for ing in ing_strings:
                tokens.update(w.lower() for w in _re.findall(r"[a-z]+", ing.lower()) if len(w) > 2)
            
            # Parse nutrition
            nutrition = detail.get("nutrition") or {}
            try:
                carbs = float(nutrition.get("carbohydrateContent", 0) or 0)
            except Exception:
                carbs = None

            # Parse time
            time_str = detail.get("totalTime") or detail.get("cookTime") or ""
            time_mins = None
            if time_str:
                try:
                    import re as _re2
                    h = int((_re2.search(r"(\d+)H", time_str) or [None, 0])[1] or 0)
                    m = int((_re2.search(r"(\d+)M", time_str) or [None, 0])[1] or 0)
                    time_mins = h * 60 + m or None
                except Exception:
                    pass

            servings = detail.get("recipeServings")
            rating = detail.get("rating")
            org_url = detail.get("orgURL")

            # Upsert: check slug, then title, then orgURL (scraper may have it already)
            row = db.query(models.Recipe).filter(models.Recipe.mealie_slug == slug).first()
            if not row and org_url:
                row = db.query(models.Recipe).filter(models.Recipe.source_url == org_url).first()
            if not row:
                row = db.query(models.Recipe).filter(models.Recipe.title == name).first()

            if row:
                row.mealie_slug = slug
                row.title = name
                row.scraped_time_minutes = time_mins or row.scraped_time_minutes
                row.scraped_carbs = carbs or row.scraped_carbs
                row.scraped_servings = str(int(servings)) if servings else row.scraped_servings
                row.scraped_rating = float(rating) if rating else row.scraped_rating
                if ing_strings:
                    row.scraped_ingredients_json = _json.dumps(ing_strings)
                if tokens:
                    row.scraped_tokens_json = _json.dumps(list(tokens))
                if org_url and (not row.source_url or 'mealie' in (row.source_url or '')):
                    row.source_url = org_url
                db.add(row)
                updated += 1
            else:
                row = models.Recipe(
                    source_url=org_url or f"{_mc.MEALIE_BASE_URL}/g/home/r/{slug}",
                    title=name,
                    mealie_slug=slug,
                    scraped_time_minutes=time_mins,
                    scraped_carbs=carbs,
                    scraped_servings=str(int(servings)) if servings else None,
                    scraped_rating=float(rating) if rating else None,
                    scraped_ingredients_json=_json.dumps(ing_strings) if ing_strings else None,
                    scraped_tokens_json=_json.dumps(list(tokens)) if tokens else None,
                )
                db.add(row)
                added += 1
            try:
                db.flush()
            except Exception:
                db.rollback()
                skipped += 1
                continue

        db.commit()
        total_pages = data.get("total_pages", 1)
        if page >= total_pages:
            break
        page += 1

    log.info("Mealie sync: added=%d updated=%d skipped=%d", added, updated, skipped)
    return {"added": added, "updated": updated, "skipped": skipped,
            "total": added + updated}
