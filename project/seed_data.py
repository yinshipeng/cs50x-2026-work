#!/usr/bin/env python3
"""Create a fresh PantryPilot database and load a realistic demo kitchen.

Run:  python seed_data.py            # refreshes ./pantrypilot.db
      PANTRYPILOT_DB=/tmp/x.db python seed_data.py
"""

from __future__ import annotations

import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("PANTRYPILOT_DB", ROOT / "pantrypilot.db"))

INGREDIENTS = [
    # name, category, canonical unit
    ("Eggs", "Protein", "pcs"),
    ("Milk", "Dairy", "ml"),
    ("Greek yogurt", "Dairy", "g"),
    ("Cheddar", "Dairy", "g"),
    ("Spinach", "Produce", "g"),
    ("Tomatoes", "Produce", "g"),
    ("Mushrooms", "Produce", "g"),
    ("Onions", "Produce", "g"),
    ("Garlic", "Produce", "pcs"),
    ("Carrots", "Produce", "g"),
    ("Potatoes", "Produce", "g"),
    ("Lemons", "Produce", "pcs"),
    ("Bananas", "Produce", "pcs"),
    ("Green peas", "Produce", "g"),
    ("Tofu", "Protein", "g"),
    ("Chickpeas", "Pantry", "g"),
    ("Red lentils", "Pantry", "g"),
    ("Rice", "Grains", "g"),
    ("Pasta", "Grains", "g"),
    ("Rolled oats", "Grains", "g"),
    ("Tortillas", "Grains", "pcs"),
    ("Peanut butter", "Pantry", "g"),
    ("Olive oil", "Pantry", "ml"),
    ("Soy sauce", "Pantry", "ml"),
    ("Honey", "Pantry", "ml"),
]

