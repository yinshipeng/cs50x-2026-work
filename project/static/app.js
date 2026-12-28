/* PantryPilot — small, dependency-free progressive enhancements. */
(() => {
    "use strict";

    // Flash messages: let the cook dismiss a confirmation early.
    document.querySelectorAll("[data-dismiss]").forEach((button) => {
        button.addEventListener("click", () => {
            const flash = button.closest(".flash");
            if (flash) flash.remove();
        });
    });

    // Destructive actions ask once before submitting.
    document.querySelectorAll("form[data-confirm]").forEach((form) => {
        form.addEventListener("submit", (event) => {
            if (!window.confirm(form.dataset.confirm)) event.preventDefault();
        });
    });

    // Pantry: filter the rendered rows without another round trip.
    const pantrySearch = document.getElementById("pantry-search");
    if (pantrySearch) {
        const rows = Array.from(document.querySelectorAll("#pantry-rows tr[data-ingredient]"));
        const count = document.getElementById("pantry-count");
        const noResults = document.getElementById("pantry-no-results");
        const table = document.querySelector(".data-table");
        const total = rows.length;

        pantrySearch.addEventListener("input", () => {
            const query = pantrySearch.value.trim().toLowerCase();
            let shown = 0;
            rows.forEach((row) => {
                const matches = !query || row.dataset.ingredient.includes(query);
                row.hidden = !matches;
                if (matches) shown += 1;
            });
            if (count) count.textContent = query ? `${shown} of ${total}` : String(total);
            if (noResults) noResults.hidden = shown !== 0;
            if (table) table.hidden = shown === 0;
        });
    }

    // Cookbook: chips filter on the server-rendered readiness flags.
    const filterChips = Array.from(document.querySelectorAll(".filter-chip[data-filter]"));
    const recipeCards = Array.from(document.querySelectorAll("#recipe-grid .recipe-card"));
    if (filterChips.length && recipeCards.length) {
        const status = document.getElementById("recipe-filter-status");
        const empty = document.getElementById("recipe-empty");
        const grid = document.getElementById("recipe-grid");
        const labels = {
            all: (n) => `Showing all ${n} ${n === 1 ? "recipe" : "recipes"}`,
            ready: (n) => `Showing ${n} ${n === 1 ? "recipe" : "recipes"} ready to cook`,
            rescue: (n) => `Showing ${n} rescue ${n === 1 ? "pick" : "picks"}`,
            almost: (n) => `Showing ${n} ${n === 1 ? "recipe" : "recipes"} almost there`,
        };

        const applyFilter = (name) => {
            let shown = 0;
            recipeCards.forEach((card) => {
                const matches =
                    name === "all" ||
                    (name === "ready" && card.dataset.ready === "true") ||
                    (name === "rescue" && card.dataset.rescue === "true") ||
                    (name === "almost" && card.dataset.almost === "true");
                card.hidden = !matches;
                if (matches) shown += 1;
            });
            filterChips.forEach((chip) => {
                const active = chip.dataset.filter === name;
                chip.classList.toggle("active", active);
                chip.setAttribute("aria-pressed", String(active));
            });
            if (status) {
                status.textContent = (labels[name] || labels.all)(shown);
            }
            if (empty) empty.hidden = shown !== 0;
            if (grid) grid.hidden = shown === 0;
        };

        filterChips.forEach((chip) => {
            chip.setAttribute("aria-pressed", String(chip.classList.contains("active")));
            chip.addEventListener("click", () => applyFilter(chip.dataset.filter));
        });
    }

    // Ingredient autofill: choosing a known ingredient fills its category and
    // canonical unit, while still allowing a brand-new ingredient to be typed.
    const setupCatalogAutofill = (form) => {
        if (!form) return;
        const nameInput = form.querySelector("[data-catalog-name]");
        const categorySelect = form.querySelector("[data-catalog-category]");
        const unitSelect = form.querySelector("[data-catalog-unit]");
        const datalistId = nameInput && nameInput.getAttribute("list");
        const datalist = datalistId ? document.getElementById(datalistId) : null;
        const hint = form.querySelector("[data-catalog-hint]");
        if (!nameInput || !datalist) return;
        if (hint && !hint.dataset.default) hint.dataset.default = hint.textContent;

        const normalize = (value) => value.trim().replace(/\s+/g, " ").toLowerCase();
        const lookup = () => {
            const typed = normalize(nameInput.value);
            if (!typed) return null;
            const options = Array.from(datalist.options);
            return options.find((option) => normalize(option.value) === typed) || null;
        };

        const sync = () => {
            const match = lookup();
            if (match) {
                if (categorySelect && match.dataset.category) categorySelect.value = match.dataset.category;
                if (unitSelect && match.dataset.unit) unitSelect.value = match.dataset.unit;
            }
            if (hint) {
                if (!nameInput.value.trim()) {
                    hint.textContent = hint.dataset.default || "";
                } else if (match) {
                    hint.textContent = `${match.value} is already in your catalog — its category and unit were filled in for you.`;
                } else if (match === null) {
                    hint.textContent = "New ingredient — choose its category and unit once, and it joins your catalog.";
                }
            }
        };

        nameInput.addEventListener("input", sync);
        nameInput.addEventListener("change", sync);
    };

    setupCatalogAutofill(document.getElementById("pantry-form"));
    document.querySelectorAll("[data-catalog-form]").forEach(setupCatalogAutofill);
})();
