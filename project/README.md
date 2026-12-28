# PantryPilot

#### Video Demo: https://youtu.be/u-yxHJ5llfY

#### Description:

PantryPilot is a pantry-first meal planner for people who open the fridge, see plenty of food, and still have no idea what to cook. Most recipe apps begin with a craving, then hand you a shopping list. PantryPilot reverses that order: it starts with the ingredients already on your shelf, notices which lots expire first, and recommends meals that use what you own before suggesting anything new. The project is my original submission for CS50x 2026.

The idea came from a familiar kitchen problem: spinach forgotten behind the milk, a second jar of pasta bought while the first one sat in the cupboard, and a recipe that asks for one hundred grams when you already have one hundred and fifty. Throwing food away is wasteful; buying duplicates is expensive. PantryPilot is designed to make the best next meal visible from the inventory a household already has.

## What the application does

The dashboard is the front door. It summarises stock lots on hand, lots to use soon, recipes ready now, and planned meals. It promotes a best match, surfaces other strong candidates as compact cards, and lists the nearest use-by dates so the cook can see what needs rescuing at a glance.

The pantry page is a lot-based inventory rather than a simple list of amounts. Each purchase becomes its own row with an ingredient, category, quantity, unit, and expiry date. Two cartons of milk bought on different days are therefore two lots, not one merged number. Lots are always ordered oldest first, with labels such as “Use today”, “Tomorrow”, “2 days left”, and “Fresh”. A search box filters the rendered table instantly. The quick-add form remembers an ingredient’s usual category and unit, suggests names through a datalist, and validates every entry on the server as well. Individual lots can be deleted after confirmation.

The cookbook contains thirteen original recipes, written for this project and stored in the database. Each recipe has a title, short description, servings, preparation time, difficulty, an illustrated placeholder tile, an ingredient list, and step-by-step instructions. Every dish is scored against the actual pantry. A recipe is “Ready to cook” when every requirement is covered. A ready recipe becomes a “Rescue pick” when it can use at least one ingredient with stock expiring within three days. If exactly one ingredient is short it is “Almost there”; otherwise it is “Needs a shop”. Partial matches still show how close they are. The cookbook’s All, Ready now, Rescue picks, and Almost there filters update the cards immediately, with a friendly empty state if needed.

A recipe’s detail page turns the score into action. A match ring shows coverage, the checklist marks each ingredient ready or short, urgent ingredients carry a “Soon” badge, and shortfalls are written in plain language. When the dish is ready, one button cooks it; otherwise the button adds only the missing amounts to the shopping list. The page also shows quantities and full steps. After cooking, it immediately recalculates the match and may expose new shortfalls, because the pantry has changed.

The shopping list is intentionally narrow: the recipe flow adds exactly the difference between what a dish needs and what is already in stock. Suppose Pantry Tomato Pasta needs 180 g of pasta and the pantry holds 100 g. “Add missing items to my list” adds only 80 g. At the shop, ticking an item reveals its best-before date. Bringing checked items home validates every date first, creates one new stock lot per item, and removes those rows in a single transaction. The page also accepts manual items, toggles, and deletion, using the same catalog and validation rules.

The meal plan is deliberately separate from inventory. Upcoming meals can be scheduled for today or up to sixty days ahead; duplicate plans for the same date and recipe are ignored. Planning never subtracts stock. Inventory changes only when a meal is actually cooked, which keeps a plan an intention rather than a promise that food has already been consumed.

## Design decisions and the rules behind them

The central design choice is to separate business rules from HTTP. `services.py` contains the decisions; `app.py` only handles requests, form parsing, flash messages, redirects, and transactions. That separation makes the behaviour understandable and directly testable without a browser.

Inventory uses first-expired, first-out consumption, often shortened to FEFO. When a recipe is cooked, PantryPilot reads the lots for each ingredient ordered by expiry date and then by id. It takes as much as possible from the oldest lot, deletes a lot that reaches zero, and reduces a partially used lot. A fresh demonstration kitchen includes 80 g of spinach expiring tomorrow and 150 g expiring in four days. Cooking Tomato & Spinach Frittata requires 100 g of spinach. The urgent 80 g lot is consumed completely and only 20 g is taken from the fresher lot, leaving one lot of 130 g.

Cooking is atomic. The service first sums all available stock and checks every ingredient. If even one is short, it raises an error before touching a single lot. The route wraps the write in a transaction, so an unexpected failure rolls everything back. On success the stock deductions and the new `cooked_meals` history row commit together. There is no half-cooked state in which some ingredients were deducted and others were not.

Shopping arithmetic is equally strict. For each requirement, the shortfall is `max(need - have, 0)`. Only requirements with a positive shortfall enter the basket. If the same missing ingredient is requested again, an UPSERT adds the quantities and resets the checked flag. Receiving is all-or-nothing: every checked row must have a non-empty, valid, non-past expiry date before the first stock lot is inserted or the first basket row is deleted. An invalid second date therefore leaves the first item untouched as well.

