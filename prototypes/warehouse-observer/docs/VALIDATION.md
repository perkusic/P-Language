# Validation record

Date: 27 November 2026. Prototype validation by Codex, separate from student
submission `166f6f28a2f716239ab59ca0b4195ef5b2f8bc57`.

## Environment

- Windows ARM64 host, Python 3.14.4.
- P 3.1.0.0; .NET SDK 8.0.428.
- Microsoft OpenJDK 17.0.20+8.
- Maven 3.9.9; PObserve published artifacts 1.0.0.

## Executed

- 19 Python tests, including twelve parameterized policy/arrival combinations
  within one test method: all pass.
- 12 Java/JUnit integration tests using generated P monitors and the PObserve
  engine: all pass, including tests that expect an assertion failure.
- Prebuilt-JAR command-line checks: safe baseline accepted; regulation candidate
  and unsafe authorization detected; an incomplete session is inconclusive.
- Default baseline: 2 assigned, 1 delivered, 1 sanctioned; the sanctioned task
  had both traffic and regulation delays. These are overlapping candidate counts.
- Same default scenario with suspension: 2 delivered, no sanctions.
- Short-deadline excusal example: 1 excusal, 2 eventual deliveries, no sanctions.
- Full-footprint clearance and one-slot bays are checked in the headless runs.
- 7 launcher checks: baseline, suspension, unsafe human authorization, incomplete
  execution, missing Java, the Windows PowerShell wrapper from another directory
  with spaces in paths, and missing Python in that wrapper. All pass. The first
  four use the actual PObserve JAR, not a mock engine.
- Each completed launcher pipeline produces the JSONL log, Python reference
  output, three PObserve outputs, a machine-readable summary and an HTML report.
  Error reports link only to files that were actually produced.
- Live CoppeliaSim check of SceneReadyV3AGV: three labeled zones at x=0,2,4;
  stations at the declared robot origins; three bays; a recognizable human;
  overview camera; V1/V2 state text and Zone 1 color changes. Native 1280×800
  images were rendered and visually inspected before and during human access.
  AGV 1 and AGV 2 use procedural load-carrying vehicle geometry within the same
  rectangular footprints. Wheels, scanner, bumpers and emergency-stop-button
  shapes are decorative; there is no new dynamics or sensing model.
- The live baseline generated 82 events with the same task/candidate counts as
  the headless baseline. The human was at (2,0) in Zone 1 at tick 11. Its entry
  followed the committed closure. Bay-entry events were present. The actual
  PObserve JAR accepted safety and found both expected F1 candidate classes.
- A generated initial TTT scene is included for inspection. The external
  Python controller remains necessary to run it.
- A live incomplete-scene regression check passed: a root without its zones or
  human was replaced with the complete scene, the previous root was preserved
  and hidden, and an unrelated object kept its position.

Python and Java tests include a wrongly correlated abort, missing expiry,
suppressed sanction with later ticks, and incomplete logs. Python tests also
cover missing sequence entries, mixed sessions, candidate event order and
portable log line endings.

## Not executed

Other CoppeliaSim versions, operating systems and graphics drivers were not
tested. One live scenario and the headless tests do not establish correctness
for all parameter combinations or physical motion.

No physical robots, sensor faults, distributed clocks, concurrent controller
processes or equivalence proof against the students' P model were tested.
The scenarios and policy comparison are demonstrations, not exhaustive evidence.