RECIPES = [
    {
        "slug": "tomato-spinach-frittata",
        "title": "Tomato & Spinach Frittata",
        "tagline": "A golden, oven-free skillet supper.",
        "description": "Eggs, sweet tomatoes, and a handful of spinach turn into a fluffy frittata that tastes like a slow Sunday morning, even on a Tuesday. The residual heat finishes the eggs gently, so no oven is needed.",
        "servings": 2,
        "minutes": 25,
        "difficulty": "Easy",
        "requirements": {"Eggs": 4, "Tomatoes": 200, "Spinach": 100, "Cheddar": 60, "Olive oil": 15},
        "steps": [
            "Whisk the eggs with a pinch of salt and pepper until completely smooth.",
            "Warm the olive oil in a small nonstick skillet over medium heat. Add the chopped tomatoes and cook for 5 minutes, until jammy.",
            "Fold in the spinach until just wilted, then pour in the eggs and scatter over the grated cheddar.",
            "Cook on low for 7–8 minutes, until the centre is nearly set. Rest off the heat for 3 minutes, then slice into wedges.",
        ],
    },
    {
        "slug": "creamy-tomato-pasta",
        "title": "Pantry Tomato Pasta",
        "tagline": "A glossy, creamy sauce from everyday staples.",
        "description": "No cream? No problem. The starch from the pasta water and a handful of grated cheddar turn ripe tomatoes into a silky sauce. It is comforting, quick, and almost entirely made from things already in the cupboard.",
        "servings": 2,
        "minutes": 25,
        "difficulty": "Easy",
        "requirements": {"Pasta": 180, "Tomatoes": 300, "Garlic": 2, "Olive oil": 15, "Cheddar": 50},
        "steps": [
            "Boil the pasta in well-salted water until just tender. Reserve a mug of pasta water before draining.",
            "Meanwhile, warm the olive oil in a wide pan over medium heat. Add the thinly sliced garlic and cook for 1 minute.",
            "Add the chopped tomatoes and a pinch of salt. Simmer for 8 minutes, crushing them with a spoon until saucy.",
            "Stir in the cheddar and a splash of pasta water until glossy. Toss through the pasta, adding more water as needed.",
        ],
    },
    {
        "slug": "lemon-chickpea-rice-bowl",
        "title": "Lemon Chickpea Rice Bowl",
        "tagline": "Bright, garlicky chickpeas over fluffy rice.",
        "description": "A lunch that comes entirely from shelf and fridge staples. Chickpeas bring the heartiness, lemon brings the sparkle, and wilted spinach folds in extra greens. It is just as good at room temperature the next day.",
        "servings": 2,
        "minutes": 20,
        "difficulty": "Easy",
        "requirements": {"Rice": 150, "Chickpeas": 240, "Lemons": 1, "Garlic": 2, "Spinach": 80, "Olive oil": 15},
        "steps": [
            "Cook the rice according to the packet instructions and fluff with a fork.",
            "Warm the olive oil in a skillet over medium heat. Add the minced garlic and the drained chickpeas and fry for 4 minutes.",
            "Tumble in the spinach with a tablespoon of water. Cover until wilted, about 2 minutes.",
            "Squeeze over the lemon, season generously, and spoon the chickpea mixture over the rice.",
        ],
    },
    {
        "slug": "golden-oat-pancakes",
        "title": "Golden Oat Pancakes",
        "tagline": "Banana-sweet pancakes made from the pantry.",
        "description": "Rolled oats become light, tender pancakes when blended with milk, egg, and ripe banana. There is no baking powder and no boxed mix, only ingredients you probably have right now. A drizzle of honey finishes them.",
        "servings": 2,
        "minutes": 20,
        "difficulty": "Easy",
        "requirements": {"Rolled oats": 120, "Milk": 200, "Eggs": 2, "Bananas": 1, "Honey": 20},
        "steps": [
            "Put the oats in a blender and blitz until they resemble coarse flour.",
            "Add the milk, eggs, and peeled banana. Blend until smooth, then rest the batter for 5 minutes.",
            "Warm a nonstick pan over medium heat and pour in small rounds of batter.",
            "Cook until bubbles appear and the edges look set, about 2 minutes. Flip and cook for another minute. Serve with honey.",
        ],
    },
    {
        "slug": "garden-fried-rice",
        "title": "Garden Fried Rice",
        "tagline": "A weeknight clear-out that never feels like leftovers.",
        "description": "Cooked rice, eggs, and a handful of colourful vegetables meet in one hot pan. This is the most practical use for a small amount of rice and vegetables in the crisper drawer. Precooked rice is ideal, or spread freshly cooked rice on a tray to cool quickly.",
        "servings": 2,
        "minutes": 25,
        "difficulty": "Easy",
        "requirements": {"Rice": 180, "Eggs": 2, "Carrots": 100, "Green peas": 100, "Onions": 80, "Soy sauce": 15, "Olive oil": 15},
        "steps": [
            "Cook the rice if needed and let it cool. Dice the onion and carrots.",
            "Heat half the oil in a wide pan. Soften the onion and carrot for 4 minutes, then add the peas for 2 minutes. Tip everything onto a plate.",
            "Add the remaining oil, pour in the beaten eggs, and scramble softly. Add the rice and toss over high heat until hot.",
            "Return the vegetables, sprinkle over the soy sauce, and toss for 1–2 minutes before serving.",
        ],
    },
    {
        "slug": "banana-peanut-butter-oats",
        "title": "Banana Peanut Butter Oats",
        "tagline": "A warm five-ingredient breakfast in ten minutes.",
        "description": "Creamy stovetop oats get natural sweetness from banana and a rich swirl of peanut butter. It is a filling breakfast built from long-lasting pantry staples and one very ripe banana.",
        "servings": 1,
        "minutes": 10,
        "difficulty": "Easy",
        "requirements": {"Rolled oats": 80, "Milk": 200, "Bananas": 1, "Peanut butter": 30, "Honey": 15},
        "steps": [
            "Combine the oats and milk in a small saucepan over medium heat.",
            "Simmer for 4–5 minutes, stirring often, until creamy and thickened.",
            "Mash in half the banana and stir in half the peanut butter.",
            "Top with the remaining banana slices, peanut butter, and a drizzle of honey.",
        ],
    },
    {
        "slug": "spinach-lentil-soup",
        "title": "Spinach Lentil Soup",
        "tagline": "A cosy pot of comfort with a bright green finish.",
        "description": "Red lentils melt into a velvety soup with almost no effort. Carrot and onion build the base, while a generous handful of spinach goes in at the end so it keeps its colour and flavour. Freeze leftovers in single portions.",
        "servings": 4,
        "minutes": 35,
        "difficulty": "Easy",
        "requirements": {"Red lentils": 150, "Spinach": 100, "Carrots": 100, "Onions": 80, "Garlic": 2, "Olive oil": 15},
        "steps": [
            "Rinse the lentils. Warm the olive oil in a pot and cook the chopped onion, carrot, and garlic for 6 minutes.",
            "Add the lentils and enough water or stock to cover by 3 centimetres. Bring to a boil.",
            "Lower the heat and simmer for 20 minutes, stirring now and then, until the lentils are soft. Add more water if needed.",
            "Stir in the spinach in handfuls until wilted. Season with salt, pepper, and a squeeze of lemon if you have one.",
        ],
    },
    {
        "slug": "crispy-potato-hash",
        "title": "Crispy Potato Hash",
        "tagline": "Golden potatoes, sweet onions, and eggs on top.",
        "description": "Diced potatoes cook in a single skillet until crisp outside and fluffy inside. Onions add sweetness, and two eggs make it a complete dinner. The secret is to resist stirring too often.",
        "servings": 2,
        "minutes": 35,
        "difficulty": "Medium",
        "requirements": {"Potatoes": 400, "Onions": 100, "Olive oil": 20, "Eggs": 2},
        "steps": [
            "Scrub and dice the potatoes into 1.5-centimetre cubes. Pat them very dry and season well.",
            "Warm the olive oil in a large skillet over medium heat. Add the potatoes in a single layer and cook for 18 minutes, turning every 4–5 minutes.",
            "Add the sliced onion and cook for 8 more minutes, until golden and crisp. Make two hollows in the hash.",
            "Crack an egg into each hollow. Cover and cook for 4–5 minutes, until the whites are set and the yolks are still soft.",
        ],
    },
    {
        "slug": "tomato-lentil-dal",
        "title": "Tomato Lentil Dal",
        "tagline": "A rich, gently spiced pot of red lentils and tomatoes.",
        "description": "Tomatoes and red lentils collapse into a thick, warming dal. The garlic and oil are sizzled separately and poured over the top for a fragrant finish, a simple trick that makes a humble pot taste special.",
        "servings": 4,
        "minutes": 35,
        "difficulty": "Easy",
        "requirements": {"Red lentils": 180, "Tomatoes": 250, "Onions": 100, "Garlic": 2, "Olive oil": 15},
        "steps": [
            "Rinse the lentils. Put them in a pot with the chopped tomatoes, onion, and 600 millilitres of water.",
            "Simmer for 22–25 minutes, stirring occasionally, until the lentils are completely soft. Add salt and your favourite curry powder or cumin if you have it.",
            "Thinly slice the garlic. Warm the olive oil in a tiny pan and gently fry the garlic until golden.",
            "Pour the sizzling garlic and oil over the dal, stir once, and serve with rice if you like.",
        ],
    },
    {
        "slug": "banana-yogurt-smoothie",
        "title": "Banana Yogurt Smoothie",
        "tagline": "Thick, tangy, and secretly oaty.",
        "description": "Greek yogurt gives this smoothie its creamy body and protein, while a spoonful of oats makes it satisfying enough for breakfast. It takes less than five minutes and uses fruit that is about to turn.",
        "servings": 2,
        "minutes": 5,
        "difficulty": "Easy",
        "requirements": {"Greek yogurt": 180, "Milk": 150, "Bananas": 1, "Rolled oats": 30, "Honey": 15},
        "steps": [
            "Peel the banana and break it into the blender with the yogurt, milk, oats, and honey.",
            "Blend for 45–60 seconds, until completely smooth and slightly frothy.",
            "Taste and add a little more milk if you prefer a thinner smoothie. Pour into two glasses and serve cold.",
        ],
    },
    {
        "slug": "cheddar-quesadillas",
        "title": "Cheddar Quesadillas",
        "tagline": "Crisp tortillas with a jammy tomato-onion filling.",
        "description": "Soft tortillas are filled with stretched cheddar and a quick sweet tomato and onion mixture. A dry skillet gives them golden, crisp edges without needing much oil. Cut into wedges and share.",
        "servings": 2,
        "minutes": 20,
        "difficulty": "Easy",
        "requirements": {"Tortillas": 3, "Cheddar": 100, "Tomatoes": 120, "Onions": 60, "Olive oil": 10},
        "steps": [
            "Warm the oil in a pan and cook the diced onion for 3 minutes. Add the diced tomatoes and cook for 5 minutes until reduced and jammy. Season and transfer to a bowl.",
            "Lay out the tortillas and divide the grated cheddar and tomato mixture over one half of each. Fold to enclose.",
            "Wipe the pan, place over medium heat, and toast each quesadilla for 3–4 minutes per side, until golden and melted at the edges.",
            "Rest for a minute, then slice each into two generous wedges.",
        ],
    },
    {
        "slug": "tofu-veggie-stir-fry",
        "title": "Tofu Veggie Stir-Fry",
        "tagline": "Golden tofu, sweet peas, and rice in one bowl.",
        "description": "Tofu gets crisp golden edges while carrots and peas bring colour and bite. A splash of soy sauce brings everything together. Cook the rice first, or use leftover rice from the fridge.",
        "servings": 2,
        "minutes": 30,
        "difficulty": "Easy",
        "requirements": {"Tofu": 200, "Rice": 150, "Carrots": 100, "Green peas": 100, "Garlic": 2, "Soy sauce": 15, "Olive oil": 15},
        "steps": [
            "Cook the rice according to the packet instructions. Press the tofu between paper towels and cut it into bite-size cubes.",
            "Warm half the oil in a wide nonstick pan over medium-high heat. Fry the tofu for 8 minutes, turning until golden on several sides. Remove to a plate.",
            "Add the remaining oil, sliced carrots, peas, and garlic. Stir-fry for 4–5 minutes, until bright and just tender.",
            "Return the tofu, pour in the soy sauce, and toss. Serve over the hot rice.",
        ],
    },
    {
        "slug": "mushroom-spinach-rice-skillet",
        "title": "Mushroom & Spinach Rice Skillet",
        "tagline": "A savoury one-pan rice with golden mushrooms.",
        "description": "Earthy mushrooms and garlic perfume every grain of rice in this hearty one-pan dinner. Spinach folded in at the end keeps the dish fresh and colourful. Use any mushrooms you have, from button to chestnut.",
        "servings": 2,
        "minutes": 35,
        "difficulty": "Medium",
        "requirements": {"Mushrooms": 200, "Rice": 160, "Spinach": 80, "Onions": 100, "Garlic": 2, "Olive oil": 15},
        "steps": [
            "Slice the mushrooms and onion. Warm the olive oil in a wide pot over medium-high heat and cook the mushrooms until golden, about 6 minutes.",
            "Add the onion and garlic and cook for 4 minutes. Stir in the rice and toast for 1 minute.",
            "Pour in 400 millilitres of water and season well. Bring to a simmer, cover, and cook on low for 16–18 minutes, until the rice is tender.",
            "Fold in the spinach, replace the lid for 2 minutes, then fluff with a fork and rest for 5 minutes before serving.",
        ],
    },
]