The coverage score is an average of per-ingredient coverage, where each requirement contributes `min(have, need) / need`, rounded to a percentage. This means three of four ingredients fully covered scores 75%, while having half of one ingredient in a two-ingredient recipe scores 25%. Readiness is stricter than a high percentage: every requirement must be fully covered to earn a ready badge. Ready recipes are ranked first, then those rescuing more urgent ingredient types, then quicker recipes. Partial matches are ranked by fewer missing ingredients, higher coverage, and usefulness of soon-expiring stock. The seed data starts with 25 ingredients, 27 lots, 13 recipes, four urgent lots, and 11 ready recipes, so every part of the interface has something real to show. Cooking the frittata changes both spinach and tomato stock; the frittata falls to an 88% match and two other tomato dishes also lose their full match. Those cascading effects are computed live rather than hard-coded.

Input validation is deliberately complete. Ingredient names are whitespace-normalised and limited to 60 characters. Quantities are positive whole numbers up to 1,000,000, with a fixed compatible unit of grams, millilitres, or pieces per ingredient. Categories come from a controlled set. Existing ingredients keep their unit, expiry dates cannot be in the past, plan dates cannot be past or more than sixty days ahead, and every state-changing route handles the error branch with a readable flash message. The interface is responsive and uses semantic forms, labels, focus styles, and ARIA live regions where they help.

## Files and implementation

- `app.py` is the Flask application factory. It configures SQLite, opens a connection per request with `PRAGMA foreign_keys = ON`, registers the routes and a 404 page, and exposes `app` for `python app.py`. Routes are thin: reads call services, writes validate, commit or roll back, flash a result, and redirect so refreshing does not resubmit a form.
- `schema.sql` defines eight related tables: `ingredients`, `stock_lots`, `recipes`, `recipe_ingredients`, `recipe_steps`, `meal_plan`, `cooked_meals`, and `shopping_items`. Foreign keys, unique constraints, checks, and cascades express the important invariants at the database level as well as in Python.
- `services.py` holds validation, expiry labels, lot ordering, catalog lookup, recipe scoring, ranking, detail assembly, FEFO cooking, shortfall arithmetic, shopping receipt, and meal planning. Explicit validation helpers and custom errors keep failure cases readable.
- `seed_data.py` creates the schema and a coherent demonstration kitchen with original recipes, ingredients, steps, lots, and sample plans. Its `reset_database()` helper is also used by the tests with a fixed date, making expiry assertions deterministic. Dates in the demo are generated relative to the day it is seeded, so labels such as “Tomorrow” are genuinely accurate when the project is run.
- `templates/` contains the Jinja layout and pages for dashboard, pantry, cookbook, recipe detail, meal plan, shopping, and 404. `static/styles.css` is a custom warm editorial design in forest green, cream, and gold, using Fraunces and DM Sans. `static/app.js` adds dependency-free progressive enhancements: flash dismissal, confirmation before destructive actions, instant pantry search with an accurate count, cookbook filters, and catalog autofill hints. The app remains server-rendered without a frontend framework.
- `tests/test_services.py` and `tests/test_routes.py` contain 62 automated tests. Service tests cover seed consistency, expiry boundaries, input validation, matching and ranking, FEFO consumption across several lots, exact depletion, insufficient-stock no-op behaviour, shortfall addition, upserts, all-or-nothing receipt validation, and planning limits. Route tests exercise every page, successful POST flows, validation failures, empty-database rendering, and a full shortfall-to-shopping-to-receipt-to-cooking journey.
- `requirements.txt` pins Flask 3.1.2. SQLite is part of Python’s standard library. The project needs no API keys, external services, or Node build step.

## How to run it

From this `project` directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python seed_data.py
python app.py
```

Then open <http://127.0.0.1:5000>. Running `python seed_data.py` again resets the kitchen to the original demonstration state. To run the tests, install pytest in the same environment and invoke it without needing to start a server:

```bash
pip install pytest
python -m pytest -q
```

The suite reports `62 passed`. I also exercised the interface in a real browser at 1920×1080: live pantry search, catalog autofill, cookbook filters, cooking the frittata, adding the pasta shortfall, ticking and dating the basket, receiving it into stock, and cooking the pasta afterwards.

## AI assistance disclosure

PantryPilot was built by an AI coding assistant acting on my behalf and at my authorization. It helped choose and refine the product direction, write the application, stylesheet, copy, seed recipes, narration, and tests, and operate the tools used to verify and submit the work. The recipes, product concept, interface, code, video footage, and synthesized narration were created specifically for this project; no other student’s project or third-party application code was copied. The submitted work is presented as my CS50x 2026 final project.
