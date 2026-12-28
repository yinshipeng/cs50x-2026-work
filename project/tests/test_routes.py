"""HTTP-level tests for every PantryPilot route and flash branch."""

from datetime import date, timedelta
from pathlib import Path

import seed_data


def fetch_one(app, sql, params=()):
    with app.app_context():
        db = seed_data.fresh_connection(Path(app.config["DATABASE"]))
        try:
            return db.execute(sql, params).fetchone()
        finally:
            db.close()


def execute(app, sql, params=()):
    with app.app_context():
        db = seed_data.fresh_connection(Path(app.config["DATABASE"]))
        try:
            db.execute(sql, params)
            db.commit()
        finally:
            db.close()


def messages(response):
    html = response.get_data(as_text=True)
    return html


def test_empty_database_pages_render(app, client):
    # Fresh installations have the schema but no demo rows.
    path = Path(app.config["DATABASE"])
    with app.app_context():
        db = seed_data.fresh_connection(path)
        for table in ("shopping_items", "cooked_meals", "meal_plan", "stock_lots"):
            db.execute(f"DELETE FROM {table}")
        db.commit(); db.close()
    for path, title in [("/", "What are we cooking?"), ("/pantry", "Your pantry, in order."),
                        ("/recipes", "Recipes that meet your pantry."), ("/plan", "A gentler plan for the week."),
                        ("/shopping", "Buy only what you need.")]:
        response = client.get(path)
        assert response.status_code == 200
        assert title in messages(response)


def test_every_page_renders_with_seed_data(client):
    expectations = {
        "/": ["What are we cooking?", "Tomato &amp; Spinach Frittata", "Use it soon", "27"],
        "/pantry": ["Your pantry, in order.", "Mushrooms", "Soy sauce", "Add a pantry lot"],
        "/recipes": ["Recipes that meet your pantry.", "Rescue pick", "Almost there", "Pantry Tomato Pasta"],
        "/recipes/tomato-spinach-frittata": ["Tomato &amp; Spinach Frittata", "Cook this", "Method", "Whisk the eggs"],
        "/recipes/creamy-tomato-pasta": ["Almost within reach.", "Add 1 missing item to my list", "Short 80 g", "Pasta"],
        "/plan": ["A gentler plan for the week.", "Upcoming meals", "Mushroom &amp; Spinach Rice Skillet", "Plan a meal"],
        "/shopping": ["Buy only what you need.", "What’s missing?", "Add to your list"],
    }
    for path, needles in expectations.items():
        response = client.get(path)
        html = messages(response)
        assert response.status_code == 200, path
        assert "/static/styles.css" in html and "/static/app.js" in html
        for needle in needles:
            assert needle in html, (path, needle)


def test_unknown_page_and_unknown_recipe_are_404(client):
    assert client.get("/not-a-real-page").status_code == 404
    assert "We couldn’t find that page." in messages(client.get("/not-a-real-page"))
    assert client.get("/recipes/not-a-real-recipe").status_code == 404
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/app.js").status_code == 200


# ------------------------------------------------------------------ pantry

def test_pantry_add_valid_flashes_and_inserts(app, client):
    expiry = (date.today() + timedelta(days=6)).isoformat()
    response = client.post("/pantry/add", data={
        "name": "Apples", "category": "Produce", "quantity": "600", "unit": "g", "expires_on": expiry,
    }, follow_redirects=True)
    html = messages(response)
    assert response.status_code == 200 and "Added to your pantry." in html and "Apples" in html
    assert fetch_one(app, "SELECT SUM(l.quantity) FROM stock_lots l JOIN ingredients i ON i.id=l.ingredient_id WHERE i.name='Apples'")[0] == 600


