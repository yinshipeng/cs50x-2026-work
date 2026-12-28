"""PantryPilot: a pantry-first meal planner built with Flask and SQLite.

Run locally:  python app.py   then open http://127.0.0.1:5000
"""

from __future__ import annotations

import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from flask import Flask, abort, flash, g, redirect, render_template, request, url_for

import services as svc

ROOT = Path(__file__).resolve().parent


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("PANTRYPILOT_SECRET", "pantrypilot-local-kitchen-key"),
        DATABASE=os.environ.get("PANTRYPILOT_DB", str(ROOT / "pantrypilot.db")),
    )
    if test_config:
        app.config.update(test_config)

    def get_db() -> sqlite3.Connection:
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
        return g.db

    @app.teardown_appcontext
    def close_db(_error=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def init_db():
        db = get_db()
        db.executescript((ROOT / "schema.sql").read_text())
        db.commit()

    with app.app_context():
        init_db()

    app.jinja_env.filters["qty"] = svc.format_quantity

    @app.context_processor
    def inject_navigation():
        db = get_db()
        today = date.today()
        cutoff = (today + timedelta(days=svc.SOON_DAYS)).isoformat()
        return {
            "today_iso": today.isoformat(),
            "default_expiry": (today + timedelta(days=7)).isoformat(),
            "nav_shopping": db.execute("SELECT COUNT(*) FROM shopping_items WHERE checked = 0").fetchone()[0],
            "nav_urgent": db.execute(
                "SELECT COUNT(*) FROM stock_lots WHERE expires_on <= ?", (cutoff,)
            ).fetchone()[0],
        }

    # ---------------------------------------------------------------- home
    @app.get("/")
    def dashboard():
        db = get_db()
        today = date.today()
        lots = svc.pantry_lots(db, today)
        recipes = svc.recipes_overview(db, today)
        plan = svc.upcoming_plan(db, today, limit=3)
        urgent = [lot for lot in lots if lot["use_soon"]]
        cooked = db.execute("SELECT COUNT(*) FROM cooked_meals").fetchone()[0]
        stats = {
            "lots": len(lots),
            "ingredients": len({lot["ingredient_id"] for lot in lots}),
            "urgent": len(urgent),
            "ready": sum(1 for r in recipes if r["ready"]),
            "planned": len(svc.upcoming_plan(db, today)),
            "cooked": cooked,
        }
        return render_template(
            "dashboard.html",
            lots=lots, urgent=urgent[:4], recipes=recipes, picks=recipes[:3],
            plan=plan, stats=stats, featured=recipes[0] if recipes else None,
        )

    # -------------------------------------------------------------- pantry
    @app.get("/pantry")
    def pantry():
        db = get_db()
        return render_template(
            "pantry.html", lots=svc.pantry_lots(db), catalog=svc.ingredient_catalog(db)
        )

    @app.post("/pantry/add")
    def pantry_add():
        db = get_db()
        try:
            with db:
                svc.add_stock(
                    db,
                    request.form.get("name", ""),
                    request.form.get("category", ""),
                    request.form.get("quantity", ""),
                    request.form.get("unit", ""),
                    request.form.get("expires_on"),
                )
            flash("Added to your pantry.", "success")
        except svc.ValidationError as exc:
            flash(str(exc), "error")
        return redirect(url_for("pantry"))

    @app.post("/pantry/<int:lot_id>/delete")
    def pantry_delete(lot_id: int):
        db = get_db()
        with db:
            cur = db.execute("DELETE FROM stock_lots WHERE id = ?", (lot_id,))
        flash("Lot removed from the pantry." if cur.rowcount else "That lot was already gone.", "info")
        return redirect(url_for("pantry"))

    # ------------------------------------------------------------- recipes
    @app.get("/recipes")
    def recipes():
        db = get_db()
        return render_template("recipes.html", recipes=svc.recipes_overview(db))

    @app.get("/recipes/<slug>")
    def recipe_detail(slug: str):
        recipe = svc.recipe_detail(get_db(), slug)
        if recipe is None:
            abort(404)
        return render_template("recipe_detail.html", recipe=recipe)

    @app.post("/recipes/<slug>/cook")
    def recipe_cook(slug: str):
        db = get_db()
        try:
            with db:
                recipe = svc.cook_recipe(db, slug)
            flash(f"{recipe['title']} cooked! Your pantry has been updated.", "success")
        except svc.InsufficientStock as exc:
            flash(str(exc), "error")
        except svc.ValidationError as exc:
            flash(str(exc), "error")
        return redirect(url_for("recipe_detail", slug=slug))

    @app.post("/recipes/<slug>/shop")
    def recipe_shop(slug: str):
        db = get_db()
        try:
            with db:
                count = svc.add_shortfalls_to_shopping(db, slug)
            if count:
                flash(f"Added {count} missing ingredient{'s' if count != 1 else ''} to your shopping list.", "success")
            else:
                flash("You already have everything for this recipe. Fire up the pan!", "info")
            return redirect(url_for("shopping"))
        except svc.ValidationError as exc:
            flash(str(exc), "error")
            return redirect(url_for("recipes"))

    # ---------------------------------------------------------------- plan
    @app.get("/plan")
    def plan():
        db = get_db()
        overview = svc.recipes_overview(db)
        by_slug = {recipe["slug"]: recipe for recipe in overview}
        entries = svc.upcoming_plan(db)
        for entry in entries:
            entry["recipe"] = by_slug[entry["slug"]]
        recipes = sorted(overview, key=lambda r: r["title"])
        return render_template(
            "plan.html", plan=entries, recipes=recipes,
            default_plan_date=(date.today() + timedelta(days=1)).isoformat(),
            max_plan_date=(date.today() + timedelta(days=60)).isoformat(),
        )

    @app.post("/plan/add")
    def plan_add():
        db = get_db()
        try:
            with db:
                title = svc.add_to_plan(db, request.form.get("slug", ""), request.form.get("planned_for"))
            flash(f"Planned {title}." if title else "That meal is already on your plan.", "success" if title else "info")
        except svc.ValidationError as exc:
            flash(str(exc), "error")
        return redirect(url_for("plan"))

    @app.post("/plan/<int:entry_id>/delete")
    def plan_delete(entry_id: int):
        db = get_db()
        with db:
            db.execute("DELETE FROM meal_plan WHERE id = ?", (entry_id,))
        flash("Removed from your meal plan.", "info")
        return redirect(url_for("plan"))

    # ------------------------------------------------------- shopping list
    @app.get("/shopping")
    def shopping():
        db = get_db()
        return render_template(
            "shopping.html", items=svc.shopping_list(db), catalog=svc.ingredient_catalog(db)
        )

    @app.post("/shopping/add")
    def shopping_add():
        db = get_db()
        try:
            with db:
                svc.add_shopping_item(
                    db,
                    request.form.get("name", ""),
                    request.form.get("category", ""),
                    request.form.get("quantity", ""),
                    request.form.get("unit", ""),
                )
            flash("Added to your shopping list.", "success")
        except svc.ValidationError as exc:
            flash(str(exc), "error")
        return redirect(url_for("shopping"))

    @app.post("/shopping/<int:item_id>/toggle")
    def shopping_toggle(item_id: int):
        db = get_db()
        with db:
            cur = db.execute("UPDATE shopping_items SET checked = 1 - checked WHERE id = ?", (item_id,))
        if not cur.rowcount:
            abort(404)
        return redirect(url_for("shopping"))

    @app.post("/shopping/<int:item_id>/delete")
    def shopping_delete(item_id: int):
        db = get_db()
        with db:
            db.execute("DELETE FROM shopping_items WHERE id = ?", (item_id,))
        flash("Item removed from the list.", "info")
        return redirect(url_for("shopping"))

    @app.post("/shopping/receive")
    def shopping_receive():
        db = get_db()
        expiry_dates = {
            key.removeprefix("expires_"): value
            for key, value in request.form.items() if key.startswith("expires_")
        }
        try:
            with db:
                count = svc.receive_checked(db, expiry_dates)
            flash(f"{count} purchase{'s' if count != 1 else ''} moved into your pantry.", "success")
        except svc.ValidationError as exc:
            flash(str(exc), "error")
        return redirect(url_for("shopping"))

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("404.html"), 404

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
