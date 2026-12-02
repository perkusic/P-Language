// Prototype observation vocabulary. See README for differences from the student model.
type tPlace = (robot: int, zone: int);
type tTask = (id: int, due: int);
type tDelay = (id: int, cause: int); // 0 CLOSED, 1 EVACUATED, 2 DIRECTION, 3 OCCUPIED, 4 OUTRANKED
type tAdapt = (id: int, tick: int);
event eZoneEntered: tPlace;
event eZoneLeft: tPlace;
event eBayEntered: tPlace;
event eBayLeft: tPlace;
event eHumanEntered: int;
event eHumanLeft: int;
event eNormCommitted: bool;
event eTaskCreated: tTask;
event eDueUpdated: tTask;
event eDelay: tDelay;
event eExpired: int;
event eSanction: int;
event eDelivered: int;
event eExcused: int;
event eAbandon: int;
event eTick: int;
event eAdaptStart: tAdapt;
event eAdaptEnd: int;
event eAdaptAbort: int;
event eRunEnd: bool;
