# Marionette Task Recipes & Playbooks

End-to-end task playbooks for common autonomous agent testing, driving, and verification scenarios.

---

## Recipe 1: End-to-End User Flow & Visual Verification

**Goal**: Navigate a multi-screen workflow (e.g., search $\rightarrow$ select item $\rightarrow$ add to cart $\rightarrow$ checkout), validating each step with visual screenshots and state checks.

### Step-by-Step Playbook

```bash
# 1. Discover elements on entry screen
marionette get-interactive-elements -i dashy

# 2. Enter search query and submit
marionette enter-text -i dashy --key search_input_field --text "Burgers"
marionette press-key -i dashy --key enter

# 3. Capture screenshot of search results
mkdir -p .tmp/agent
marionette take-screenshots -i dashy -o .tmp/agent/step1_search.png --no-open

# 4. Tap the desired search result card
marionette tap -i dashy --key restaurant_item_stateless_kitchen

# 5. Add an item to the cart
marionette tap -i dashy --key menu_item_add_smash_burger

# 6. Open the active cart
marionette tap -i dashy --key view_cart_button

# 7. Verify cart screen visually
marionette take-screenshots -i dashy -o .tmp/agent/step2_cart.png --no-open

# 8. Submit checkout order
marionette tap -i dashy --key checkout_button

# 9. Verify order confirmation screen
marionette take-screenshots -i dashy -o .tmp/agent/step3_confirmation.png --no-open
```

---

## Recipe 2: Form Input, Keyboard Navigation & Validation

**Goal**: Fill multi-field forms, test tab navigation, clear errors, and verify validation banners.

### Step-by-Step Playbook

```bash
# 1. Focus and fill first field
marionette enter-text -i dashy --key input_first_name --text "Alice"

# 2. Move to next field via Tab key
marionette press-key -i dashy --key tab

# 3. Type into focused field
marionette enter-text -i dashy --text "alice@example.com"

# 4. Move to password field and enter invalid short password
marionette press-key -i dashy --key tab
marionette enter-text -i dashy --text "123"

# 5. Submit form with Enter key
marionette press-key -i dashy --key enter

# 6. Capture validation error state
marionette take-screenshots -i dashy -o .tmp/agent/form_error.png --no-open

# 7. Check if error message element is mounted
marionette get-interactive-elements -i dashy
```

---

## Recipe 3: Long List Scrolling & Scoped Subtree Interactions

**Goal**: Scroll through large sliver/list views to find items off-screen, and interact with specific sub-elements inside repeated card widgets.

### Step-by-Step Playbook

```bash
# 1. Scroll until the target card is rendered
marionette scroll-to -i dashy --key restaurant_item_burrito_bar

# 2. Interact with a sub-button inside the specific card using ancestor scoping
marionette tap -i dashy --key favorite_toggle_btn --ancestor-keys restaurant_item_burrito_bar

# 3. Swipe down to refresh list or pull top items
marionette swipe -i dashy --direction down

# 4. Verify updated list state
marionette take-screenshots -i dashy -o .tmp/agent/list_scrolled.png --no-open
```

---

## Recipe 4: Directional Game Controls & Custom Canvas

**Goal**: Drive custom canvas games (e.g. Snake, Mini-apps) where controls are instrumented with directional semantics or overlay keys.

### Step-by-Step Playbook

```bash
# 1. Launch mini-app from launcher
marionette tap -i dashy --key mini_app_snake

# 2. Choose difficulty level
marionette tap -i dashy --key snake_difficulty_medium

# 3. Steer directional controls using either semantic labels or explicit keys
marionette tap -i dashy --text "Up"
marionette tap -i dashy --key snake_ctrl_right
marionette tap -i dashy --key snake_ctrl_down
marionette tap -i dashy --key snake_ctrl_left

# 4. Capture game canvas state
marionette take-screenshots -i dashy -o .tmp/agent/game_state.png --no-open

# 5. Stop or pause game
marionette tap -i dashy --key snake_btn_stop
```

---

## Recipe 5: Code Modification, Hot Reload, and Verification Loop

**Goal**: Modify a widget in `lib/`, hot reload, and confirm the change visually and functionally without restarting the entire app.

### Step-by-Step Playbook

```bash
# 1. Capture baseline screenshot
mkdir -p .tmp/agent
marionette take-screenshots -i dashy -o .tmp/agent/baseline.png --no-open

# 2. Edit Dart file in lib/... (e.g., using search_replace tool)

# 3. Trigger Hot Reload via Marionette CLI
marionette hot-reload -i dashy

# 4. Inspect interactive elements to verify new keys/semantics
marionette get-interactive-elements -i dashy

# 5. Capture post-reload screenshot
marionette take-screenshots -i dashy -o .tmp/agent/post_reload.png --no-open

# 6. Retrieve runtime logs to confirm no exceptions occurred
marionette get-logs -i dashy
```
