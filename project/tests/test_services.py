"""Business-rule tests: matching, FEFO stock, shopping arithmetic, planning."""

from datetime import date, timedelta

import pytest

import services as svc
from conftest import TODAY


def scalar(db, sql, params=()):
    return db.execute(sql, params).fetchone()[0]


def stock(db, name):
    row = db.execute(
        """SELECT COALESCE(SUM(l.quantity), 0)
           FROM stock_lots l JOIN ingredients i ON i.id = l.ingredient_id
           WHERE i.name = ?""",
        (name,),
    ).fetchone()
    return int(row[0])


# ------------------------------------------------------------ seed / reading

def test_seed_is_complete_and_consistent(db):
    assert scalar(db, "SELECT COUNT(*) FROM ingredients") == 25
    assert scalar(db, "SELECT COUNT(*) FROM recipes") == 13
    assert scalar(db, "SELECT COUNT(*) FROM stock_lots") == 27
    assert scalar(db, "SELECT COUNT(*) FROM meal_plan") == 2
    assert scalar(db, "SELECT COUNT(*) FROM cooked_meals") == 0
    step_counts = [r[0] for r in db.execute("SELECT COUNT(*) FROM recipe_steps GROUP BY recipe_id")]
    assert len(step_counts) == 13 and min(step_counts) >= 3
    # A recipe with no quantities is not possible under the composite key.
    assert scalar(db, "SELECT COUNT(*) FROM recipes r WHERE NOT EXISTS (SELECT 1 FROM recipe_ingredients ri WHERE ri.recipe_id = r.id)") == 0
    # Every foreign key resolves to a real row.
    assert db.execute("PRAGMA foreign_key_check").fetchall() == []


@pytest.mark.parametrize(
    "offset,label,tone,soon",
    [
        (-1, "Past date", "past", True),
        (-30, "Past date", "past", True),
        (0, "Use today", "urgent", True),
        (1, "Tomorrow", "urgent", True),
        (2, "2 days left", "soon", True),
        (3, "3 days left", "soon", True),
        (4, "4 days left", "fresh", False),
        (30, "30 days left", "fresh", False),
    ],
)
def test_expiry_status_boundaries(offset, label, tone, soon):
    result = svc.expiry_status((TODAY + timedelta(days=offset)).isoformat(), TODAY)
    assert result == {"days": offset, "label": label, "tone": tone, "use_soon": soon}


def test_pantry_lots_oldest_first_with_labels(db):
    lots = svc.pantry_lots(db, TODAY)
    assert len(lots) == 27
    assert [lot["expires_on"] for lot in lots] == sorted(lot["expires_on"] for lot in lots)
    urgent = [lot for lot in lots if lot["use_soon"]]
    assert len(urgent) == 4
    assert [(lot["name"], lot["quantity"], lot["label"]) for lot in urgent] == [
        ("Spinach", 80, "Tomorrow"),
        ("Mushrooms", 100, "2 days left"),
        ("Tofu", 200, "2 days left"),
        ("Tomatoes", 380, "2 days left"),
    ]
    assert lots[0]["expiry_label"] == "Dec 29"
    assert len(svc.ingredient_catalog(db)) == 25


def test_format_quantity():
    assert svc.format_quantity(0) == "0"
    assert svc.format_quantity(1000) == "1,000"
    assert svc.format_quantity(2.0) == "2"
    assert svc.format_quantity(1.256) == "1.26"


# --------------------------------------------------------- recipe matching