def test_pantry_add_existing_creates_a_second_lot(app, client):
    expiry = (date.today() + timedelta(days=9)).isoformat()
    response = client.post("/pantry/add", data={
        "name": "eggs", "category": "Protein", "quantity": "12", "unit": "pcs", "expires_on": expiry,
    }, follow_redirects=True)
    assert "Added to your pantry." in messages(response)
    rows = [r[0] for r in []]
    with app.app_context():
        db = seed_data.fresh_connection(Path(app.config["DATABASE"]))
        lots = db.execute("SELECT quantity FROM stock_lots l JOIN ingredients i ON i.id=l.ingredient_id WHERE i.name='Eggs' ORDER BY quantity").fetchall()
        db.close()
    assert [r["quantity"] for r in lots] == [6, 12]


def test_pantry_add_invalid_flashes_error_and_rolls_back(app, client):
    response = client.post("/pantry/add", data={
        "name": "Apples", "category": "Produce", "quantity": "0", "unit": "g", "expires_on": (date.today() + timedelta(days=2)).isoformat(),
    }, follow_redirects=True)
    html = messages(response)
    assert "greater than zero" in html and "flash-error" in html
    assert fetch_one(app, "SELECT COUNT(*) FROM stock_lots WHERE ingredient_id=(SELECT id FROM ingredients WHERE name='Apples')")[0] == 0


def test_pantry_delete_lot_and_missing_lot(app, client):
    lot_id = fetch_one(app, "SELECT l.id FROM stock_lots l JOIN ingredients i ON i.id=l.ingredient_id WHERE i.name='Honey'")[0]
    response = client.post(f"/pantry/{lot_id}/delete", follow_redirects=True)
    assert "Lot removed from the pantry." in messages(response)
    assert fetch_one(app, "SELECT COUNT(*) FROM stock_lots WHERE id=?", (lot_id,))[0] == 0
    response = client.post(f"/pantry/{lot_id}/delete", follow_redirects=True)
    assert "That lot was already gone." in messages(response)


# ----------------------------------------------------------------- recipes

def test_cook_route_updates_stock_and_shows_new_match(app, client):
    response = client.post("/recipes/tomato-spinach-frittata/cook", follow_redirects=True)
    html = messages(response)
    assert response.status_code == 200
    assert "Tomato &amp; Spinach Frittata cooked! Your pantry has been updated." in html
    assert "88%" in html and "Short 2 pcs" in html and "Short 20 g" in html
    assert "Cook this" not in html
    assert fetch_one(app, "SELECT COUNT(*) FROM cooked_meals")[0] == 1
    assert fetch_one(app, "SELECT COUNT(*) FROM stock_lots")[0] == 26


def test_cook_route_insufficient_stock_flashes_error(app, client):
    response = client.post("/recipes/creamy-tomato-pasta/cook", follow_redirects=True)
    html = messages(response)
    assert response.status_code == 200
    assert "You still need 80 g of Pasta." in html and "flash-error" in html
    assert fetch_one(app, "SELECT COUNT(*) FROM cooked_meals")[0] == 0
    assert fetch_one(app, "SELECT COUNT(*) FROM stock_lots")[0] == 27
    assert "Cook this" not in html  # still not ready


def test_cook_unknown_recipe_ends_on_404(client):
    response = client.post("/recipes/ghost/cook", follow_redirects=True)
    assert response.status_code == 404
    assert "That recipe could not be found." in messages(response)


def test_shop_route_adds_exact_shortfall_then_redirects_to_list(app, client):
    response = client.post("/recipes/creamy-tomato-pasta/shop", follow_redirects=True)
    html = messages(response)
    assert response.status_code == 200 and "Buy only what you need." in html
    assert "Added 1 missing ingredient to your shopping list." in html
    row = fetch_one(app, "SELECT s.quantity, i.name FROM shopping_items s JOIN ingredients i ON i.id=s.ingredient_id")
    assert (row["name"], row["quantity"]) == ("Pasta", 80)
    assert "80" in html and "Pasta" in html


def test_shop_route_for_ready_recipe_adds_nothing(app, client):
    response = client.post("/recipes/tomato-spinach-frittata/shop", follow_redirects=True)
    assert "You already have everything for this recipe. Fire up the pan!" in messages(response)
    assert fetch_one(app, "SELECT COUNT(*) FROM shopping_items")[0] == 0