# Ingredient -> list of (quantity, days from today). Multiple lots show FEFO.
DEMO_STOCK = {
    "Spinach": [(80, 1), (150, 4)],
    "Tomatoes": [(380, 2)],
    "Tofu": [(200, 2)],
    "Mushrooms": [(100, 2)],
    "Milk": [(250, 4), (250, 7)],
    "Bananas": [(3, 4)],
    "Greek yogurt": [(250, 5)],
    "Tortillas": [(4, 5)],
    "Lemons": [(1, 8)],
    "Eggs": [(6, 8)],
    "Carrots": [(250, 10)],
    "Cheddar": [(180, 12)],
    "Potatoes": [(500, 14)],
    "Onions": [(300, 15)],
    "Garlic": [(6, 20)],
    "Green peas": [(250, 20)],
    "Pasta": [(100, 240)],
    "Rice": [(600, 240)],
    "Red lentils": [(400, 240)],
    "Peanut butter": [(250, 180)],
    "Rolled oats": [(350, 180)],
    "Chickpeas": [(480, 300)],
    "Soy sauce": [(200, 365)],
    "Olive oil": [(500, 365)],
    "Honey": [(250, 365)],
}


def fresh_connection(db_path: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def reset_database(db_path: Path | None = None, today: date | None = None) -> None:
    today = today or date.today()
    conn = fresh_connection(db_path)
    try:
        conn.executescript((ROOT / "schema.sql").read_text())
        for table in ("shopping_items", "cooked_meals", "meal_plan", "recipe_steps",
                      "recipe_ingredients", "stock_lots", "recipes", "ingredients"):
            conn.execute(f"DELETE FROM {table}")
        ids = {}
        for name, category, unit in INGREDIENTS:
            cur = conn.execute(
                "INSERT INTO ingredients (name, category, unit) VALUES (?, ?, ?)",
                (name, category, unit),
            )
            ids[name] = cur.lastrowid
        for name, lots in DEMO_STOCK.items():
            for quantity, days in lots:
                conn.execute(
                    "INSERT INTO stock_lots (ingredient_id, quantity, expires_on, added_on) VALUES (?, ?, ?, ?)",
                    (ids[name], quantity, (today + timedelta(days=days)).isoformat(), today.isoformat()),
                )
        recipe_ids = {}
        for recipe in RECIPES:
            cur = conn.execute(
                """INSERT INTO recipes (slug, title, tagline, description, servings, minutes, difficulty)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (recipe["slug"], recipe["title"], recipe["tagline"], recipe["description"],
                 recipe["servings"], recipe["minutes"], recipe["difficulty"]),
            )
            rid = cur.lastrowid
            recipe_ids[recipe["slug"]] = rid
            for ingredient, quantity in recipe["requirements"].items():
                conn.execute(
                    "INSERT INTO recipe_ingredients (recipe_id, ingredient_id, quantity) VALUES (?, ?, ?)",
                    (rid, ids[ingredient], quantity),
                )
            for position, instruction in enumerate(recipe["steps"], start=1):
                conn.execute(
                    "INSERT INTO recipe_steps (recipe_id, position, instruction) VALUES (?, ?, ?)",
                    (rid, position, instruction),
                )
        # Two example plans show how intentions differ from stock on hand.
        conn.execute("INSERT INTO meal_plan (planned_for, recipe_id) VALUES (?, ?)",
                     ((today + timedelta(days=1)).isoformat(), recipe_ids["mushroom-spinach-rice-skillet"]))
        conn.execute("INSERT INTO meal_plan (planned_for, recipe_id) VALUES (?, ?)",
                     ((today + timedelta(days=2)).isoformat(), recipe_ids["creamy-tomato-pasta"]))
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    reset_database()
    print(f"Seeded {DB_PATH}: {len(INGREDIENTS)} ingredients, {len(RECIPES)} recipes, "
          f"{sum(len(v) for v in DEMO_STOCK.values())} pantry lots.")