def test_overview_scores_and_orders_recipes(db):
    overview = svc.recipes_overview(db, TODAY)
    assert len(overview) == 13
    assert sum(recipe["ready"] for recipe in overview) == 11
    assert [r["ready"] for r in overview] == [True] * 11 + [False] * 2
    for recipe in overview:
        assert 0 < recipe["coverage_pct"] <= 100
        assert recipe["emoji"]
        for req in recipe["requirements"]:
            assert req["enabled"] == (req["shortfall"] == 0)
            assert req["shortfall"] == max(req["need"] - req["have"], 0)

    # Within ready recipes, rescue picks precede other ready dishes.
    ready = [r for r in overview if r["ready"]]
    assert [r["uses_soon"] for r in ready] == sorted([r["uses_soon"] for r in ready], reverse=True)
    assert ready[0]["badge"] == "Rescue pick" and ready[0]["uses_soon"] > 0
    # Time is the tie-breaker within equal rescue counts.
    for a, b in zip(ready, ready[1:]):
        if a["uses_soon"] == b["uses_soon"]:
            assert (a["minutes"], a["title"]) <= (b["minutes"], b["title"])

    incomplete = {r["slug"]: r for r in overview if not r["ready"]}
    assert set(incomplete) == {"creamy-tomato-pasta", "mushroom-spinach-rice-skillet"}
    assert incomplete["creamy-tomato-pasta"]["missing"] == [
        {"ingredient_id": incomplete["creamy-tomato-pasta"]["missing"][0]["ingredient_id"],
         "name": "Pasta", "shortfall": 80, "unit": "g"}
    ]
    assert incomplete["creamy-tomato-pasta"]["badge_class"] == "almost"
    assert incomplete["mushroom-spinach-rice-skillet"]["missing"][0]["name"] == "Mushrooms"
    assert incomplete["mushroom-spinach-rice-skillet"]["missing"][0]["shortfall"] == 100


def test_recipe_detail_has_ordered_steps_and_404_is_none(db):
    recipe = svc.recipe_detail(db, "tomato-spinach-frittata", TODAY)
    assert recipe["title"] == "Tomato & Spinach Frittata"
    assert 4 <= len(recipe["steps"]) <= 5
    assert recipe["steps"][0].startswith("Whisk the eggs")
    assert recipe["requirements"][0]["name"] == "Cheddar"  # requirements sort by name
    assert svc.recipe_detail(db, "not-a-recipe", TODAY) is None


# ---------------------------------------------------- FEFO + atomic cooking

def test_cooking_consumes_oldest_lot_first(db):
    before = stock(db, "Spinach")
    assert before == 230
    rows = db.execute(
        "SELECT l.quantity, l.expires_on FROM stock_lots l JOIN ingredients i ON i.id=l.ingredient_id WHERE i.name='Spinach' ORDER BY l.expires_on"
    ).fetchall()
    assert [(r[0], r[1]) for r in rows] == [(80, "2026-12-29"), (150, "2027-01-01")]

    recipe = svc.cook_recipe(db, "tomato-spinach-frittata", TODAY)
    assert recipe["title"] == "Tomato & Spinach Frittata"

    # 80 g of the expiring lot is exhausted, then 20 g comes off the next lot.
    assert stock(db, "Spinach") == 130
    remaining = db.execute(
        "SELECT l.quantity, l.expires_on FROM stock_lots l JOIN ingredients i ON i.id=l.ingredient_id WHERE i.name='Spinach'"
    ).fetchall()
    assert len(remaining) == 1 and remaining[0]["quantity"] == 130
    assert remaining[0]["expires_on"] == "2027-01-01"

    expected = {"Eggs": 2, "Tomatoes": 180, "Cheddar": 120, "Olive oil": 485}
    for name, amount in expected.items():
        assert stock(db, name) == amount
    assert scalar(db, "SELECT COUNT(*) FROM stock_lots") == 26
    assert scalar(db, "SELECT COUNT(*) FROM cooked_meals") == 1
    assert scalar(db, "SELECT recipe_id FROM cooked_meals") == recipe["id"]

    after = svc.recipe_detail(db, "tomato-spinach-frittata", TODAY)
    assert after["ready"] is False
    assert after["coverage_pct"] == 88
    assert [(m["name"], m["shortfall"]) for m in after["missing"]] == [("Eggs", 2), ("Tomatoes", 20)]
    assert after["badge_class"] == "shop"  # two different items are now short
    overview = svc.recipes_overview(db, TODAY)
    assert sum(r["ready"] for r in overview) == 9
    # Lower tomato stock also makes two more tomato dishes incomplete.
    by_slug = {r["slug"]: r for r in overview}
    assert by_slug["tomato-lentil-dal"]["missing"][0]["name"] == "Tomatoes"
    assert by_slug["tomato-lentil-dal"]["missing"][0]["shortfall"] == 70
    assert by_slug["creamy-tomato-pasta"]["coverage_pct"] == 83