def test_shop_route_unknown_recipe_flashes_and_returns_to_cookbook(client):
    response = client.post("/recipes/ghost/shop", follow_redirects=True)
    assert response.status_code == 200
    assert "That recipe could not be found." in messages(response)
    assert "Recipes that meet your pantry." in messages(response)


# -------------------------------------------------------------------- plan

def test_plan_add_duplicate_and_delete_routes(app, client):
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    response = client.post("/plan/add", data={"slug": "tomato-spinach-frittata", "planned_for": tomorrow}, follow_redirects=True)
    html = messages(response)
    assert "Planned Tomato &amp; Spinach Frittata." in html and "Tomato &amp; Spinach Frittata" in html
    entry_id = fetch_one(app, "SELECT p.id FROM meal_plan p JOIN recipes r ON r.id=p.recipe_id WHERE r.slug='tomato-spinach-frittata'")[0]
    response = client.post("/plan/add", data={"slug": "tomato-spinach-frittata", "planned_for": tomorrow}, follow_redirects=True)
    assert "That meal is already on your plan." in messages(response)
    assert fetch_one(app, "SELECT COUNT(*) FROM meal_plan")[0] == 3
    response = client.post(f"/plan/{entry_id}/delete", follow_redirects=True)
    assert "Removed from your meal plan." in messages(response)
    assert fetch_one(app, "SELECT COUNT(*) FROM meal_plan WHERE id=?", (entry_id,))[0] == 0


def test_plan_add_invalid_date_flashes_error(app, client):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    response = client.post("/plan/add", data={"slug": "tomato-spinach-frittata", "planned_for": yesterday}, follow_redirects=True)
    assert "Plan dates cannot be in the past." in messages(response)
    assert fetch_one(app, "SELECT COUNT(*) FROM meal_plan")[0] == 2


def test_plan_add_unknown_recipe_flashes_error(app, client):
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    response = client.post("/plan/add", data={"slug": "ghost", "planned_for": tomorrow}, follow_redirects=True)
    assert "That recipe could not be found." in messages(response)


# ---------------------------------------------------------------- shopping

def test_manual_shopping_add_valid_and_invalid(app, client):
    response = client.post("/shopping/add", data={"name": "Coffee", "category": "Pantry", "quantity": "250", "unit": "g"}, follow_redirects=True)
    html = messages(response)
    assert "Added to your shopping list." in html and "Coffee" in html
    row = fetch_one(app, "SELECT s.quantity, i.unit FROM shopping_items s JOIN ingredients i ON i.id=s.ingredient_id WHERE i.name='Coffee'")
    assert (row["quantity"], row["unit"]) == (250, "g")
    response = client.post("/shopping/add", data={"name": "Coffee", "category": "Pantry", "quantity": "-2", "unit": "g"}, follow_redirects=True)
    assert "greater than zero" in messages(response)
    assert fetch_one(app, "SELECT quantity FROM shopping_items")[0] == 250


def test_toggle_checked_and_show_expiry_input(app, client):
    client.post("/shopping/add", data={"name": "Coffee", "category": "Pantry", "quantity": "250", "unit": "g"})
    item_id = fetch_one(app, "SELECT id FROM shopping_items")[0]
    response = client.post(f"/shopping/{item_id}/toggle", follow_redirects=True)
    html = messages(response)
    assert "1 purchase" not in html and "in basket" in html and "is-checked" in html
    assert f'name="expires_{item_id}"' in html
    assert fetch_one(app, "SELECT checked FROM shopping_items WHERE id=?", (item_id,))[0] == 1
    response = client.post(f"/shopping/{item_id}/toggle", follow_redirects=True)
    assert "in basket" not in messages(response)
    assert fetch_one(app, "SELECT checked FROM shopping_items WHERE id=?", (item_id,))[0] == 0


def test_toggle_unknown_item_is_404(client):
    assert client.post("/shopping/999/toggle").status_code == 404


