"""
Thin Mealie REST API wrapper — Phase 9

Phase 9 fixes:
  • add_tag_to_recipe now uses GET /api/organizers/tags to find or create the
    tag object (with its ID) before PATCHing the recipe. Mealie requires the
    full {id, name} tag object; passing {name} only causes 422.
  • import_recipe_from_url strips any cost-related fields from ingredients
    after import so Mealie shows clean ingredient lists.

Phase 9 patch — full-body PATCH fix:
  • Mealie's PATCH /api/recipes/{slug} has PUT semantics in practice: it
    replaces the entire recipe with whatever body is sent.  Sending only a
    partial payload (e.g. {"tags": […]} or {"recipeIngredient": […]}) causes
    a 422 Unprocessable Entity because required fields are absent.
  • add_tag_to_recipe now mutates the tags key on the full detail dict
    returned by get_recipe() and PATCHes the complete body.
  • The cost-strip PATCH in import_recipe_from_url now sends the full
    cleaned detail dict rather than just the recipeIngredient field.
"""

import logging
import os
from typing import Optional

import requests

log = logging.getLogger(__name__)

MEALIE_BASE_URL  = os.getenv("MEALIE_BASE_URL",  "").rstrip("/")
MEALIE_API_TOKEN = os.getenv("MEALIE_API_TOKEN", "")
_TIMEOUT = 20


class MealieError(Exception):
    """Raised on any Mealie API failure."""


def _escape_filter_value(value: str) -> str:
    """
    Escape a value for safe interpolation into a Mealie queryFilter string
    (e.g. `orgURL = "{value}"`). Mealie's filter language treats `"` as the
    string delimiter, so an unescaped `"` in a URL or tag name lets the
    value break out of its quotes and inject additional filter clauses.
    Backslash-escaping the delimiter mirrors how the underlying filter
    grammar expects quotes to be escaped.
    """
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {MEALIE_API_TOKEN}",
        "Accept":        "application/json",
        "Content-Type":  "application/json",
    }


def is_configured() -> bool:
    """Returns True if Mealie credentials are set."""
    return bool(MEALIE_BASE_URL and MEALIE_API_TOKEN)


def _check_configured() -> None:
    if not is_configured():
        raise MealieError(
            "MEALIE_BASE_URL / MEALIE_API_TOKEN not configured — set both in .env"
        )


# ── Tags ──────────────────────────────────────────────────────────────────────