def test_cooking_exact_lot_removes_it_and_is_idempotent_until_short(db):
    # A made-up small recipe lets us exhaust lots exactly.
    cur = db.execute(
        "INSERT INTO recipes (slug,title,tagline,description,servings,minutes,difficulty) VALUES (?,?,?,?,?,?,?)",
        ("test-soup", "Test Soup", "For tests", "A test fixture.", 1, 5, "Easy"),
    )
    rid = cur.lastrowid
    garlic = db.execute("SELECT id FROM ingredients WHERE name='Garlic'").fetchone()[0]
    onion = db.execute("SELECT id FROM ingredients WHERE name='Onions'").fetchone()[0]
    db.execute("INSERT INTO recipe_ingredients VALUES (?,?,?)", (rid, garlic, 2))
    db.execute("INSERT INTO recipe_ingredients VALUES (?,?,?)", (rid, onion, 300))
    db.commit()
    before = scalar(db, "SELECT COUNT(*) FROM stock_lots")
    svc.cook_recipe(db, "test-soup", TODAY)
    assert stock(db, "Garlic") == 4
    assert stock(db, "Onions") == 0
    assert scalar(db, "SELECT COUNT(*) FROM stock_lots") == before - 1
    with pytest.raises(svc.InsufficientStock) as excinfo:
        svc.cook_recipe(db, "test-soup", TODAY)
    assert excinfo.value.name == "Onions" and excinfo.value.shortfall == 300
    assert stock(db, "Garlic") == 4
    assert stock(db, "Onions") == 0
    assert scalar(db, "SELECT COUNT(*) FROM cooked_meals") == 1


def test_insufficient_stock_changes_nothing(db):
    before_lots = db.execute("SELECT * FROM stock_lots ORDER BY id").fetchall()
    with pytest.raises(svc.InsufficientStock) as excinfo:
        svc.cook_recipe(db, "creamy-tomato-pasta", TODAY)
    assert (excinfo.value.name, excinfo.value.shortfall, excinfo.value.unit) == ("Pasta", 80, "g")
    assert "80 g of Pasta" in str(excinfo.value)
    assert db.execute("SELECT * FROM stock_lots ORDER BY id").fetchall() == before_lots
    assert scalar(db, "SELECT COUNT(*) FROM cooked_meals") == 0


def test_unknown_recipe_cannot_be_cooked(db):
    with pytest.raises(svc.ValidationError):
        svc.cook_recipe(db, "missing-recipe", TODAY)


# ------------------------------------------------------------- write validation

@pytest.mark.parametrize("quantity", ["0", "-5", "abc", "", "1.5", "1000001", None])
def test_add_stock_rejects_bad_quantities(db, quantity):
    with pytest.raises(svc.ValidationError):
        svc.add_stock(db, "Apples", "Produce", quantity, "g", (TODAY + timedelta(days=3)).isoformat(), TODAY)
    assert stock(db, "Apples") == 0


def test_add_stock_validation_is_specific(db):
    with pytest.raises(svc.ValidationError, match="Enter an ingredient"):
        svc.add_stock(db, "   ", "Produce", 2, "g", "2027-01-01", TODAY)
    with pytest.raises(svc.ValidationError, match="60 characters"):
        svc.add_stock(db, "x" * 61, "Produce", 2, "g", "2027-01-01", TODAY)
    with pytest.raises(svc.ValidationError, match="valid food category"):
        svc.add_stock(db, "Apples", "Snacks", 2, "g", "2027-01-01", TODAY)
    with pytest.raises(svc.ValidationError, match="valid unit"):
        svc.add_stock(db, "Apples", "Produce", 2, "cups", "2027-01-01", TODAY)
    with pytest.raises(svc.ValidationError, match="past"):
        svc.add_stock(db, "Apples", "Produce", 2, "g", "2026-12-27", TODAY)
    with pytest.raises(svc.ValidationError, match="valid date"):
        svc.add_stock(db, "Apples", "Produce", 2, "g", "tomorrow", TODAY)
    with pytest.raises(svc.ValidationError, match="valid date"):
        svc.add_stock(db, "Apples", "Produce", 2, "g", None, TODAY)
    # Existing ingredients keep their canonical unit.
    with pytest.raises(svc.ValidationError, match="tracked in pcs"):
        svc.add_stock(db, "eggs", "Protein", 2, "g", "2027-01-01", TODAY)
    assert stock(db, "Apples") == 0


