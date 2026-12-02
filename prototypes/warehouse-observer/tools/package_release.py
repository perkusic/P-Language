"""Package sources, examples, tested JAR and upstream runtime notices."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
repo = ROOT.parents[1]
dist = ROOT / "dist"
dist.mkdir(exist_ok=True)
jar = ROOT / "observer/target/warehouse-observer-0.1.0.jar"
if not jar.is_file():
    raise SystemExit("Build and test the observer before packaging")
shutil.copyfile(jar, dist / jar.name)

build = (ROOT / "artifacts/java-release-check.txt").read_text(encoding="utf-8-sig")
python_tests = (ROOT / "artifacts/python-tests.txt").read_text(encoding="utf-8-sig")
launcher_tests = (ROOT / "artifacts/launcher-tests.txt").read_text(encoding="utf-8-sig")
if "BUILD SUCCESS" not in build or "PASS: no violation" not in build:
    raise SystemExit("Final Java build/CLI validation did not succeed")
def passed_test_count(record, label):
    match = re.search(r"Ran (\d+) tests?", record)
    if not match or int(match[1]) < 1 or not re.search(r"(?m)^OK\s*$", record):
        raise SystemExit(label + " validation did not succeed without skips")
    return int(match[1])

python_count = passed_test_count(python_tests, "Python")
launcher_count = passed_test_count(launcher_tests, "Launcher")
trace_count = passed_test_count((ROOT / "artifacts/p-trace-tests.txt").read_text(encoding="utf-8-sig"), "P trace")
if not re.search(r"Tests run: 12, Failures: 0, Errors: 0, Skipped: 0", build):
    raise SystemExit("Expected 12 successful Java integration tests")

included = re.findall(r"Including ([\w.\-]+):([\w.\-]+):jar:([\w.\-]+) in the shaded jar", build)
dependencies = []
for group, artifact, version in sorted(set(included)):
    folder = ROOT / ".tools/m2" / group.replace(".", "/") / artifact / version
    source = folder / f"{artifact}-{version}.jar"
    if not source.is_file():
        raise SystemExit("Missing bundled dependency " + str(source))
    notices = dist / "third-party" / f"{artifact}-{version}"
    notices.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source) as z:
        for name in z.namelist():
            leaf = Path(name).name.lower()
            if not name.endswith("/") and any(token in leaf for token in ["license", "notice", "copying", "copyright"]):
                # Keep original metadata paths within a dependency's own folder.
                target = notices / name
                if not target.resolve().is_relative_to(notices.resolve()):
                    raise SystemExit("Unexpected dependency notice path")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(name))
    pom = folder / f"{artifact}-{version}.pom"
    if pom.exists():
        shutil.copyfile(pom, notices / "upstream-pom.xml")
    dependencies.append(f"{group}:{artifact}:{version}")
(dist / "third-party/README.txt").write_text(
    "Runtime dependency notices and published metadata for the prebuilt JAR.\n"
    "Upstream licences apply to their respective components.\n\n" + "\n".join(dependencies) + "\n",
    encoding="utf-8")

live_file = ROOT / "docs/live-scene-results.json"
live_tested = False
if live_file.exists():
    live = json.loads(live_file.read_text(encoding="utf-8"))
    live_tested = live.get("status") == "pass" and live.get("scene_version") == "SceneReadyV3AGV"
    for name, expected in {**live.get("sources_sha256", {}), **live.get("evidence_sha256", {})}.items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise SystemExit("Live scene evidence no longer matches " + name)

(ROOT / "docs/test-results.json").write_text(json.dumps({
    "date": "2026-11-30", "base_tests_date": "2026-11-27", "python_tests": python_count,
    "p_trace_tests": trace_count,
    "launcher_tests": launcher_count, "java_integration_tests": 12,
    "failures": 0, "p_version": "3.1.0.0", "dotnet_sdk": "8.0.428",
    "pobserve_artifacts": "1.0.0", "coppelia_live_tested": live_tested,
    "jar_sha256": hashlib.sha256(jar.read_bytes()).hexdigest()
}, indent=2) + "\n", encoding="utf-8")

excluded = {".tools", "target", "PGenerated", "__pycache__", "artifacts", ".venv", ".venv-coppelia"}
files = [p for p in ROOT.rglob("*") if p.is_file() and
         not any(part in excluded for part in p.relative_to(ROOT).parts) and p.name != "release-manifest.json"]
manifest = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
(ROOT / "release-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
files.append(ROOT / "release-manifest.json")
destination = repo / "deliverables/warehouse-observer-prototype.zip"
destination.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as z:
    for p in files:
        z.write(p, "warehouse-observer/" + p.relative_to(ROOT).as_posix())
print(destination)
print("files", len(files), "bytes", destination.stat().st_size)
print("SHA256", hashlib.sha256(destination.read_bytes()).hexdigest())
