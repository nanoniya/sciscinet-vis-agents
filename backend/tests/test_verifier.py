import json

import pytest

from app.harness.vis_verifier import VerificationError, verify


pytestmark = pytest.mark.native


def test_shared_runtime_and_helpers():
    result = verify("""
    export function render(container,data,controls,helpers) {
      if (typeof d3.sankey !== 'function' || d3.version[0]!=='7') throw Error('dependencies');
      const r=helpers.registerSlider('r','Radius',1,30,1,data.radius);
      helpers.registerSelect('s','Mode',['a','b'],'b');
      if (controls.s!=='b' || r!==10) throw Error('controls');
      d3.select(container).append('svg').append('circle').attr('cx',40).attr('cy',40).attr('r',r);
    }""", {"radius": 10})
    assert json.loads(result)["visible"] == 1


def test_canvas():
    result = verify("""export function render(el) {
      const ctx=el.appendChild(document.createElement('canvas')).getContext('2d');
      ctx.fillRect(2,3,4,5);
    }""", [])
    assert json.loads(result)["canvas"] == 1


@pytest.mark.parametrize("body", [
    "throw Error('failure')",
    "console.error('failure'); svg.append('rect').attr('width',10).attr('height',10)",
    "svg.append('g')",
    "svg.append('rect').attr('width',20).attr('height',20).attr('fill','transparent')",
    "svg.append('line').attr('x2',50).attr('stroke','rgba(12,23,34,0)')",
    "svg.append('circle').attr('r',4).attr('cx',NaN)",
    "svg.append('circle').attr('r',4).attr('cy',Infinity)",
    "svg.append('rect').attr('x',-500).attr('width',30).attr('height',40)",
    "el.appendChild(document.createElement('canvas'))",
])
def test_rejects_invalid_module(body):
    with pytest.raises(VerificationError):
        verify("export function render(el){const svg=d3.select(el).append('svg');" + body + "}", [])


def test_detects_text_lost_after_resize():
    with pytest.raises(VerificationError, match="Label outside"):
        verify("""export function render(el) {
            const svg = d3.select(el).append('svg').attr('width', 920);
            svg.append('circle').attr('r', 6).attr('cx', 10).attr('cy', 10);
            svg.append('text').attr('x', 780).attr('y', 28).text('Requires space');
        }""", {})