def test_add_stock_new_and_existing_ingredients(db):
    ingredient_count = scalar(db, "SELECT COUNT(*) FROM ingredients")
    svc.add_stock(db, "  Cottage   cheese ", "Dairy", "250", "g", "2027-01-05", TODAY)
    assert scalar(db, "SELECT COUNT(*) FROM ingredients") == ingredient_count + 1
    assert stock(db, "Cottage cheese") == 250
    # Different case + spacing resolves to the same NOCASE ingredient, new lot.
    svc.add_stock(db, "cottage cheese", "Dairy", "100", "g", "2027-01-03", TODAY)
    assert scalar(db, "SELECT COUNT(*) FROM ingredients") == ingredient_count + 1
    assert stock(db, "Cottage cheese") == 350
    lots = db.execute("""SELECT l.quantity, l.expires_on, l.added_on FROM stock_lots l
                        JOIN ingredients i ON i.id=l.ingredient_id WHERE i.name='Cottage cheese' ORDER BY l.expires_on""").fetchall()
    assert [tuple(r) for r in lots] == [
        (100, "2027-01-03", "2026-12-28"),
        (250, "2027-01-05", "2026-12-28"),
    ]


# ----------------------------------------------------------- shopping list

def test_shortfall_only_is_added_and_repeated_adds_accumulate(db):
    assert svc.add_shortfalls_to_shopping(db, "tomato-spinach-frittata", TODAY) == 0
    assert svc.shopping_list(db) == []

    assert svc.add_shortfalls_to_shopping(db, "creamy-tomato-pasta", TODAY) == 1
    items = svc.shopping_list(db)
    assert len(items) == 1
    assert (items[0]["name"], items[0]["quantity"], items[0]["unit"], items[0]["checked"]) == ("Pasta", 80, "g", 0)

    # Tick it off, then ask for the recipe again: the need has not changed.
    db.execute("UPDATE shopping_items SET checked = 1"); db.commit()
    assert svc.add_shortfalls_to_shopping(db, "creamy-tomato-pasta", TODAY) == 1
    items = svc.shopping_list(db)
    assert len(items) == 1 and items[0]["quantity"] == 160 and items[0]["checked"] == 0

    # Mushrooms for the skillet join the same list, only 100 g (not the 200 g needed).
    assert svc.add_shortfalls_to_shopping(db, "mushroom-spinach-rice-skillet", TODAY) == 1
    by_name = {item["name"]: item for item in svc.shopping_list(db)}
    assert set(by_name) == {"Pasta", "Mushrooms"}
    assert (by_name["Mushrooms"]["quantity"], by_name["Mushrooms"]["checked"]) == (100, 0)
    assert by_name["Pasta"]["quantity"] == 160


def test_unknown_recipe_shortfall_is_rejected(db):
    with pytest.raises(svc.ValidationError):
        svc.add_shortfalls_to_shopping(db, "not-real", TODAY)


def test_manual_shopping_items_merge_case_insensitively(db):
    id1 = svc.add_shopping_item(db, "Coffee", "Pantry", 250, "g")
    id2 = svc.add_shopping_item(db, " coffee ", "Pantry", "100", "g")
    assert id1 == id2
    items = svc.shopping_list(db)
    assert len(items) == 1 and items[0]["quantity"] == 350
    # Same ingredient through a recipe shortfall also merges.
    svc.add_shortfalls_to_shopping(db, "creamy-tomato-pasta", TODAY)
    assert {i["name"]: i["quantity"] for i in svc.shopping_list(db)} == {"Coffee": 350, "Pasta": 80}
    with pytest.raises(svc.ValidationError, match="tracked in pcs"):
        svc.add_shopping_item(db, "Eggs", "Protein", 2, "g")
    with pytest.raises(svc.ValidationError, match="greater than zero"):
        svc.add_shopping_item(db, "Tea", "Pantry", 0, "g")
    with pytest.raises(svc.ValidationError):
        svc.add_shopping_item(db, "Tea", "Drinks", 4, "g")


def _item(db, name):
    return next(i for i in svc.shopping_list(db) if i["name"] == name)


def test_receive_checked_requires_a_ticked_item(db):
    with pytest.raises(svc.ValidationError, match="Tick at least one"):
        svc.receive_checked(db, {}, TODAY)


