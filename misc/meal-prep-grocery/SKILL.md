---
name: meal-prep-grocery
description: Plan high-protein, low-fat vegetarian (egg-free) meal preps and build the grocery basket on Deliveroo (Sainsbury's). Use when the user asks for meal prep ideas, a grocery list for a recipe, snacks, or to "add to cart" / order groceries on Deliveroo or Sainsbury's.
---

# Meal-prep + Deliveroo grocery basket

## Dietary preferences (always apply)
- Vegetarian. **No eggs** (check breads, cereals, noodles, sauces, pasta). Dairy is fine.
- High protein, low fat. Prefer tofu, tempeh, soya, legumes, edamame, low-fat dairy, protein yogurt/quark/cottage cheese.
- Meals must keep 4-5 days in the fridge (meal-prep friendly). Store sauce/grain/veg separately.
- Cuisine: Ask which cuisine if unclear.
- Watch hidden non-veg: fish sauce, oyster sauce, shrimp paste in curry pastes, gelatin.
- Cost-conscious: when they say "cheap", pick the lowest pack price that still fits the diet and say what the cheaper-per-kg alternative is.
- Skip staples they already have. Ask before assuming others.

## Recipe workflow
1. Suggest 5-10 options with approx protein per serving; keep it concise.
2. When they pick one, give ingredients scaled to the number of meals (default 5 dinners), with per-serving nutrition **labelled as estimates**.
3. Prefer bottled sauces over from-scratch if the user says to skip making them.

## Deliveroo workflow (built-in browser, `mcp__Claude_Browser__*`)
1. Open https://deliveroo.co.uk, decline non-essential cookies ("Continue without accepting"). Close any Deliveroo Plus upsell with the X. Never click "Switch and pay".
2. **Ask which saved delivery address to use.** Don't guess; don't store or repeat full addresses.
3. Store: ask which store to use; a Supermarket has a bigger range than a Local or Express.
4. Add items, **never check out or pay**. The user completes payment in the mobile app.
5. Before finishing, list what is in the basket and the total, and mention fees and the "Substitute if unavailable" setting.

### Browser tips learned
- The dropdown search box lags and concatenates text. Reliable method: `navigate` straight to
  `<store menu URL>&query=<terms+with+plus>`
  then wait ~5s.
- Read results with `javascript_exec`: `document.querySelector('main').innerText` sliced after the "results for" line. Card order matches the page, so the first card is result 1.
- The "+" on a product card is at about x=128 (col 1), 264 (col 2), 400 (col 3), y about 290 for the first row with the page at top. Clicking the card body opens a modal (use "Add for £x"). For lower rows use `find` then `scroll_to`, then screenshot before clicking.
- Clicking a `ref` on a basket row can open the wrong item's dialog because the basket panel re-renders. For removal, screenshot first and check the dialog names the right item before confirming.
- Verify the basket after every add with `document.body.innerText` between "Your order" and "Any extras?", plus "Order total". Rapid + clicks may lag, so re-check quantities.
- The basket is account-level. The user can also edit it in the mobile app, so re-read it before assuming it matches.
- Occasional "auto mode classifier" errors are transient: retry the action once.
