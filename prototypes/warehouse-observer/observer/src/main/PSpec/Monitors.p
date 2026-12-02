spec WarehouseSafety observes eZoneEntered, eZoneLeft, eBayEntered, eBayLeft,
                              eHumanEntered, eHumanLeft, eNormCommitted, eRunEnd {
  var occupied: map[int, int];
  var bays: map[int, int];
  var human: bool;
  var closed: bool;
  start state Watching {
    on eZoneEntered do (p: tPlace) {
      assert !(p.zone in occupied), "ZoneMutualExclusion: zone already occupied";
      if (p.zone == 1) {
        assert !human, "NoRobotWithHuman: robot entered with human inside";
        assert !closed, "NoStaleAdmission: robot entered a committed closure";
      }
      occupied[p.zone] = p.robot;
    }
    on eZoneLeft do (p: tPlace) {
      assert p.zone in occupied && occupied[p.zone] == p.robot, "TraceConsistency: unmatched zone exit";
      occupied -= (p.zone);
    }
    on eBayEntered do (p: tPlace) {
      assert !(p.zone in bays), "BayCapacityOne: bay already occupied";
      bays[p.zone] = p.robot;
    }
    on eBayLeft do (p: tPlace) {
      assert p.zone in bays && bays[p.zone] == p.robot, "TraceConsistency: unmatched bay exit";
      bays -= (p.zone);
    }
    on eHumanEntered do (z: int) {
      assert z == 1 && !human, "TraceConsistency: expected one human in zone 1";
      assert !(1 in occupied), "NoRobotWithHuman: human entered an occupied zone";
      assert closed, "LockoutBeforeEntry: human entered without a committed closure";
      human = true;
    }
    on eHumanLeft do (z: int) {
      assert z == 1 && human, "TraceConsistency: unmatched human exit";
      human = false;
    }
    on eNormCommitted do (c: bool) {
      assert c || !human, "NoReopenWithHuman: reopening with human inside";
      closed = c;
    }
    on eRunEnd do (complete: bool) {
      if (complete) { assert !human && sizeof(occupied) == 0 && sizeof(bays) == 0,
        "ClosedRun: occupied resources at a declared complete end"; }
    }
  }
}

spec WarehouseTasks observes eTaskCreated, eExpired, eSanction, eDelivered, eExcused {
  var known: set[int];
  var expired: set[int];
  var sanctioned: set[int];
  var delivered: set[int];
  var excused: set[int];
  start state Watching {
    on eTaskCreated do (t: tTask) {
      assert !(t.id in known), "TaskIntegrity: reused task id";
      known += (t.id);
    }
    on eExpired do (id: int) {
      assert id in known && !(id in expired), "TaskIntegrity: unknown/duplicate expiry";
      expired += (id);
    }
    on eSanction do (id: int) {
      assert id in expired, "SanctionOnlyAfterExpiry: no prior expiry";
      assert !(id in delivered) && !(id in sanctioned) && !(id in excused), "NoDoubleOutcome: duplicate/conflicting sanction";
      sanctioned += (id);
    }
    on eDelivered do (id: int) {
      assert id in known && !(id in delivered) && !(id in sanctioned), "NoDoubleOutcome: duplicate/conflicting delivery";
      delivered += (id);
    }
    on eExcused do (id: int) {
      assert id in known && !(id in delivered) && !(id in sanctioned) && !(id in excused), "TaskIntegrity: conflicting excusal";
      excused += (id);
    }
  }
}

spec WarehouseProgress observes eTaskCreated, eDueUpdated, eSanction, eDelivered,
                                eExcused, eAdaptStart, eAdaptEnd, eAdaptAbort, eTick, eRunEnd {
  var tasks: map[int, int];
  var adaptations: map[int, int];
  var lastTick: int;
  start state Watching {
    on eTaskCreated do (t: tTask) { tasks[t.id] = t.due; }
    on eDueUpdated do (t: tTask) { assert t.id in tasks, "Due update for non-pending task"; tasks[t.id] = t.due; }
    on eSanction, eDelivered, eExcused do (id: int) { if (id in tasks) { tasks -= (id); } }
    on eAdaptStart do (a: tAdapt) {
      assert sizeof(adaptations) == 0, "AdaptationCorrelation: overlapping adaptations";
      adaptations[a.id] = a.tick;
    }
    on eAdaptEnd, eAdaptAbort do (id: int) {
      assert id in adaptations, "AdaptationCorrelation: outcome for another adaptation";
      adaptations -= (id);
    }
    on eTick do (now: int) {
      var id: int;
      assert now > lastTick, "TraceConsistency: non-increasing tick";
      lastTick = now;
      foreach (id in keys(tasks)) { assert now <= tasks[id] + 1, "TaskBoundedResponse: unresolved task past due+1"; }
      foreach (id in keys(adaptations)) { assert now - adaptations[id] <= 10, "AdaptationBoundedTime: adaptation exceeded 10 ticks"; }
    }
    on eRunEnd do (complete: bool) {
      if (complete) { assert sizeof(tasks) == 0 && sizeof(adaptations) == 0, "ClosedRun: pending obligation/adaptation at complete end"; }
    }
  }
}

// Candidate monitors. A delay/sanction association is not causal proof.
spec RegulationFairness observes eTaskCreated, eDelay, eExpired, eSanction, eDelivered, eExcused, eAbandon {
  var open: set[int]; var delayed: set[int]; var sanctioned: set[int];
  start state Watching {
    on eTaskCreated do (t: tTask) { open += (t.id); }
    on eDelay do (d: tDelay) { if (d.id in open && d.cause <= 2) { delayed += (d.id); Check(d.id); } }
    on eExpired, eDelivered, eExcused, eAbandon do (id: int) { if (id in open) { open -= (id); } }
    on eSanction do (id: int) { sanctioned += (id); Check(id); }
  }
  fun Check(id: int) { assert !(id in delayed && id in sanctioned), "F1_REGULATION: candidate sanction after regulation delay"; }
}
spec TrafficFairness observes eTaskCreated, eDelay, eExpired, eSanction, eDelivered, eExcused, eAbandon {
  var open: set[int]; var delayed: set[int]; var sanctioned: set[int];
  start state Watching {
    on eTaskCreated do (t: tTask) { open += (t.id); }
    on eDelay do (d: tDelay) { if (d.id in open && d.cause >= 3) { delayed += (d.id); Check(d.id); } }
    on eExpired, eDelivered, eExcused, eAbandon do (id: int) { if (id in open) { open -= (id); } }
    on eSanction do (id: int) { sanctioned += (id); Check(id); }
  }
  fun Check(id: int) { assert !(id in delayed && id in sanctioned), "F1_TRAFFIC: candidate sanction after traffic delay"; }
}
