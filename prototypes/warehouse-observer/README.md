# Warehouse simulation and runtime observation prototype

An executable starting point for the proposed **Python controller, CoppeliaSim,
structured logs and PObserve** architecture. All student-facing instructions are
in English.

**Verified here:** the headless simulation, Python reference observer, generated
P monitors, Java parser, PObserve execution and automated tests. The corrected
scene has also been run in **CoppeliaSim**, with native rendered evidence of
the three labeled zones, bays, stations and human access to Zone 1.

This is a new prototype, separate from the students' submission at
[`166f6f2`](https://github.com/MateusPincho/P-Language/tree/166f6f28a2f716239ab59ca0b4195ef5b2f8bc57).
It does not modify that submission or establish equivalence to its P model.

## Start everything with one command

### Play the students' original P model

For decisions produced by the students' **unchanged P sources**, double-click
**`run-p-trace.cmd`**. It opens the normal execution in a standalone viewer;
the five examples are listed in **`p_trace/index.html`**. Existing examples need
only Python, and their viewers can also be opened directly without Python.

To play all five in a dedicated CoppeliaSim instance:

```powershell
.\run-p-trace.cmd --batch --coppelia
```

The batch contains three `tcHumanAdaptation` schedules (seeds 1, 2 and 3), the
intentional `tcNaiveAdaptation` unsafe counterexample, and the
`tcE3FairnessRegulation` counterexample. **In the unsafe example, human and AGV
occupancy of Zone 1 is the error found by P, not correct system behavior.** The
scene explicitly labels normal, unsafe and fairness executions.

This mode uses a dedicated API port, 23003 by default (`--port` changes it).
It uses the existing AGV scenery but never calls `controller.py`. The separate
`run.cmd` and `run-coppelia.cmd` demonstrations below still use the independent
Python controller.

To regenerate all examples from the pinned student sources (P 3.1.0.0 and .NET
SDK 8 required; first restore may need internet):

```text
python tools/p_trace.py --rebuild
```

See [trace provenance and interpretation](p_trace/README.md). Display duration
is independent of manager ticks. Paths between discrete model locations are
illustrative; they do not establish physical clearance or sensor correctness.

### Run the independent Python demonstration

Install **Python 3.10+** and **Java 17+**, available on PATH. The ZIP includes
the compiled PObserve observer, so running it does not require P, .NET or Maven.
Extract the whole ZIP before launching; do not run files from inside the ZIP.

On Windows, double-click **`run.cmd`**. It runs the local simulation, collects
events, runs the Python reference observer and the three PObserve monitor groups,
then opens an HTML report. This mode does not need CoppeliaSim or internet access.
From a terminal on any supported Python platform, the equivalent is:

```text
python run_all.py --open-report
```

To compare the suspension policy on Windows:

```powershell
.\run.cmd -Policy suspend
```

For the simulator, first install CoppeliaSim, then double-click
**`run-coppelia.cmd`**. The launcher finds or starts a dedicated simulator
instance on port **23001**, prepares a
project-local `.venv-coppelia` with the pinned client, and runs the same pipeline.
The first client installation needs internet access. If CoppeliaSim is already
open, stop its simulation first; the launcher leaves the application open after
the run. The usual manually opened instance on port 23000 is left alone.
To use that instance explicitly, pass `-Port 23000`. For an installation it cannot locate automatically:

```powershell
.\run-coppelia.cmd -CoppeliaPath "C:\path to CoppeliaSim\coppeliaSim.exe"
```

The launcher writes a separate folder for each run under
`artifacts/runs/<date-time-id>/`. Open `report.html` to see the results, or use
`summary.json`, `events.jsonl` and the individual observer outputs for analysis.
Previous runs are preserved. `-OutputRoot "C:\my results"` changes this location.
Use `-PythonPath` and `-JavaPath` to supply executable paths when needed. For
unattended PowerShell execution without opening a browser or pausing on failure:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\run.ps1 -Policy suspend
```

The PowerShell execution-policy option applies only to that process. The launcher
does not install Python, Java or CoppeliaSim system-wide. `-NoInstall` prevents
client installation; `-RebuildObserver` rebuilds from source and needs the build
prerequisites below. Python equivalents use double-dash options; see
`python run_all.py --help`.

Launcher exit codes: **0** complete, **1** safety/progress violation, **2** tool
or dependency error, **3** inconclusive. An F1 candidate appears in the report
but does not alone make the launcher fail. Individual candidate monitors still
return 1 when they find a witness. A successful launch is not a claim that all
fairness properties hold.

The local pipeline and corrected live CoppeliaSim scenario have been tested.
The simulator starts with a three-second introduction and plays at real-time
speed. `-PlaybackSpeed 0.5` makes the display slower without changing logical
deadlines or robot movement speed in the model.

## Quick start without CoppeliaSim

Requires Python **3.10+**. No third-party Python package is needed for this mode.
Open a terminal in the extracted `warehouse-observer` folder:

```text
python -m warehouse_observer demo --log artifacts/baseline.jsonl --run-id baseline-001
python -m warehouse_observer check artifacts/baseline.jsonl
```

Expected default result: complete execution, two assigned tasks, one delivered,
one sanctioned, and one sanctioned task with both regulation and traffic delays.
These fairness counts are **candidates**, not proof that a delay caused a missed
deadline. No safety/progress violation is expected in this particular scenario.

Compare the same scenario with deadline suspension:

```text
python -m warehouse_observer demo --policy suspend --log artifacts/suspend.jsonl --run-id suspend-001
```

Expected: two deliveries and no sanctions in this scenario. This is an example,
not a universal result about the suspension policy.

Exercise excusal with a shorter deadline:

```text
python -m warehouse_observer demo --policy excuse --deadline1 6 --human-at 3 --log artifacts/excuse.jsonl --run-id excuse-001
```

Expected: one deadline excusal and two eventual deliveries. Excusal and delivery
are not disjoint counts: an excused delivery can still finish.

## Run the actual PObserve observer

The release archive includes a prebuilt JAR under `dist/`; it requires **Java 17+**:

```text
java -jar dist/warehouse-observer-0.1.0.jar artifacts/baseline.jsonl safety
java -jar dist/warehouse-observer-0.1.0.jar artifacts/baseline.jsonl regulation
java -jar dist/warehouse-observer-0.1.0.jar artifacts/baseline.jsonl traffic
```

The safety command should pass. Both candidate commands should report an F1
candidate and return exit code 1 on this sample. These are PObserve executions
using generated P monitors and the published Java monitoring engine; they are
not executions of the Python reference observer.

The Python observer accumulates whole-log counts. The PObserve candidate runs
locate a first witness; their assertion output is not used as a total count.

To rebuild the Java package from source, install .NET SDK 8, **P 3.1.0** and a
JDK 17+, with `p` and `javac` on PATH:

```text
dotnet tool install --global P --version 3.1.0
python tools/java_build.py
```

The helper downloads checksum-verified Maven 3.9.9 and dependencies into `.tools/`
inside this folder. It generates the Java monitors, compiles the parser, runs
JUnit and creates `observer/target/warehouse-observer-0.1.0.jar`. Maven is not
installed system-wide. The build needs internet access on its first run.

## Connect CoppeliaSim

1. Start CoppeliaSim with the ZeroMQ remote API enabled (default port 23000).
2. Stop any currently running simulation. Prefer a fresh scene.
3. Install the pinned client, preferably in a virtual environment:

   ```text
   python -m pip install -r requirements-coppelia.txt
   ```

4. Run:

   ```text
   python -m warehouse_observer demo --backend coppelia --log artifacts/coppelia.jsonl --run-id coppelia-001
   ```

The adapter creates a labeled teaching scene under **WarehouseObserverPrototype**:
Station A, Zone 0, Zone 1, Zone 2, Station B, Bay 0, Bay 1 and Bay 2. The two
vehicles are labeled **AGV 1** and **AGV 2**, with low platforms, four wheels,
perimeter bumpers, pallet loads, headlights and identification plates. Scanner
and emergency-stop-button shapes are visual details; they do not provide sensor
measurements or safety functions. The human has a head, torso, arms and
legs. The camera automatically frames the whole layout. Zone 1 changes from
green (V1) to amber (preparing) and red (closed for human access, V2).

An older or incomplete prototype is preserved under a different name and hidden,
then replaced with the corrected scene. A root name alone is no longer treated
as proof that all scene objects exist. Other scene objects are not deleted.
The generated geometry uses CoppeliaSim 4.10 APIs.

The release includes **`scenes/warehouse-fleet.ttt`**, an inspectable initial
scene. Open it to inspect the layout; use the Python launcher to execute the
controller. Pressing Play on the saved scene alone does not run that external
controller.

![Initial scene rendered by CoppeliaSim](docs/images/scene-overview.png)

![Procedural warehouse AGV rendered by CoppeliaSim](docs/images/agv-detail.png)

![Human inside the closed Zone 1, rendered by CoppeliaSim](docs/images/human-in-zone1.png)

Bodies use **rectangular footprint envelopes** and decorative geometry, moved
kinematically along simple paths in stepping mode. This
is not a wheel-drive dynamics model or a motion-planning implementation. Actual
simulator positions are read back and used to derive footprint crossings.
Resource release is logged only after the whole footprint has cleared a zone.
Bay capacity is one; a full bay blocks retreat instead of overwriting occupancy.

The recorded live check confirmed scene creation and reuse, stepping, full-body
occupancy events, human entry after the committed closure, bay use and PObserve
verdicts. To repeat it against the launcher's dedicated instance:

```powershell
.\.venv-coppelia\Scripts\python.exe tools/live_scene_check.py --port 23001
```

It exports native images, a saved scene, a JSONL log and monitoring results under
`artifacts/live-scene-checks/`. Use simulator time, not wall-clock RPC latency,
to interpret deadlines. This is a teaching demonstration, not an equivalence
proof against the students' P model.

Official references:
[ZeroMQ API](https://manual.coppeliarobotics.com/en/zmqRemoteApiOverview.htm),
[stepping](https://manual.coppeliarobotics.com/en/simulation.htm),
[PObserve](https://p-org.github.io/P/advanced/pobserve/pobserve/).

## Negative tests and exit codes

Inject premature human authorization:

```text
python -m warehouse_observer demo --unsafe-human --human-at 4 --log artifacts/unsafe.jsonl --run-id unsafe-001
java -jar dist/warehouse-observer-0.1.0.jar artifacts/unsafe.jsonl safety
```

Expected: `LockoutBeforeEntry` violation. An assertion failure is the intended
result of this negative test. Other parameter values need not expose a failure.

| Exit | Meaning |
| --- | --- |
| 0 | No monitored violation in the declared complete run |
| 1 | Safety/progress violation, or a selected F1 candidate |
| 2 | Invalid input, unavailable dependency or tool error |
| 3 | Inconclusive: log is not declared complete |

Ending early is not success. A malformed or incomplete sequence is an input
problem, not a verified safe execution. One JSONL file contains one session;
use a distinct `--run-id` when collecting a campaign. A run's default name is
only for a quick local demonstration.

## Source layout

```text
warehouse_observer/
  controller.py       guards, priority, adaptation, deadlines, preemption
  backends.py         headless and CoppeliaSim adapters
  geometry.py         full-footprint zone and bay intersection
  events.py           ordered UTF-8 JSONL collector
  observe.py          Python reference checks and whole-log aggregation
  __main__.py         simulation/check commands
observer/
  pom.xml             pinned Java/PObserve build
  src/main/PSpec/     P event contract and runtime monitors
  src/main/java/      Java parser and PObserve command-line runner
  src/test/           integration tests and execution samples
tests/                Python unit and integration tests
tools/                sample generation, build and release helpers
dist/                 prebuilt observer and third-party notices in release
docs/                 event contract and validation record
scenes/               generated initial CoppeliaSim scene in release
run.cmd               Windows local launcher with automatic HTML report
run-coppelia.cmd       Windows CoppeliaSim launcher
run.ps1               PowerShell options and dependency error handling
run_all.py            cross-platform pipeline coordinator
launcher_tests/       end-to-end launcher checks, with Java and Windows cases
```

## Tests

```text
python -m unittest discover -s tests -v
python -m unittest discover -s launcher_tests -v
python tools/make_samples.py
python tools/java_build.py
```

The samples include actual headless executions and separately labelled minimal
negative fixtures. See [the validation record](docs/VALIDATION.md) for what ran.
The launcher tests require the prebuilt JAR and Java 17+ for full coverage;
Windows wrapper cases run on Windows. Unavailable prerequisites cause skips.

## Scope and differences from the students' model

- Two robots, one person, three zones, one task per robot. Logical guards are
  Python objects in one process; this does not test distributed-process failures.
- Priorities are 4 and 8, ties use infractions then robot id. Return requests
  have priority zero. Preemption keeps reservations until physical clearance.
- The human episode uses prepare, acknowledgements and a committed closure.
  Occupancy observation and admission decisions are recorded separately.
- `suspend` pauses deadlines during the closure episode. `excuse` additionally
  excuses a deadline after a **recorded regulation delay**; the student model's
  broader "any task overlapping V2" policy is not reproduced exactly.
- E6's direction guard, repeated assignments, robot dynamics and sensor faults
  are not implemented. Bay capacity can make some configurations fail to progress;
  the bounds/session status expose this rather than assuming an available bay.
- The observation vocabulary is a new flat contract for this prototype. It
  includes explicit procedural closure and adaptation correlation checks; it
  is not a drop-in parser for the students' original event types.
- PObserve is passive. It does not stop the scene or provide industrial safety
  certification. Candidate counts do not establish causal responsibility.

The original projects and student submission are unchanged. Third-party runtime
notices accompanying the prebuilt JAR are under `dist/third-party/`.

## Repackage a tested release

After generating the samples, capture the checks used by the release helper:

```text
python -m unittest discover -s tests -v > artifacts/python-tests.txt 2>&1
python -m unittest discover -s launcher_tests -v > artifacts/launcher-tests.txt 2>&1
python -m unittest discover -s trace_tests -v > artifacts/p-trace-tests.txt 2>&1
python tools/java_build.py --log observer/src/test/resources/samples/baseline.jsonl > artifacts/java-release-check.txt 2>&1
python tools/package_release.py
```

The helper requires successful test records without skips, includes dependency
notices and creates a ZIP with a file hash manifest. Keep the validation record
up to date when adding tests.
