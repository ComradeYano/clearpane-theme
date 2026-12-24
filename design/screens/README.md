# Screen designs

One HTML file per HOME Menu screen, 1280×720, exactly as approved. Open one in a browser to see it, or render them all:

```
python scripts/render_screens.py
```

That writes `build/preview/<Name>.png` (compare with `design/reference/<Name>.png`) and `build/bake/<Name>.png`, the screen's background image. `--style light` renders the light style (`light.css` and each page's own light rules) into `build/light/`.

## Baked vs live

- **Baked** (`data-bake`): the wallpaper, the glass panels (sidebars, applet dock, hint bars, Player Select sheet), the scroll-edge band in Settings and the Player Select dim layer. The Switch can't blur live, so these are pre-rendered into each screen's background image.
- **Live**: everything else, including text, game tiles, icons, cards, list rows, the selected row and the focus ring. The Switch draws these over the background; the theme only moves, hides or recolors their stock panes.

Adding `class="bake"` to `<html>` hides every live part, which is how the background images are made.

## Changing geometry

The glass shapes sit where the preview put them. In Phase 1, move them to the real pane positions by editing the inline `left`, `top`, `width` and `height` of the `data-bake` elements, then re-render. Keep the look itself (glass recipe, colors, type) as it is unless asked.

## Wallpapers

`.wall-Midnight` is the approved wallpaper (`art/wallpaper.png`; in light `light/art/wallpaper.png`, Daylight). The `.wall-Teal`, `.wall-Plum` and `.wall-Ribbon` classes point at `art/alternates/` and are for comparison only.
