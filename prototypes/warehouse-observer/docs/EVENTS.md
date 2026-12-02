# Event contract

One JSON object per line, UTF-8 with LF endings. Every line contains:

| Field | Meaning |
| --- | --- |
| `schema` | Contract version, currently 1 |
| `warehouse`, `run` | Nonempty session identity; one session per file |
| `seq` | Collector-owned contiguous order starting at 1 |
| `simTime` | Nondecreasing simulation time in seconds |
| `event` | A supported event name |

PObserve uses `warehouse/run` as its partition key. The parser converts `seq`
to an ordering timestamp (`Instant.EPOCH.plusNanos(seq)`). This is deliberately
an **ordering clock**, not a UTC event time. Simulation time is preserved in
the source line; bounded monitors read explicit `TICK` payloads. This contract
assumes a single collector; merging independently clocked sources requires a
new ordering contract, not sorting arbitrary files by sequence number.

## Events consumed by generated P monitors

| JSON event | Payload fields | P event |
| --- | --- | --- |
| `ZONE_ENTERED`, `ZONE_LEFT` | `robotId`, `zone` | `eZoneEntered`, `eZoneLeft` |
| `BAY_ENTERED`, `BAY_LEFT` | `robotId`, `zone` | `eBayEntered`, `eBayLeft` |
| `HUMAN_ENTERED`, `HUMAN_LEFT` | `zone` | `eHumanEntered`, `eHumanLeft` |
| `NORM_COMMITTED` | `closed`, `adaptationId` | `eNormCommitted` (closed flag) |
| `TASK_CREATED`, `DUE_UPDATED` | `taskId`, `dueTick` | `eTaskCreated`, `eDueUpdated` |
| `DELAY` | `taskId`, `cause` | `eDelay` |
| `EXPIRED`, `SANCTION`, `DELIVERED`, `EXCUSED`, `ABANDON` | `taskId` | matching P event |
| `ADAPT_START` | `adaptationId`, `tick` | `eAdaptStart` |
| `ADAPT_END`, `ADAPT_ABORT` | `adaptationId` | `eAdaptEnd`, `eAdaptAbort` |
| `TICK` | `tick` | `eTick` |
| `RUN_END` | `complete` | `eRunEnd` |

`CONFIG` must be first and unique. `REQUEST`, `GRANT`, `RELEASE`, `PREEMPT`,
`PREPARE`, `ACK`, `HUMAN_AUTHORIZED` and `RETURNED` are retained as explanatory
records but are not consumed by the present generated P monitors. Unknown
event names are errors; the parser does not silently discard a misspelled event.

## Semantic rules

- Zone/bay entries and exits are based on the full axis-aligned footprint.
  Grants reserve access; they are not a physical-entry event.
- A robot can intersect two adjacent zones while crossing. It must hold both
  reservations until it has fully cleared the prior zone.
- `SANCTION` is applied by the executable prototype's manager: it cancels the
  task, increments infractions and puts the robot into cooldown/return behavior.
- `EXCUSED` disables the deadline sanction for this task, but the delivery may
  subsequently complete; delivery and excusal counts may overlap.
- `DELAY` is classified as CLOSED, EVACUATED or DIRECTION (regulation), or
  OCCUPIED or OUTRANKED (traffic). DIRECTION is accepted for future imported
  direction-guard events; this controller does not implement E6.
- A delay is associated only while the task's attribution window is open.
  Expiration, delivery, excusal or abandonment closes that window. The monitor
  cannot reconstruct an earlier event that was recorded after the window closed.
- Bounds are one grace tick for unresolved task outcomes and ten ticks for an
  adaptation. They are prototype parameters encoded in P and Python, not
  measurements or universal physical limits. Update both implementations and
  their tests if changing the contract.
- `ADAPT_END`/`ADAPT_ABORT` must identify the pending adaptation. A different
  id never terminates the pending measurement.
- `RUN_END complete=true` asserts that the run settled, not merely that writing
  stopped. Remaining tasks/resources/adaptations invalidate that assertion.

The JSON validators check the envelope and relevant payload types. The monitors
check trace consistency and properties; they do not certify that a sensor or
logger reported reality correctly. Losing a line without resequencing produces
an explicit sequence-gap error.