def test_receive_checked_validates_every_date_before_writing(db):
    svc.add_shortfalls_to_shopping(db, "creamy-tomato-pasta", TODAY)
    svc.add_shortfalls_to_shopping(db, "mushroom-spinach-rice-skillet", TODAY)
    db.execute("UPDATE shopping_items SET checked = 1"); db.commit()
    pasta, mushrooms = _item(db, "Pasta"), _item(db, "Mushrooms")
    before_lots = scalar(db, "SELECT COUNT(*) FROM stock_lots")
    before_max_id = scalar(db, "SELECT MAX(id) FROM stock_lots")
    before_pasta, before_mushrooms = stock(db, "Pasta"), stock(db, "Mushrooms")

    # First item is valid, second is missing: nothing may be written.
    with pytest.raises(svc.ValidationError, match="Choose an expiry date for Mushrooms"):
        svc.receive_checked(db, {str(pasta["id"]): (TODAY + timedelta(days=20)).isoformat()}, TODAY)
    assert scalar(db, "SELECT COUNT(*) FROM stock_lots") == before_lots
    assert len(svc.shopping_list(db)) == 2
    assert stock(db, "Pasta") == before_pasta

    # Both dates supplied, but one is in the past: still nothing written.
    with pytest.raises(svc.ValidationError, match="past"):
        svc.receive_checked(db, {
            str(pasta["id"]): (TODAY + timedelta(days=20)).isoformat(),
            str(mushrooms["id"]): (TODAY - timedelta(days=1)).isoformat(),
        }, TODAY)
    assert scalar(db, "SELECT COUNT(*) FROM stock_lots") == before_lots
    assert len(svc.shopping_list(db)) == 2

    # Correct both dates: both purchases enter stock as distinct new lots.
    count = svc.receive_checked(db, {
        str(pasta["id"]): (TODAY + timedelta(days=20)).isoformat(),
        str(mushrooms["id"]): (TODAY + timedelta(days=3)).isoformat(),
    }, TODAY)
    assert count == 2
    assert scalar(db, "SELECT COUNT(*) FROM shopping_items") == 0
    assert scalar(db, "SELECT COUNT(*) FROM stock_lots") == before_lots + 2
    assert stock(db, "Pasta") == 180 and stock(db, "Mushrooms") == 200
    added = db.execute(
        """SELECT i.name, l.quantity, l.expires_on, l.added_on FROM stock_lots l
           JOIN ingredients i ON i.id=l.ingredient_id
           WHERE l.id > ? ORDER BY i.name""",
        (before_max_id,),
    ).fetchall()
    assert [tuple(r) for r in added] == [
        ("Mushrooms", 100, "2026-12-31", "2026-12-28"),
        ("Pasta", 80, "2027-01-17", "2026-12-28"),
    ]


def test_unchecked_items_stay_behind_when_receiving(db):
    svc.add_shortfalls_to_shopping(db, "creamy-tomato-pasta", TODAY)
    svc.add_shortfalls_to_shopping(db, "mushroom-spinach-rice-skillet", TODAY)
    pasta = _item(db, "Pasta")
    db.execute("UPDATE shopping_items SET checked = 1 WHERE id = ?", (pasta["id"],)); db.commit()
    count = svc.receive_checked(db, {str(pasta["id"]): (TODAY + timedelta(days=5)).isoformat()}, TODAY)
    assert count == 1
    assert [i["name"] for i in svc.shopping_list(db)] == ["Mushrooms"]
    assert stock(db, "Mushrooms") == 100


def test_buying_the_shortfall_unlocks_the_recipe(db):
    svc.add_shortfalls_to_shopping(db, "creamy-tomato-pasta", TODAY)
    pasta = _item(db, "Pasta")
    db.execute("UPDATE shopping_items SET checked = 1 WHERE id = ?", (pasta["id"],)); db.commit()
    svc.receive_checked(db, {str(pasta["id"]): (TODAY + timedelta(days=30)).isoformat()}, TODAY)

    recipe = svc.recipe_detail(db, "creamy-tomato-pasta", TODAY)
    assert recipe["ready"] is True and recipe["coverage_pct"] == 100
    assert svc.shopping_list(db) == []
    svc.cook_recipe(db, "creamy-tomato-pasta", TODAY)
    # The pantry had 100 g, we bought exactly 80 g, and the recipe used 180 g.
    assert stock(db, "Pasta") == 0
    assert scalar(db, "SELECT COUNT(*) FROM cooked_meals") == 1


