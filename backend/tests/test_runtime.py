"""Runtime message contract with a fixed, synthetic module."""
import pytest
from playwright.sync_api import sync_playwright

from app.harness.vis_verifier import runtime_html


@pytest.mark.native
@pytest.mark.parametrize("width", [960, 390])
def test_controls_zoom_and_exports(tmp_path, width):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(chromium_sandbox=True)
        try:
            page = browser.new_page(offline=True, accept_downloads=True)
            page.set_default_timeout(5000)
            page.set_content(f'<iframe width="{width}" height="520" sandbox="allow-scripts allow-downloads"></iframe>')
            page.evaluate("""html=>new Promise(resolve=>{
                const f=document.querySelector('iframe');
                window.send=message=>f.contentWindow.postMessage(message,'*');
                window.addEventListener('message',event=>window.report=event.data);
                f.onload=resolve;
                f.srcdoc=html;
            })""", runtime_html())
            page.evaluate("""javascript=>send({type:'render', javascript, data:[10]})""", """
                export function render(el, data, controls, h) {
                    const size=h.registerSlider('size','Size',1,30,1,data[0]);
                    const color=h.registerSelect('color','Color',['red','blue'],'blue');
                    d3.select(el).append('svg').append('rect')
                        .attr('width',size).attr('height',size).attr('fill',color)
                        .attr('onclick','void(0)')
                        .on('pointerenter',e=>h.showTooltip(e,'<plain>'));
                }
            """)
            page.wait_for_function("!!window.report")
            assert page.evaluate("report.type") == "ready"
            frame = page.frames[1]
            frame.locator("select").select_option("red")
            frame.locator("input").fill("20")
            frame.locator('rect[width="20"][fill="red"]').hover()
            assert frame.locator("#tip").inner_text() == "<plain>"
            # A small display fits the drawing to the viewport before user zoom.
            # Test the on-screen geometry, including the reset, independently of CSS syntax.
            baseline = frame.locator("rect").bounding_box()["width"]
            assert baseline == pytest.approx(20 * min(1, width / 740), abs=.03)
            for factor, expected in [(1.2, 1.2), (0, 1)]:
                page.evaluate("factor=>send({type:'zoom',factor})", factor)
                frame.wait_for_function("""w=>Math.abs(
                    document.querySelector('rect').getBoundingClientRect().width - w) < .03
                """, arg=baseline * expected)
            frame.wait_for_function("""()=>Math.abs(
                document.querySelector('#scene').getBoundingClientRect().width
                - document.querySelector('#viewport').clientWidth) < .1""")
            for fmt in ["svg", "png"]:
                with page.expect_download() as event:
                    page.evaluate("format=>send({type:'export',format})", fmt)
                path = tmp_path / ("result." + fmt)
                event.value.save_as(path)
                if fmt == "svg":
                    assert "<rect" in path.read_text() and "onclick" not in path.read_text()
                else:
                    assert path.read_bytes().startswith(b"\x89PNG")
        finally:
            browser.close()
