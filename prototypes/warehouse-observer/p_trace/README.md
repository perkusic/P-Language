# Replaying the students' original P model

The 17 `.p`/`.pproj` files under `model/` are unchanged copies from
MateusPincho/P-Language revision `166f6f28a2f716239ab59ca0b4195ef5b2f8bc57`.
`provenance.json` lists every source SHA-256. No fixes or tracing statements
were inserted in the student machines, monitors or test harnesses.

`tools/p_trace.py --rebuild` verifies those hashes, compiles the model with P
3.1.0.0 into a separate artifact directory, runs the five cases, and converts
their native PChecker JSON into snapshots. Successful schedules use verbose
JSON; failures use the checker counterexample and include its `.schedule`.

Each example includes `raw.trace.json`, `timeline.json`, the checker output,
summary, and an offline HTML viewer. Every frame retains a one-based raw-record
index, record kind and original payload. The runtime refuses a timeline that
cannot be reproduced by converting its raw trace again. Assertions are terminal:
the renderer never adds recovery, retreat, delivery or a successful ending.

## Event mapping

| P record | Interpretation |
| --- | --- |
| Send `eTaskAssigned` | Task/robot identity, origin, destination and assignment |
| Announce `eZoneEntered` / `eZoneLeft` | Model zone occupancy changes |
| Announce `eBayEntered` / `eBayLeft` | Model side-bay occupancy changes |
| Announce `eHumanEnter` | Human is inside Zone 1 |
| Send `eHumanExit` | Human left, as specified by HumanPicker.p |
| Dequeue `eNormChange` at a zone controller | That controller installs the version; sending it is not installation |
| Dequeue `eTick` at ObligationManager | Manager logical tick, independent of animation duration |
| Send `eArrived` | Destination station, using the original task's destination |
| Send `eReturned` | Return reported; no station is invented if no spatial evidence specifies it |
| Monitor observation immediately before assertion | Preserved and labeled if the assertion interrupted send before its send record |
| `AssertionFailure` | Stop at the original property violation |

Machine identities are inferred from explicit robot/zone fields in requests,
assignments and acknowledgements, never from machine creation order. Monitor
callbacks are not duplicated as additional physical transitions. Raw `null`
payloads are kept verbatim; the verbose/replay logger can represent no payload
as JSON null instead of the string `"null"`.

Initial station positions are drawing coordinates derived from task origins.
After a leave announcement and before a new spatial announcement, the location
is unknown: the drawing holds the previous position and the HTML viewer shows
`?`. No next bay or zone is inferred from priority or a preemption request.

In these three baseline configurations, V2 locks only Zone 1. Norm version and
occupancy are displayed separately. Side-bay capacity is not added by the
renderer. The viewer can display shared bays instead of changing the execution.

## Scope

This is playback of selected model executions, not an interactive controller
generated for physical robots. Camera coordinates, interpolated travel and wall
time are presentation choices. They are not P model steps, physical measurements,
or traces validated by the separate prototype PObserve contract.

The normal samples have zero checker bugs for the individual executed schedules.
They do not prove correctness for all schedules. The unsafe and fairness samples
are counterexamples, explicitly identified as such in the viewer and simulator.

Run the conversion tests and JavaScript control unit checks:

```text
python -m unittest discover -s trace_tests -v
node trace_tests/viewer_smoke.cjs
```

The JavaScript check uses a stub drawing surface. It is not a real browser visual
or accessibility test. Browser preview of local files was blocked by the tool's
URL policy; the restriction was not bypassed.
