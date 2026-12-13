"""Exercise the same opaque-origin frame and message protocol as the workbench."""
import asyncio
import json
from functools import lru_cache
from pathlib import Path

from playwright.async_api import Error as BrowserError, async_playwright

from .environment import sanitize

STATIC = Path(__file__).resolve().parents[2] / "static"


@lru_cache(maxsize=1)
def runtime_html() -> str:
    text = (STATIC / "runtime.html").read_text()
    for name, marker in (("d3", "D3"), ("d3-sankey", "SANKEY")):
        lib = (STATIC / f"{name}.min.js").read_text()
        text = text.replace(f"/*__{marker}__*/", lib.replace("</script", r"<\/script"))
    return text


class VerificationError(ValueError):
    pass


_AUDIT = r"""() => {
  const root=document.getElementById('scene');
  if (!root) throw Error('Missing render surface');
  const view=document.getElementById('viewport').getBoundingClientRect();
  let marks=0, visible=0, canvas=0;
  // Hit targets can be transparent even when fill-opacity is one.
  const painted = value => value !== 'none' && value !== 'transparent' &&
    !/^rgba\(.*?,\s*0(?:\.0+)?\)$/.test(value) && !/\/\s*0(?:\.0+)?\)$/.test(value);
  const geometry=/^(x|y|x1|y1|x2|y2|cx|cy|r|rx|ry|width|height|d|points|transform|viewBox|dx|dy|stroke-width|style)$/i;
  for (const el of root.querySelectorAll('svg,svg *,canvas')) {
    for (const attr of el.attributes) {
      if (geometry.test(attr.name) && /\b(?:NaN|Infinity|undefined)\b/.test(attr.value))
        throw Error('Invalid geometry: '+el.tagName+' '+attr.name+'='+attr.value.slice(0,160));
    }
    if (!el.matches('path,rect,circle,ellipse,line,polygon,polyline,use,image,canvas') ||
        el.closest('defs,clipPath,mask,marker,pattern,symbol')) continue;
    const box=el.getBoundingClientRect();
    if (![box.x,box.y,box.width,box.height].every(Number.isFinite) ||
        box.width>view.width*100 || box.height>view.height*100)
      throw Error('Invalid or excessive bounding box on '+el.tagName);
    const style=getComputedStyle(el);
    if (!el.checkVisibility({opacityProperty:true,visibilityProperty:true}) ||
        (!box.width && !box.height)) continue;
    if (el instanceof HTMLCanvasElement) {
      if (!el.width || !el.height) continue;
      const sample=document.createElement('canvas');
      sample.width=sample.height=256;
      const ctx=sample.getContext('2d');
      ctx.drawImage(el,0,0,256,256);
      const pixels=new Uint32Array(ctx.getImageData(0,0,256,256).data.buffer);
      if (!pixels.some(p=>p!==pixels[0])) continue;
      canvas++;
    } else {
      const fill=painted(style.fill) && +style.fillOpacity>0 && box.width && box.height && el.localName!=='line';
      const stroke=painted(style.stroke) && +style.strokeOpacity>0 && parseFloat(style.strokeWidth)>0;
      if (!fill && !stroke && el.localName!=='image') continue;
    }
    marks++;
    if (box.right>=view.left && box.bottom>=view.top && box.left<=view.right && box.top<=view.bottom)
      visible++;
  }
  const clipped=[];
  for (const el of root.querySelectorAll('svg text')) {
    if (!el.textContent.trim() || el.closest('defs,clipPath,mask,marker,pattern,symbol') ||
        !el.checkVisibility({opacityProperty:true,visibilityProperty:true})) continue;
    const box=el.getBoundingClientRect();
    if (box.width && box.height && (box.left<view.left-4 || box.right>view.right+4 ||
        box.top<view.top-4 || box.bottom>view.bottom+4)) clipped.push(el.textContent.slice(0,38));
  }
  if (clipped.length) throw Error('Label outside '+view.width+'x'+view.height+
    ' viewport. Reserve margins or shorten: '+clipped.slice(0,4).join(', '));
  if (!marks || !visible) throw Error('No visible SVG or canvas marks inside viewport');
  if (visible<marks*.5) throw Error('Most rendered marks lie outside the viewport');
  return {marks,visible,canvas,width:view.width,height:view.height};
}"""


async def _verify(javascript, data):
    sanitize()
    html = runtime_html()
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True, chromium_sandbox=True, timeout=15000,
            args=["--disable-background-networking", "--disable-extensions"],
        )
        try:
            async with asyncio.timeout(12):
                context = await browser.new_context(
                    viewport={"width": 960, "height": 640}, service_workers="block",
                    accept_downloads=False, offline=True,
                )
                await context.route("**/*", lambda route: route.abort())
                page = await context.new_page()
                errors = []

                def log_error(message):
                    if len(errors) < 8:
                        errors.append(str(message)[:600])

                page.on("pageerror", log_error)
                page.on("console", lambda item: log_error(item.text) if item.type == "error" else None)
                page.on("dialog", lambda dialog: dialog.dismiss())
                await page.set_content("""
                    <style>body{margin:0}iframe{border:none;width:100vw;height:100vh}</style>
                    <iframe sandbox="allow-scripts allow-downloads"></iframe>""")
                await page.evaluate("""async ([html, javascript, data]) => {
                    const frame=document.querySelector('iframe');
                    window.addEventListener('message', event=>{
                      if(event.source===frame.contentWindow &&
                         ['ready','error'].includes(event.data?.type)) window.report=event.data;
                    });
                    await new Promise(resolve=>{frame.onload=resolve; frame.srcdoc=html});
                    frame.contentWindow.postMessage({type:'render',javascript,data},'*');
                }""", [html, javascript, data])
                await page.wait_for_function("window.report !== undefined", timeout=6500)
                await page.wait_for_timeout(650)
                report = await page.evaluate("window.report")
                if report["type"] == "error":
                    log_error(report.get("message", "Runtime error"))
                if errors:
                    raise VerificationError("\n".join(errors))
                result = await page.frames[1].evaluate(_AUDIT)
                if errors:
                    raise VerificationError("\n".join(errors))
                await page.set_viewport_size({"width": 680, "height": 520})
                await page.wait_for_timeout(550)
                result["compact"] = await page.frames[1].evaluate(_AUDIT)
                report = await page.evaluate("window.report")
                if report["type"] == "error":
                    log_error(report.get("message", "Runtime error after resize"))
                if errors:
                    raise VerificationError("\n".join(errors))
                return json.dumps(result)
        except (BrowserError, TimeoutError, IndexError) as exc:
            raise VerificationError(str(exc) or "Render timed out") from exc
        finally:
            await browser.close()


def verify(javascript: str, data) -> str:
    return asyncio.run(_verify(javascript, data))
