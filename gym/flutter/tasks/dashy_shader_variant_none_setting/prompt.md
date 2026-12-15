In Dashy, the animated background shaders can be demanding on low-power devices. We need to add an option to completely disable the shader background.

1. Add a "None" option to the shader graphics settings so users can select it in the Graphics Settings screen dropdown. Make sure the setting persists and serializes cleanly.
2. When "None" is active, do not run the background shader. Instead, render a static vertical linear gradient from `primaryFixed` to `primaryFixedDim` (with 0.95 alpha at stop 0.98) fading to transparent (`alpha: 0` at stop 1).
3. The underlying shader widget should assert that it is never instantiated with the "None" variant.