def _get_or_create_tag(tag_name: str) -> dict:
    """
    Return {id, name} for tag_name, creating it via the organizers API if needed.

    Mealie requires the tag's database ID when patching a recipe's tag list.
    Sending only {name} without ID returns 422 Unprocessable Entity.
    """
    _check_configured()
    # Search for existing tag
    try:
        r = requests.get(
            f"{MEALIE_BASE_URL}/api/organizers/tags",
            headers=_headers(),
            params={"search": tag_name, "perPage": 20},
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        for tag in r.json().get("items", []):
            if tag.get("name", "").lower() == tag_name.lower():
                log.debug("Mealie tag found: '%s' id=%s", tag_name, tag["id"])
                return {"id": tag["id"], "name": tag["name"]}
    except requests.RequestException as e:
        raise MealieError(f"Failed to search tags: {e}") from e

    # Create the tag
    try:
        r = requests.post(
            f"{MEALIE_BASE_URL}/api/organizers/tags",
            headers=_headers(),
            json={"name": tag_name},
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        tag = r.json()
        log.info("Mealie tag created: '%s' id=%s", tag_name, tag["id"])
        return {"id": tag["id"], "name": tag["name"]}
    except requests.RequestException as e:
        raise MealieError(f"Failed to create tag '{tag_name}': {e}") from e


def add_tag_to_recipe(slug: str, tag_name: str) -> None:
    """
    Add tag_name to an existing Mealie recipe without disturbing existing tags.
    Looks up / creates the tag to get its ID, then PATCHes the recipe.
    """
    _check_configured()
    try:
        tag_obj = _get_or_create_tag(tag_name)
        detail  = get_recipe(slug)

        current_tags = detail.get("tags", [])
        for existing in current_tags:
            if isinstance(existing, dict):
                if existing.get("id") == tag_obj["id"] or \
                   existing.get("name", "").lower() == tag_name.lower():
                    log.debug("Tag '%s' already on recipe '%s'", tag_name, slug)
                    return  # already tagged

        new_tags = current_tags + [tag_obj]
        # Mealie's PATCH /api/recipes/{slug} has PUT semantics — it replaces
        # the entire recipe with whatever is sent.  Sending only {"tags": …}
        # causes a 422 because required fields are missing.  We must send the
        # full detail dict with the tags field updated in-place.
        detail["tags"] = new_tags
        r = requests.patch(
            f"{MEALIE_BASE_URL}/api/recipes/{slug}",
            headers=_headers(),
            json=detail,
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        log.info("Tagged recipe '%s' with '%s'", slug, tag_name)
    except requests.RequestException as e:
        raise MealieError(f"Failed to add tag '{tag_name}' to {slug}: {e}") from e


# ── Import ────────────────────────────────────────────────────────────────────

_COST_FIELDS = {"costPerServing", "cost", "price", "unitCost", "unitPrice",
                "totalCost", "ingredientCost"}


def _strip_cost_fields(detail: dict) -> dict:
    """
    Remove cost-related fields from a Mealie recipe detail dict.
    Called after URL import to keep ingredient lists clean.
    """
    cleaned_ings = []
    for ing in detail.get("recipeIngredient", []):
        if isinstance(ing, dict):
            cleaned_ings.append({k: v for k, v in ing.items() if k not in _COST_FIELDS})
        else:
            cleaned_ings.append(ing)
    if cleaned_ings != detail.get("recipeIngredient"):
        detail = {**detail, "recipeIngredient": cleaned_ings}
    return {k: v for k, v in detail.items() if k not in _COST_FIELDS}


def find_recipe_by_url(url: str) -> Optional[str]:
    """
    Search Mealie for a recipe whose orgURL matches url.
    Returns the slug if found, None otherwise.

    Used as a dedup guard before importing: if Mealie already holds this
    recipe (e.g. from a previous run or a DB reset) we return the existing
    slug instead of creating a duplicate.
    """
    _check_configured()
    try:
        r = requests.get(
            f"{MEALIE_BASE_URL}/api/recipes",
            headers=_headers(),
            params={"queryFilter": f'orgURL = "{_escape_filter_value(url)}"', "perPage": 5},
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        items = r.json().get("items", [])
        if items:
            slug = items[0].get("slug")
            log.info("find_recipe_by_url: found existing slug='%s' for %s", slug, url)
            return slug
    except requests.RequestException as e:
        log.debug("find_recipe_by_url: query failed for %s: %s", url, e)
    return None


def import_recipe_from_url(url: str) -> str:
    """
    Import a recipe from URL into Mealie via the URL importer.
    Returns the new recipe slug.
    After import, strips any cost fields from ingredients.
    """
    _check_configured()
    try:
        r = requests.post(
            f"{MEALIE_BASE_URL}/api/recipes/create/url",
            headers=_headers(),
            json={"url": url, "includeTags": False},
            timeout=30,
        )
        r.raise_for_status()
        slug = r.json()   # Mealie returns the slug as a bare JSON string
        log.info("Mealie URL import: '%s' → slug='%s'", url, slug)
    except requests.RequestException as e:
        raise MealieError(f"Failed to import {url}: {e}") from e

    # Strip cost fields from the imported recipe
    try:
        detail  = get_recipe(slug)
        cleaned = _strip_cost_fields(detail)
        if cleaned != detail:
            # Same PUT-semantics constraint — must send the full recipe body.
            r2 = requests.patch(
                f"{MEALIE_BASE_URL}/api/recipes/{slug}",
                headers=_headers(),
                json=cleaned,
                timeout=_TIMEOUT,
            )
            r2.raise_for_status()
            log.debug("Stripped cost fields from '%s'", slug)
    except Exception as e:
        log.debug("Cost-strip step skipped for '%s': %s", slug, e)

    # Turn Mealie's plain-text ingredient notes into parsed food/unit/quantity
    from app import ingredient_parsing
    ingredient_parsing.parse_recipe_safe(slug)

    return slug


# ── Recipe CRUD ───────────────────────────────────────────────────────────────

def get_recipe(slug: str) -> dict:
    """Returns full recipe detail for a given slug."""
    _check_configured()
    try:
        r = requests.get(
            f"{MEALIE_BASE_URL}/api/recipes/{slug}",
            headers=_headers(),
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        raise MealieError(f"Failed to fetch recipe {slug}: {e}") from e


def list_recipes(
    tag_name: Optional[str] = None,
    query_filter: Optional[str] = None,
    order_by: Optional[str] = None,
    page: int = 1,
    per_page: int = 50,
) -> dict:
    _check_configured()
    params: dict = {"page": page, "perPage": per_page}
    filter_parts: list[str] = []
    if tag_name:
        filter_parts.append(f'tags.name = "{_escape_filter_value(tag_name)}"')
    if query_filter:
        filter_parts.append(query_filter)
    if filter_parts:
        params["queryFilter"] = " AND ".join(filter_parts)
    if order_by:
        params["orderBy"] = order_by
    try:
        r = requests.get(
            f"{MEALIE_BASE_URL}/api/recipes",
            headers=_headers(), params=params, timeout=_TIMEOUT,
        )
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        raise MealieError(f"Failed to list recipes: {e}") from e


def recipe_has_tag(detail: dict, tag_name: str) -> bool:
    tag_lower = tag_name.lower()
    for tag in detail.get("tags", []):
        name = tag.get("name", "") if isinstance(tag, dict) else str(tag)
        if name.lower() == tag_lower:
            return True
    return False


_self_user_id: Optional[str] = None


def _current_user_id() -> str:
    """Id of the Mealie user that owns MEALIE_API_TOKEN (cached)."""
    global _self_user_id
    if _self_user_id is None:
        r = requests.get(f"{MEALIE_BASE_URL}/api/users/self", headers=_headers(), timeout=_TIMEOUT)
        r.raise_for_status()
        _self_user_id = r.json()["id"]
    return _self_user_id


def set_recipe_rating(slug: str, rating: int, favorite: bool = False) -> None:
    """
    Set the token user's star rating for a recipe.

    Mealie v2+ stores ratings per user (POST /api/users/{id}/ratings/{slug});
    the recipe's displayed rating is computed from them.  The old
    PATCH /api/recipes/{slug} {"rating": n} returns 200 but is ignored.

    favorite=True also marks the recipe a favorite; False never clears a
    favorite the user set in Mealie themselves.
    """
    _check_configured()
    body: dict = {"rating": rating}
    if favorite:
        body["isFavorite"] = True
    try:
        r = requests.post(
            f"{MEALIE_BASE_URL}/api/users/{_current_user_id()}/ratings/{slug}",
            headers=_headers(), json=body, timeout=_TIMEOUT,
        )
        r.raise_for_status()
    except (requests.RequestException, KeyError, ValueError) as e:
        raise MealieError(f"Failed to set rating for {slug}: {e}") from e


def get_top_rated_recipes(min_rating: int = 4, page: int = 1, per_page: int = 20) -> list[dict]:
    _check_configured()
    try:
        result = list_recipes(
            query_filter=f"rating >= {min_rating}",
            order_by="rating",
            page=page,
            per_page=per_page,
        )
        return result.get("items", [])
    except MealieError:
        return []


# ── Categories ────────────────────────────────────────────────────────────────

def _get_or_create_category(name: str) -> dict:
    """
    Return {id, name, slug} for a category, creating it if it doesn't exist.
    Same pattern as _get_or_create_tag — Mealie requires the ID when patching.
    """
    _check_configured()
    try:
        r = requests.get(
            f"{MEALIE_BASE_URL}/api/organizers/categories",
            headers=_headers(),
            params={"search": name, "perPage": 20},
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        for cat in r.json().get("items", []):
            if cat.get("name", "").lower() == name.lower():
                log.debug("Mealie category found: '%s' id=%s", name, cat["id"])
                return {"id": cat["id"], "name": cat["name"], "slug": cat.get("slug", "")}
    except requests.RequestException as e:
        log.debug("Category search failed for '%s': %s", name, e)

    try:
        r = requests.post(
            f"{MEALIE_BASE_URL}/api/organizers/categories",
            headers=_headers(),
            json={"name": name},
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        cat = r.json()
        log.info("Mealie category created: '%s' id=%s", name, cat["id"])
        return {"id": cat["id"], "name": cat["name"], "slug": cat.get("slug", "")}
    except requests.RequestException as e:
        raise MealieError(f"Failed to create category '{name}': {e}") from e


def set_recipe_categories(slug: str, category_names: list[str]) -> None:
    """
    Set recipe categories on a Mealie recipe, merging with any existing ones.
    Categories are looked up / created as needed.
    Best-effort — logs and returns quietly on failure.
    """
    _check_configured()
    try:
        detail = get_recipe(slug)
        existing = {c["name"].lower() for c in (detail.get("recipeCategory") or [])}
        new_cats = []
        for name in category_names:
            if name.lower() in existing:
                continue
            try:
                new_cats.append(_get_or_create_category(name))
            except MealieError as e:
                log.debug("Skipping category '%s': %s", name, e)
        if not new_cats:
            return
        detail["recipeCategory"] = list(detail.get("recipeCategory") or []) + new_cats
        r = requests.patch(
            f"{MEALIE_BASE_URL}/api/recipes/{slug}",
            headers=_headers(),
            json=detail,
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        log.info("Set categories %s on '%s'", [c['name'] for c in new_cats], slug)
    except Exception as e:
        log.debug("set_recipe_categories skipped for '%s': %s", slug, e)


# ── Meal plan ─────────────────────────────────────────────────────────────────

def add_to_mealie_meal_plan(slug: str, date_str: str, entry_type: str = "dinner") -> None:
    """
    Add a recipe to Mealie's meal planner for the given date.
    date_str should be ISO format YYYY-MM-DD (Monday of the planning week).
    Best-effort — logs at INFO so failures are visible.
    """
    _check_configured()
    try:
        # Get the recipe's Mealie UUID from its slug
        detail = get_recipe(slug)
        recipe_id = detail.get("id")
        if not recipe_id:
            log.warning("add_to_mealie_meal_plan: no id for slug=%s", slug)
            return

        # Check if an entry for this recipe+date already exists
        try:
            existing = requests.get(
                f"{MEALIE_BASE_URL}/api/households/mealplans",
                headers=_headers(),
                params={"start_date": date_str, "end_date": date_str},
                timeout=_TIMEOUT,
            )
            if existing.ok:
                entries = existing.json().get("items", [])
                for e in entries:
                    if e.get("recipeId") == recipe_id or e.get("recipe_id") == recipe_id:
                        log.info("Meal plan entry already exists for '%s' on %s", slug, date_str)
                        return
        except Exception as _ce:
            log.debug("Meal plan duplicate check failed: %s", _ce)

        # Mealie v1.x uses camelCase in JSON body
        payload = {
            "date":      date_str,
            "entryType": entry_type,
            "recipeId":  recipe_id,
            "title":     detail.get("name", slug),
        }
        r = requests.post(
            f"{MEALIE_BASE_URL}/api/households/mealplans",
            headers=_headers(),
            json=payload,
            timeout=_TIMEOUT,
        )
        if not r.ok:
            log.warning("Meal plan add failed for '%s' (%s): %s — body: %s",
                        slug, date_str, r.status_code, r.text[:300])
            return
        log.info("Added '%s' to Mealie meal plan for %s", detail.get("name", slug), date_str)
    except Exception as e:
        log.warning("add_to_mealie_meal_plan failed for slug=%s: %s", slug, e)


def remove_from_mealie_meal_plan(slug: str, week_start: str) -> int:
    """Delete Mealie meal-plan entries for this recipe in the week starting
    week_start (YYYY-MM-DD). Best-effort; returns how many were deleted."""
    from datetime import date as _d, timedelta as _td
    _check_configured()
    try:
        recipe_id = get_recipe(slug).get("id")
    except Exception as e:
        log.info("remove_from_mealie_meal_plan: %s not in Mealie (%s)", slug, e)
        return 0
    start = _d.fromisoformat(week_start)
    r = requests.get(f"{MEALIE_BASE_URL}/api/households/mealplans", headers=_headers(),
                     params={"start_date": str(start), "end_date": str(start + _td(days=6)), "perPage": -1},
                     timeout=_TIMEOUT)
    r.raise_for_status()
    n = 0
    for e in r.json().get("items", []):
        if recipe_id and (e.get("recipeId") == recipe_id or e.get("recipe_id") == recipe_id):
            d = requests.delete(f"{MEALIE_BASE_URL}/api/households/mealplans/{e['id']}",
                                headers=_headers(), timeout=_TIMEOUT)
            if d.ok:
                n += 1
            else:
                log.warning("Meal plan delete failed for %s: %s %s", slug, d.status_code, d.text[:200])
    if n:
        log.info("Removed '%s' from Mealie meal plan for week %s (%d entr%s)", slug, week_start, n, "y" if n == 1 else "ies")
    return n


def patch_recipe_ingredients(slug: str, ingredient_strings: list[str], base_servings: Optional[float] = None) -> None:
    """
    Re-parse our scraped ingredient strings and update the Mealie recipe's
    ingredient quantities/units in-place, preserving Mealie's food references.
    Only updates quantity=0 or null ingredients — leaves correctly parsed ones alone.
    """
    _check_configured()
    import re as _re

    _FRAC = {"¼": 0.25, "½": 0.5, "¾": 0.75, "⅓": 1/3, "⅔": 2/3,
             "⅛": 0.125, "⅜": 0.375, "⅝": 0.625, "⅞": 0.875}
    _UNIT_MAP = {
        "tsp": "teaspoon", "tbsp": "tablespoon", "tablespoons": "tablespoon",
        "teaspoons": "teaspoon", "cups": "cup", "oz": "ounce", "ounces": "ounce",
        "lbs": "pound", "lb": "pound", "pounds": "pound", "g": "gram",
        "grams": "gram", "kg": "kilogram", "ml": "milliliter", "l": "liter",
        "cloves": "clove",
    }
    _ING_RE = _re.compile(
        r"^\s*(?P<qty>[\d¼½¾⅓⅔⅛⅜⅝⅞]+(?:[\.\/]\d+)?)"
        r"\s*(?P<unit>cups?|tbsp|tsp|tablespoons?|teaspoons?|lbs?|oz|g|kg|ml|l|"
        r"ounces?|pounds?|grams?|cloves?)?"
        r"(?:\(s\))?\s",
        _re.IGNORECASE,
    )

    def _qty(s: str) -> Optional[float]:
        for ch, v in _FRAC.items():
            if ch in s:
                rest = s.replace(ch, "").strip()
                try: return v + float(rest) if rest else v
                except ValueError: return v
        try:
            if "/" in s:
                n, d = s.split("/", 1)
                return float(n.strip()) / float(d.strip())
            return float(s.strip())
        except (ValueError, ZeroDivisionError):
            return None

    # Build a lookup from our parsed strings: index → (qty, unit)
    parsed: list[tuple] = []
    for raw in ingredient_strings:
        m = _ING_RE.match(raw.strip())
        if m:
            q = _qty(m.group("qty"))
            u_raw = m.group("unit")
            u = _UNIT_MAP.get((u_raw or "").lower(), u_raw)
            if u and u.lower() in ("unit", "units", "each"):
                u = None
            parsed.append((q, u))
        else:
            parsed.append((None, None))

    try:
        detail = get_recipe(slug)
        mealie_ings = detail.get("recipeIngredient", [])
        changed = 0

        for i, ing in enumerate(mealie_ings):
            if i >= len(parsed):
                break
            q, u = parsed[i]
            if q is None:
                continue

            cur_qty = ing.get("quantity")
            # Only update if Mealie has 0 or null quantity
            if cur_qty and cur_qty != 0.0:
                continue

            ing["quantity"] = q
            # Only update unit if Mealie has none and we parsed one
            if u and ing.get("unit") is None:
                ing["unit"] = {"name": u}
            changed += 1

        if changed == 0:
            log.info("patch_recipe_ingredients: all quantities already set for '%s'", slug)
            return

        if base_servings and base_servings > 0 and not detail.get("recipeServings"):
            detail["recipeServings"] = base_servings

        r = requests.patch(
            f"{MEALIE_BASE_URL}/api/recipes/{slug}",
            headers=_headers(),
            json=detail,
            timeout=_TIMEOUT,
        )
        if not r.ok:
            log.warning("patch_recipe_ingredients: Mealie %s for '%s' — %s",
                        r.status_code, slug, r.text[:300])
            return
        log.info("Patched %d ingredient quantities on Mealie recipe '%s'", changed, slug)
    except Exception as e:
        log.warning("patch_recipe_ingredients failed for slug=%s: %s", slug, e)




# ── Shopping lists (Patch 154: "Send Shopping List") ──────────────────────────

_PLANNER_TAG = "recipe_planner_week"   # extras key marking items the planner added


def get_shopping_lists() -> list[dict]:
    """[{id, name}] for the household's Mealie shopping lists."""
    _check_configured()
    r = requests.get(f"{MEALIE_BASE_URL}/api/households/shopping/lists", headers=_headers(),
                     params={"perPage": 100}, timeout=_TIMEOUT)
    r.raise_for_status()
    return [{"id": l["id"], "name": (l.get("name") or "").strip()} for l in r.json().get("items", [])]


def default_shopping_list_id() -> Optional[str]:
    """The list named 'Groceries' (or 'Shopping List'), else the only list."""
    lists = get_shopping_lists()
    for want in ("groceries", "shopping list"):
        for l in lists:
            if l["name"].lower() == want:
                return l["id"]
    return lists[0]["id"] if len(lists) == 1 else None


def _labels_by_name() -> dict:
    try:
        r = requests.get(f"{MEALIE_BASE_URL}/api/groups/labels", headers=_headers(),
                         params={"perPage": 500}, timeout=_TIMEOUT)
        r.raise_for_status()
        return {(l.get("name") or "").strip().lower(): l["id"] for l in r.json().get("items", [])}
    except Exception as e:
        log.debug("Mealie labels unavailable: %s", e)
        return {}


def _food_labels() -> dict:
    """food name (lower) -> labelId, for foods that have a label in Mealie."""
    out, page = {}, 1
    try:
        while True:
            r = requests.get(f"{MEALIE_BASE_URL}/api/foods", headers=_headers(),
                             params={"page": page, "perPage": 500}, timeout=_TIMEOUT)
            r.raise_for_status()
            d = r.json()
            for f in d.get("items", []):
                if f.get("labelId"):
                    for k in ("name", "pluralName"):
                        if f.get(k):
                            out.setdefault(f[k].strip().lower(), f["labelId"])
            if page >= (d.get("total_pages") or d.get("totalPages") or 1):
                return out
            page += 1
    except Exception as e:
        log.debug("Mealie food labels unavailable: %s", e)
        return out


def _fmt_qty(q) -> str:
    if q is None:
        return ""
    try:
        q = float(q)
    except (TypeError, ValueError):
        return str(q)
    return str(int(q)) if q == int(q) else f"{q:g}"


_UNIT_WORDS = {"lb", "lbs", "pound", "pounds", "oz", "ounce", "ounces", "g", "kg", "gram", "grams",
               "ml", "l", "cup", "cups", "tsp", "tbsp", "teaspoon", "teaspoons", "tablespoon",
               "tablespoons", "pt", "pint", "qt", "quart", "can", "cans", "pkg", "package", "bag",
               "bunch", "head", "jar", "bottle", "box", "multi", "x", "of", "a", "the", "fresh"}


def _words(text: str) -> set:
    """Comparable words for 'already on the list' checks: lower-case, singular,
    quantities / units / punctuation dropped."""
    import re as _re
    out = set()
    for w in _re.findall(r"[a-z]+", (text or "").lower()):
        if w in _UNIT_WORDS:
            continue
        if len(w) > 3 and w.endswith("es") and w[:-2].endswith(("o", "ch", "sh")):
            w = w[:-2]
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(w)
    return out


def push_shopping_list(list_id: str, shopping_list: dict, week_start: str) -> dict:
    """
    Append the planner's shopping list to a Mealie shopping list.

    Items are plain text ("Chicken breast (1.5 lb)"). Nothing on the list is
    removed. An item is skipped when an unchecked item already on the list
    names the same thing once quantities, units and plurals are ignored
    ("Chicken Breast-1.5 lbs" = "chicken breast"). Matching is exact on the
    remaining words, so "red onion" on the list does not hide "onion" — a
    duplicate is better than a missing item.
    """
    _check_configured()
    r = requests.get(f"{MEALIE_BASE_URL}/api/households/shopping/lists/{list_id}",
                     headers=_headers(), timeout=_TIMEOUT)
    r.raise_for_status()
    on_list = []
    for i in r.json().get("listItems") or []:
        if i.get("checked"):
            continue
        txt = " ".join(filter(None, [i.get("note"), i.get("display"), (i.get("food") or {}).get("name")]))
        ws = _words(txt)
        if ws:
            on_list.append(ws)
    skipped = []

    labels = _labels_by_name()
    food_labels = _food_labels()
    items = []
    for section, sec_items in (shopping_list.get("shopping_by_section") or {}).items():
        for it in sec_items:
            name = (it.get("item") or "").strip()
            if not name:
                continue
            key = _words(name)
            if key and key in on_list:
                skipped.append(name)
                continue
            on_list.append(key)
            parts = []
            qty = _fmt_qty(it.get("quantity"))
            if qty and qty != "0":
                parts.append(f"{qty} {it.get('unit') or ''}".strip())
            if it.get("package_label"):
                parts.append(it["package_label"])
            text = name[:1].upper() + name[1:]
            if parts:
                text += f" ({' · '.join(parts)})"
            row = {"shoppingListId": list_id, "note": text, "quantity": 0, "isFood": False,
                   "extras": {_PLANNER_TAG: week_start}}
            label_id = food_labels.get(name.lower()) or labels.get((section or "").lower())
            if label_id:
                row["labelId"] = label_id
            items.append(row)

    if items:
        c = requests.post(f"{MEALIE_BASE_URL}/api/households/shopping/items/create-bulk",
                          headers=_headers(), json=items, timeout=_TIMEOUT)
        if not c.ok:
            raise MealieError(f"Mealie {c.status_code} adding items: {c.text[:300]}")
    log.info("Mealie shopping list %s: added %d items for week %s (skipped %d already on the list)",
             list_id, len(items), week_start, len(skipped))
    return {"sent": len(items), "skipped": len(skipped), "skipped_items": skipped}