def test_shopping_delete_item_and_unknown_is_safe(app, client):
    client.post("/shopping/add", data={"name": "Coffee", "category": "Pantry", "quantity": "250", "unit": "g"})
    item_id = fetch_one(app, "SELECT id FROM shopping_items")[0]
    response = client.post(f"/shopping/{item_id}/delete", follow_redirects=True)
    assert "Item removed from the list." in messages(response)
    assert fetch_one(app, "SELECT COUNT(*) FROM shopping_items")[0] == 0
    response = client.post(f"/shopping/{item_id}/delete", follow_redirects=True)
    assert "Item removed from the list." in messages(response)


def test_receive_route_requires_checked_and_dates(app, client):
    # Nothing checked yet.
    response = client.post("/shopping/receive", data={}, follow_redirects=True)
    assert "Tick at least one item in your basket first." in messages(response)

    client.post("/shopping/add", data={"name": "Coffee", "category": "Pantry", "quantity": "250", "unit": "g"})
    item_id = fetch_one(app, "SELECT id FROM shopping_items")[0]
    client.post(f"/shopping/{item_id}/toggle")
    # Checked but without a date.
    response = client.post("/shopping/receive", data={}, follow_redirects=True)
    assert "Choose an expiry date for Coffee." in messages(response)
    assert fetch_one(app, "SELECT COUNT(*) FROM shopping_items")[0] == 1
    assert fetch_one(app, "SELECT COUNT(*) FROM stock_lots l JOIN ingredients i ON i.id=l.ingredient_id WHERE i.name='Coffee'")[0] == 0


def test_receive_route_moves_checked_items_into_pantry(app, client):
    expiry = (date.today() + timedelta(days=12)).isoformat()
    client.post("/shopping/add", data={"name": "Coffee", "category": "Pantry", "quantity": "250", "unit": "g"})
    item_id = fetch_one(app, "SELECT id FROM shopping_items")[0]
    client.post(f"/shopping/{item_id}/toggle")
    response = client.post("/shopping/receive", data={f"expires_{item_id}": expiry}, follow_redirects=True)
    html = messages(response)
    assert "1 purchase moved into your pantry." in html and "What’s missing?" in html
    assert fetch_one(app, "SELECT COUNT(*) FROM shopping_items")[0] == 0
    lot = fetch_one(app, "SELECT l.quantity, l.expires_on FROM stock_lots l JOIN ingredients i ON i.id=l.ingredient_id WHERE i.name='Coffee'")
    assert (lot["quantity"], lot["expires_on"]) == (250, expiry)


def test_full_route_journey_pasta_shortfall_to_cooked(app, client):
    client.post("/recipes/creamy-tomato-pasta/shop")
    item_id = fetch_one(app, "SELECT id FROM shopping_items")[0]
    toggle = client.post(f"/shopping/{item_id}/toggle", follow_redirects=True)
    assert toggle.status_code == 200
    expiry = (date.today() + timedelta(days=20)).isoformat()
    receive = client.post("/shopping/receive", data={f"expires_{item_id}": expiry}, follow_redirects=True)
    assert "1 purchase moved into your pantry." in messages(receive)
    detail = client.get("/recipes/creamy-tomato-pasta")
    assert "Cook this" in messages(detail) and "100%" in messages(detail)
    cooked = client.post("/recipes/creamy-tomato-pasta/cook", follow_redirects=True)
    assert "Pantry Tomato Pasta cooked! Your pantry has been updated." in messages(cooked)
    assert fetch_one(app, "SELECT COUNT(*) FROM cooked_meals")[0] == 1
    assert fetch_one(app, "SELECT COUNT(*) FROM stock_lots l JOIN ingredients i ON i.id=l.ingredient_id WHERE i.name='Pasta'")[0] == 0


def test_shopping_empty_state(client):
    html = messages(client.get("/shopping"))
    assert "Nothing to buy. Lovely." in html and "empty-pretty" in html
