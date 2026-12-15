On wider screens and tablets, Dashy's custom bottom navigation bar and carved notch remain fixed at phone dimensions, making the bar and buttons feel cramped and disproportionate.

Update the bottom navigation bar to scale smoothly with screen width:
1. Derive a scaling factor based on the screen width relative to a 300px reference base, scaling sub-linearly with square root (`pow(screenWidth / 300, 0.5)`), clamped between `0.8` and `1.5`.
2. Apply this scale factor to the bottom bar height (base 68), padding, notch carve radius (base 30), center action button size (base 58), and navigation bar icons/text.
