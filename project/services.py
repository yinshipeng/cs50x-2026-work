"""Business rules for PantryPilot.

Routes stay thin: validation, stock matching, first-expired-first-out (FEFO)
consumption, and shopping-list arithmetic live here so they can be tested
without a browser.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

SOON_DAYS = 3
CATEGORIES = ("Produce", "Protein", "Dairy", "Grains", "Pantry")
UNITS = ("g", "ml", "pcs")
MAX_QUANTITY = 1_000_000

RECIPE_EMOJI = {
    "tomato-spinach-frittata": "🍳",
    "creamy-tomato-pasta": "🍝",
    "lemon-chickpea-rice-bowl": "🥗",
    "golden-oat-pancakes": "🥞",
    "garden-fried-rice": "🍚",
    "banana-peanut-butter-oats": "🥣",
    "spinach-lentil-soup": "🍲",
    "crispy-potato-hash": "🥔",
    "tomato-lentil-dal": "🍛",
    "banana-yogurt-smoothie": "🥤",
    "cheddar-quesadillas": "🫓",
    "tofu-veggie-stir-fry": "🍱",
    "mushroom-spinach-rice-skillet": "🍄",
}


class ValidationError(ValueError):
    """A user-facing input problem."""


class InsufficientStock(Exception):
    """Raised when a recipe cannot be cooked from the current pantry."""

    def __init__(self, name: str, shortfall: int, unit: str):
        self.name = name
        self.shortfall = shortfall
        self.unit = unit
        super().__init__(f"You still need {shortfall:,} {unit} of {name}.")


def _today(today: date | None) -> date:
    return today or date.today()


def format_quantity(value: int | float) -> str:
    """Render whole quantities with thousands separators; never show 2.0."""
    if float(value).is_integer():
        return f"{int(value):,}"
    return f"{float(value):,.2f}".rstrip("0").rstrip(".")


def clean_name(raw: str | None) -> str:
    name = " ".join((raw or "").split())
    if not name:
        raise ValidationError("Enter an ingredient name.")
    if len(name) > 60:
        raise ValidationError("Ingredient names must be 60 characters or fewer.")
    return name


def positive_int(raw: Any, label: str = "Quantity") -> int:
    if isinstance(raw, bool):
        raise ValidationError(f"{label} must be a whole number.")
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        raise ValidationError(f"{label} must be a whole number.") from None
    if value <= 0:
        raise ValidationError(f"{label} must be greater than zero.")
    if value > MAX_QUANTITY:
        raise ValidationError(f"{label} looks too large. Keep it under {MAX_QUANTITY:,}.")
    return value


def parse_date(raw: str | None, label: str = "Date") -> date:
    try:
        return date.fromisoformat((raw or "").strip())
    except ValueError:
        raise ValidationError(f"{label} must be a valid date.") from None


def validate_expiry(raw: str | None, today: date | None = None) -> date:
    parsed = parse_date(raw, "Expiry date")
    if parsed < _today(today):
        raise ValidationError("Expiry date cannot be in the past.")
    return parsed


def _get_or_create_ingredient(db, raw_name: str, category: str, unit: str) -> int:
    name = clean_name(raw_name)
    if category not in CATEGORIES:
        raise ValidationError("Choose a valid food category.")
    if unit not in UNITS:
        raise ValidationError("Choose a valid unit (g, ml, or pcs).")
    existing = db.execute(
        "SELECT id, unit FROM ingredients WHERE name = ? COLLATE NOCASE", (name,)
    ).fetchone()
    if existing:
        if existing["unit"] != unit:
            raise ValidationError(
                f"{name} is tracked in {existing['unit']}; please use that unit."
            )
        return existing["id"]
    cursor = db.execute(
        "INSERT INTO ingredients (name, category, unit) VALUES (?, ?, ?)",
        (name, category, unit),
    )
    return cursor.lastrowid


# ---------------------------------------------------------------------------
# Reading the pantry


def expiry_status(expires_on: str, today: date | None = None) -> dict[str, Any]:
    today = _today(today)
    days = (date.fromisoformat(expires_on) - today).days
    if days < 0:
        label, tone = "Past date", "past"
    elif days == 0:
        label, tone = "Use today", "urgent"
    elif days == 1:
        label, tone = "Tomorrow", "urgent"
    elif days <= SOON_DAYS:
        label, tone = f"{days} days left", "soon"
    else:
        label, tone = f"{days} days left", "fresh"
    return {"days": days, "label": label, "tone": tone, "use_soon": days <= SOON_DAYS}


def pantry_lots(db, today: date | None = None) -> list[dict[str, Any]]:
    today = _today(today)
    rows = db.execute(
        """
        SELECT l.id, l.ingredient_id, l.quantity, l.expires_on, l.added_on,
               i.name, i.category, i.unit
        FROM stock_lots l JOIN ingredients i ON i.id = l.ingredient_id
        ORDER BY l.expires_on ASC, i.name COLLATE NOCASE ASC, l.id ASC
        """
    ).fetchall()
    lots = []
    for row in rows:
        lot = dict(row)
        lot.update(expiry_status(row["expires_on"], today))
        expiry_day = date.fromisoformat(row["expires_on"])
        lot["expiry_label"] = f"{expiry_day:%b} {expiry_day.day}"
        lots.append(lot)
    return lots


def stock_totals(db) -> dict[int, int]:
    rows = db.execute(
        "SELECT ingredient_id, SUM(quantity) AS total FROM stock_lots GROUP BY ingredient_id"
    ).fetchall()
    return {row["ingredient_id"]: int(row["total"]) for row in rows}


def ingredient_catalog(db) -> list[dict[str, Any]]:
    return [dict(r) for r in db.execute(
        "SELECT id, name, category, unit FROM ingredients ORDER BY name COLLATE NOCASE"
    ).fetchall()]


# ---------------------------------------------------------------------------
# Recipe matching


def recipes_overview(db, today: date | None = None) -> list[dict[str, Any]]:
    """Score every recipe against the pantry, best candidates first."""
    today = _today(today)
    recipes = [dict(r) for r in db.execute("SELECT * FROM recipes").fetchall()]
    requirements: dict[int, list[dict[str, Any]]] = {}
    for row in db.execute(
        """
        SELECT ri.recipe_id, ri.ingredient_id, ri.quantity AS need,
               i.name, i.unit, i.category
        FROM recipe_ingredients ri
        JOIN ingredients i ON i.id = ri.ingredient_id
        ORDER BY i.name COLLATE NOCASE
        """
    ).fetchall():
        requirements.setdefault(row["recipe_id"], []).append(dict(row))

    totals = stock_totals(db)
    urgent_cutoff = (today + timedelta(days=SOON_DAYS)).isoformat()
    urgent_totals = {
        row["ingredient_id"]: int(row["total"])
        for row in db.execute(
            """
            SELECT ingredient_id, SUM(quantity) AS total
            FROM stock_lots WHERE expires_on <= ? GROUP BY ingredient_id
            """,
            (urgent_cutoff,),
        ).fetchall()
    }

    for recipe in recipes:
        needs = requirements.get(recipe["id"], [])
        coverage_sum = 0.0
        missing: list[dict[str, Any]] = []
        urgent_qty = 0
        for req in needs:
            have = totals.get(req["ingredient_id"], 0)
            need = req["need"]
            shortfall = max(need - have, 0)
            covered = need - shortfall
            req["have"] = min(have, need)
            req["shortfall"] = shortfall
            req["enabled"] = shortfall == 0
            soon_available = min(need, have, urgent_totals.get(req["ingredient_id"], 0))
            req["soon_qty"] = soon_available
            if soon_available > 0:
                urgent_qty += 1
            coverage_sum += covered / need
            if shortfall:
                missing.append({
                    "ingredient_id": req["ingredient_id"],
                    "name": req["name"],
                    "shortfall": shortfall,
                    "unit": req["unit"],
                })
        recipe["requirements"] = needs
        recipe["missing"] = missing
        recipe["ready"] = not missing
        recipe["missing_count"] = len(missing)
        recipe["coverage_pct"] = round(100 * coverage_sum / len(needs)) if needs else 0
        recipe["uses_soon"] = urgent_qty
        recipe["emoji"] = RECIPE_EMOJI.get(recipe["slug"], "🍽️")
        if recipe["ready"] and urgent_qty:
            recipe["badge"], recipe["badge_class"] = "Rescue pick", "rescue"
        elif recipe["ready"]:
            recipe["badge"], recipe["badge_class"] = "Ready to cook", "ready"
        elif len(missing) == 1:
            recipe["badge"], recipe["badge_class"] = "Almost there", "almost"
        else:
            recipe["badge"], recipe["badge_class"] = "Needs a shop", "shop"

    # Ready meals come first. Among them, those rescuing more expiring
    # ingredients win, then the fastest recipe. Partial matches are ranked
    # by how few items are missing and then by pantry coverage.
    def rank(recipe: dict[str, Any]):
        if recipe["ready"]:
            return (0, -recipe["uses_soon"], recipe["minutes"], recipe["title"])
        return (1, recipe["missing_count"], -recipe["coverage_pct"], -recipe["uses_soon"], recipe["title"])

    recipes.sort(key=rank)
    return recipes


def recipe_detail(db, slug: str, today: date | None = None) -> dict[str, Any] | None:
    for recipe in recipes_overview(db, today):
        if recipe["slug"] == slug:
            recipe["steps"] = [r["instruction"] for r in db.execute(
                "SELECT instruction FROM recipe_steps WHERE recipe_id = ? ORDER BY position",
                (recipe["id"],),
            ).fetchall()]
            return recipe
    return None


# ---------------------------------------------------------------------------
# Pantry, shopping, and cooking write operations


def add_stock(db, name: str, category: str, raw_quantity: Any, unit: str,
              raw_expiry: str | None, today: date | None = None) -> int:
    quantity = positive_int(raw_quantity)
    expiry = validate_expiry(raw_expiry, today).isoformat()
    ingredient_id = _get_or_create_ingredient(db, name, category, unit)
    cursor = db.execute(
        "INSERT INTO stock_lots (ingredient_id, quantity, expires_on, added_on) VALUES (?, ?, ?, ?)",
        (ingredient_id, quantity, expiry, _today(today).isoformat()),
    )
    return cursor.lastrowid


def add_shopping_item(db, name: str, category: str, raw_quantity: Any, unit: str) -> int:
    quantity = positive_int(raw_quantity)
    ingredient_id = _get_or_create_ingredient(db, name, category, unit)
    db.execute(
        """
        INSERT INTO shopping_items (ingredient_id, quantity) VALUES (?, ?)
        ON CONFLICT(ingredient_id) DO UPDATE SET
            quantity = shopping_items.quantity + excluded.quantity,
            checked = 0
        """,
        (ingredient_id, quantity),
    )
    return ingredient_id


def add_shortfalls_to_shopping(db, slug: str, today: date | None = None) -> int:
    recipe = recipe_detail(db, slug, today)
    if recipe is None:
        raise ValidationError("That recipe could not be found.")
    if recipe["ready"]:
        return 0
    for item in recipe["missing"]:
        db.execute(
            """
            INSERT INTO shopping_items (ingredient_id, quantity) VALUES (?, ?)
            ON CONFLICT(ingredient_id) DO UPDATE SET
                quantity = shopping_items.quantity + excluded.quantity,
                checked = 0
            """,
            (item["ingredient_id"], item["shortfall"]),
        )
    return len(recipe["missing"])


def shopping_list(db) -> list[dict[str, Any]]:
    return [dict(r) for r in db.execute(
        """
        SELECT s.id, s.ingredient_id, s.quantity, s.checked, s.created_at,
               i.name, i.category, i.unit
        FROM shopping_items s JOIN ingredients i ON i.id = s.ingredient_id
        ORDER BY s.checked ASC, i.name COLLATE NOCASE ASC
        """
    ).fetchall()]


def receive_checked(db, expiry_dates: dict[str, str], today: date | None = None) -> int:
    """Move checked purchases into stock. All dates validate before any write."""
    today = _today(today)
    checked = db.execute(
        """
        SELECT s.id, s.ingredient_id, s.quantity, i.name
        FROM shopping_items s JOIN ingredients i ON i.id = s.ingredient_id
        WHERE s.checked = 1 ORDER BY s.id
        """
    ).fetchall()
    if not checked:
        raise ValidationError("Tick at least one item in your basket first.")
    prepared = []
    for item in checked:
        raw = expiry_dates.get(str(item["id"]))
        if not raw:
            raise ValidationError(f"Choose an expiry date for {item['name']}.")
        expiry = validate_expiry(raw, today)
        prepared.append((item, expiry.isoformat()))
    for item, expiry in prepared:
        db.execute(
            "INSERT INTO stock_lots (ingredient_id, quantity, expires_on, added_on) VALUES (?, ?, ?, ?)",
            (item["ingredient_id"], item["quantity"], expiry, today.isoformat()),
        )
        db.execute("DELETE FROM shopping_items WHERE id = ?", (item["id"],))
    return len(prepared)


def cook_recipe(db, slug: str, today: date | None = None) -> dict[str, Any]:
    """Atomically cook a recipe, consuming lots first-expired-first-out."""
    recipe = recipe_detail(db, slug, today)
    if recipe is None:
        raise ValidationError("That recipe could not be found.")
    totals = stock_totals(db)
    # Check every ingredient before mutating anything.
    for req in recipe["requirements"]:
        have = totals.get(req["ingredient_id"], 0)
        if have < req["need"]:
            raise InsufficientStock(req["name"], req["need"] - have, req["unit"])

    for req in recipe["requirements"]:
        remaining = req["need"]
        lots = db.execute(
            """
            SELECT id, quantity FROM stock_lots
            WHERE ingredient_id = ? ORDER BY expires_on ASC, id ASC
            """,
            (req["ingredient_id"],),
        ).fetchall()
        for lot in lots:
            if remaining == 0:
                break
            take = min(lot["quantity"], remaining)
            if take == lot["quantity"]:
                db.execute("DELETE FROM stock_lots WHERE id = ?", (lot["id"],))
            else:
                db.execute(
                    "UPDATE stock_lots SET quantity = quantity - ? WHERE id = ?",
                    (take, lot["id"]),
                )
            remaining -= take
    db.execute("INSERT INTO cooked_meals (recipe_id, cooked_at) VALUES (?, ?)",
               (recipe["id"], _today(today).isoformat()))
    return recipe


# ---------------------------------------------------------------------------
# Meal plan


def add_to_plan(db, slug: str, raw_date: str | None, today: date | None = None) -> str | None:
    """Schedule a recipe. Returns its title, or None if it was already planned."""
    today = _today(today)
    recipe = recipe_detail(db, slug, today)
    if recipe is None:
        raise ValidationError("That recipe could not be found.")
    planned = parse_date(raw_date, "Plan date")
    if planned < today:
        raise ValidationError("Plan dates cannot be in the past.")
    if planned > today + timedelta(days=60):
        raise ValidationError("Plan dates can be at most 60 days ahead.")
    cursor = db.execute(
        "INSERT OR IGNORE INTO meal_plan (planned_for, recipe_id) VALUES (?, ?)",
        (planned.isoformat(), recipe["id"]),
    )
    return recipe["title"] if cursor.rowcount else None


def upcoming_plan(db, today: date | None = None, limit: int | None = None) -> list[dict[str, Any]]:
    today = _today(today)
    sql = """
        SELECT p.id, p.planned_for, p.recipe_id, r.title, r.minutes, r.slug, r.servings
        FROM meal_plan p JOIN recipes r ON r.id = p.recipe_id
        WHERE p.planned_for >= ? ORDER BY p.planned_for ASC, p.id ASC
    """
    params: list[Any] = [today.isoformat()]
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)
    entries = []
    for row in db.execute(sql, params).fetchall():
        entry = dict(row)
        planned = date.fromisoformat(row["planned_for"])
        delta = (planned - today).days
        entry["day_label"] = "Today" if delta == 0 else "Tomorrow" if delta == 1 else planned.strftime("%A")
        entry["date_label"] = f"{planned:%b} {planned.day}"
        entry["from_plan"] = True
        entries.append(entry)
    return entries
