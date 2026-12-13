from pydantic import ValidationError

from app.harness.vis_verifier import VerificationError, verify
from .planner import Output, ask


class Visualization(Output):
    javascript: str


def synthesize(provider, query, plan, data, profile, parent, emit):
    repair = None
    for attempt in range(1, 5):
        emit("visualization", f"Synthesizing D3 module (attempt {attempt}/4).")
        source = ""
        try:
            source = ask(provider, Visualization, """Return complete browser ES module source in
javascript, no Markdown. Export a named function render(container, data, controls, helpers).
Use global d3 (D3 v7 with d3-sankey), no imports or external resources. Render directly
into the supplied HTML element using SVG or canvas. Its clientWidth/clientHeight are the
available pixels. Allow varying widths, reserve space for legible labels and keys, use
finite coordinates, keep content inside the viewport, and draw meaningful marks promptly.
Aim for a calm editorial figure on white. Use dark ink, high-contrast accessible accents
and restrained grids, 12–15 px text and a clear visual hierarchy. Avoid a duplicate page
heading. Fill available space, measure label widths, reserve margins on every side and
prevent clipping or collisions at 680×480 and 960×600. Abbreviate long labels at word
boundaries, with full labels and quantitative context in tooltips. Use a compact key.
Show meaningful units and direction. Make hover reveal local relationships without
moving the underlying marks. Offer an appropriate data filter or layout control.
If the layout iterates, settle it quickly before drawing and keep it deterministic.
Preserve identifiers and weights on follow-ups. Use one SVG with a matching viewBox;
controls belong in the runtime bar. No external CSS, foreignObject or innerHTML.
Keep the implementation concise. Each render must be safe to repeat.
Use the actual data shape and values. Do not invent data. Apply the requested algorithms,
encodings and interactions. The runtime supplies zoom, pan and export. For interactive
parameters use helpers.registerSlider(key, label, min, max, step, initial) and
helpers.registerSelect(key, label, options, initial) with string array options. Each returns
the current value, also in controls[key]. On changes the runtime calls render again with
fresh data. Register controls synchronously every render. Use helpers.showTooltip(event,
plainText) and helpers.hideTooltip(). Use text content for untrusted labels. You may return
a cleanup function to stop timers. Preserve relevant prior behavior for follow-ups. On
failure return a complete corrected module addressing the diagnostics.""",
                         query=query, plan=plan, profile=profile,
                         previous_javascript=parent["javascript"] if parent else None,
                         repair=repair).javascript
            emit("visualization", "D3 module generated.", source)
            emit("verification", "Checking browser errors, visible marks and geometry.")
            summary = verify(source, data)
            emit("verification", "Browser checks passed.", summary)
            return source
        except (VerificationError, ValidationError) as exc:
            detail = str(exc)[:3500]
            emit("verification", f"Module attempt {attempt} failed.", detail)
            repair = {"javascript": source, "error": detail}
    raise RuntimeError("Visualization failed after three repairs. See the verification trace.")
