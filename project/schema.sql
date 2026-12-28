-- PantryPilot schema. Dates are ISO-8601 strings so SQLite can sort them.

CREATE TABLE IF NOT EXISTS ingredients (
    id       INTEGER PRIMARY KEY,
    name     TEXT NOT NULL COLLATE NOCASE UNIQUE,
    category TEXT NOT NULL CHECK (category IN ('Produce', 'Protein', 'Dairy', 'Grains', 'Pantry')),
    unit     TEXT NOT NULL CHECK (unit IN ('g', 'ml', 'pcs'))
);

CREATE TABLE IF NOT EXISTS stock_lots (
    id            INTEGER PRIMARY KEY,
    ingredient_id INTEGER NOT NULL REFERENCES ingredients(id) ON DELETE CASCADE,
    quantity      INTEGER NOT NULL CHECK (quantity > 0),
    expires_on    TEXT NOT NULL,
    added_on      TEXT NOT NULL DEFAULT (date('now'))
);

CREATE INDEX IF NOT EXISTS idx_lots_ingredient_expiry
    ON stock_lots (ingredient_id, expires_on);

CREATE TABLE IF NOT EXISTS recipes (
    id          INTEGER PRIMARY KEY,
    slug        TEXT NOT NULL UNIQUE,
    title       TEXT NOT NULL,
    tagline     TEXT NOT NULL,
    description TEXT NOT NULL,
    servings    INTEGER NOT NULL CHECK (servings > 0),
    minutes     INTEGER NOT NULL CHECK (minutes > 0),
    difficulty  TEXT NOT NULL CHECK (difficulty IN ('Easy', 'Medium'))
);

CREATE TABLE IF NOT EXISTS recipe_ingredients (
    recipe_id     INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    ingredient_id INTEGER NOT NULL REFERENCES ingredients(id) ON DELETE CASCADE,
    quantity      INTEGER NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (recipe_id, ingredient_id)
);

CREATE TABLE IF NOT EXISTS recipe_steps (
    recipe_id   INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,
    instruction TEXT NOT NULL,
    PRIMARY KEY (recipe_id, position)
);

CREATE TABLE IF NOT EXISTS meal_plan (
    id          INTEGER PRIMARY KEY,
    planned_for TEXT NOT NULL,
    recipe_id   INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (planned_for, recipe_id)
);

CREATE TABLE IF NOT EXISTS cooked_meals (
    id        INTEGER PRIMARY KEY,
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    cooked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS shopping_items (
    id            INTEGER PRIMARY KEY,
    ingredient_id INTEGER NOT NULL UNIQUE REFERENCES ingredients(id) ON DELETE CASCADE,
    quantity      INTEGER NOT NULL CHECK (quantity > 0),
    checked       INTEGER NOT NULL DEFAULT 0 CHECK (checked IN (0, 1)),
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