def test_receiving_mushrooms_unlocks_skillet(db):
    svc.add_shortfalls_to_shopping(db, "mushroom-spinach-rice-skillet", TODAY)
    item = _item(db, "Mushrooms")
    db.execute("UPDATE shopping_items SET checked = 1 WHERE id = ?", (item["id"],)); db.commit()
    svc.receive_checked(db, {str(item["id"]): (TODAY + timedelta(days=2)).isoformat()}, TODAY)
    assert svc.recipe_detail(db, "mushroom-spinach-rice-skillet", TODAY)["ready"] is True
    # The new mushrooms are the earliest-expiring mushrooms and would be consumed first.
    svc.cook_recipe(db, "mushroom-spinach-rice-skillet", TODAY)
    assert stock(db, "Mushrooms") == 0


# --------------------------------------------------------------- meal plan

def test_seed_plan_is_upcoming_and_labelled(db):
    plan = svc.upcoming_plan(db, TODAY)
    assert [e["slug"] for e in plan] == ["mushroom-spinach-rice-skillet", "creamy-tomato-pasta"]
    assert [e["day_label"] for e in plan] == ["Tomorrow", "Wednesday"]
    assert [e["date_label"] for e in plan] == ["Dec 29", "Dec 30"]
    assert all(e["from_plan"] for e in plan)
    assert len(svc.upcoming_plan(db, TODAY, limit=1)) == 1


def test_add_to_plan_deduplicates_and_labels_today(db):
    before = scalar(db, "SELECT COUNT(*) FROM meal_plan")
    assert svc.add_to_plan(db, "tomato-spinach-frittata", TODAY.isoformat(), TODAY) == "Tomato & Spinach Frittata"
    assert scalar(db, "SELECT COUNT(*) FROM meal_plan") == before + 1
    assert svc.add_to_plan(db, "tomato-spinach-frittata", TODAY.isoformat(), TODAY) is None
    assert scalar(db, "SELECT COUNT(*) FROM meal_plan") == before + 1
    plan = svc.upcoming_plan(db, TODAY)
    assert (plan[0]["title"], plan[0]["day_label"], plan[0]["date_label"]) == ("Tomato & Spinach Frittata", "Today", "Dec 28")
    # Another day is a distinct plan entry.
    assert svc.add_to_plan(db, "tomato-spinach-frittata", (TODAY + timedelta(days=2)).isoformat(), TODAY)
    assert scalar(db, "SELECT COUNT(*) FROM meal_plan") == before + 2


def test_plan_does_not_touch_stock(db):
    before = db.execute("SELECT * FROM stock_lots ORDER BY id").fetchall()
    svc.add_to_plan(db, "tomato-spinach-frittata", TODAY.isoformat(), TODAY)
    assert db.execute("SELECT * FROM stock_lots ORDER BY id").fetchall() == before


def test_plan_validation_and_boundaries(db):
    with pytest.raises(svc.ValidationError, match="could not be found"):
        svc.add_to_plan(db, "no-such-recipe", TODAY.isoformat(), TODAY)
    with pytest.raises(svc.ValidationError, match="past"):
        svc.add_to_plan(db, "tomato-spinach-frittata", (TODAY - timedelta(days=1)).isoformat(), TODAY)
    with pytest.raises(svc.ValidationError, match="60 days"):
        svc.add_to_plan(db, "tomato-spinach-frittata", (TODAY + timedelta(days=61)).isoformat(), TODAY)
    with pytest.raises(svc.ValidationError, match="valid date"):
        svc.add_to_plan(db, "tomato-spinach-frittata", "next week", TODAY)
    assert svc.add_to_plan(db, "tomato-spinach-frittata", (TODAY + timedelta(days=60)).isoformat(), TODAY)
    # A past entry stored previously is no longer "upcoming".
    db.execute("INSERT INTO meal_plan (planned_for, recipe_id) SELECT ?, id FROM recipes WHERE slug='garden-fried-rice'", ((TODAY - timedelta(days=3)).isoformat(),)); db.commit()
    assert all(e["planned_for"] >= TODAY.isoformat() for e in svc.upcoming_plan(db, TODAY))
