"""The Python measuring engine must read the same photo the same way as the page's JavaScript engine."""
import json, subprocess, shutil
from pathlib import Path
import cv2, numpy as np, pytest
from conftest import PH
from bnogram.ml import engine

JS = Path(__file__).parent / "js" / "engine_cli.js"
CASES = ["one_60_1.jpg", "all_20.jpg", "v_40_tilt.jpg", "v_60_dark.jpg", "noflash_80.jpg"]


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
@pytest.mark.parametrize("name", CASES)
def test_same_as_page(name, tmp_path):
    im = cv2.imread(str(PH / name))[:, :, ::-1].copy(); H, W = im.shape[:2]
    raw = tmp_path / "x.rgb"; raw.write_bytes(im.tobytes())
    js = json.loads(subprocess.run(["node", str(JS), str(raw), str(W), str(H)], capture_output=True, text=True, timeout=120, check=True).stdout)
    try:
        py = engine.grains(im)
    except engine.Bad as e:
        assert js.get("err") == e.code; return
    assert js.get("ok"), js
    assert abs(py["D32"] - js["D32"]) / js["D32"] < .005                     # within half a percent
    assert abs(py["n"] - js["n"]) <= max(5, .01 * js["n"])
    assert py["flag"] == js["flag"]
    assert abs(py["pxmm"] - js["pxmm"]) < .01
