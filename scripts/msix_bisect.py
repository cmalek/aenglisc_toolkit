"""TEMPORARY: find payload files that make makeappx fail (not committed long-term)."""

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

spec = importlib.util.spec_from_file_location("build_msix", Path(__file__).with_name("build_msix.py"))
bm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bm)

app = Path(sys.argv[1]).resolve()
makeappx = bm.find_makeappx()
exe = bm._single_executable(app)
manifest = bm.render_manifest(
    bm.TEMPLATE_PATH.read_text(encoding="utf-8"),
    name="Probe.Test", publisher="CN=Probe", publisher_display_name="Probe",
    version="1.0.0.0", executable=exe, variant=bm.Variant.TEST,
)
files = sorted(
    p.relative_to(app).as_posix()
    for p in app.rglob("*")
    if p.is_file() and p.name not in bm.RESERVED_PAYLOAD_NAMES
)
print(f"{len(files)} files", flush=True)
bad: list[str] = []
packs = 0


def ok(subset: list[str]) -> bool:
    global packs
    packs += 1
    stage = Path(tempfile.mkdtemp(prefix="bis-", dir=str(app.parent)))
    try:
        for rel in set(subset) | {exe}:
            dst = stage / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(app / rel, dst)
            except OSError:
                shutil.copy2(app / rel, dst)
        (stage / "AppxManifest.xml").write_text(manifest, encoding="utf-8")
        bm.write_logos(bm.LOGO_PATH, stage / "Assets")
        out = stage.parent / f"bis-{packs}.msix"
        r = subprocess.run(
            [str(makeappx), "pack", "/d", str(stage), "/p", str(out), "/o"],
            capture_output=True, text=True, check=False,
        )
        out.unlink(missing_ok=True)
        return r.returncode == 0
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def search(subset: list[str]) -> None:
    if len(bad) >= 10 or not subset:
        return
    if ok(subset):
        return
    if len(subset) == 1:
        bad.append(subset[0])
        print("BAD:", subset[0], flush=True)
        return
    mid = len(subset) // 2
    search(subset[:mid])
    search(subset[mid:])


search(files)
print(f"done: {len(bad)} bad file(s) after {packs} packs", flush=True)
for b in bad:
    print("BAD FILE:", b)
