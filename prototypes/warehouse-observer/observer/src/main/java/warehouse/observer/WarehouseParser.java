package warehouse.observer;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import pobserve.commons.Parser;
import pobserve.commons.PObserveEvent;
import pobserve.runtime.events.PEvent;
import warehouse.observer.spec.PEvents;
import warehouse.observer.spec.PTypes;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.Set;
import java.util.stream.Stream;

/** Stateless conversion. Whole-file ordering is validated before monitoring. */
public class WarehouseParser implements Parser<PEvent<?>> {
    private final ObjectMapper mapper = new ObjectMapper();
    private final Set<String> auxiliary = Set.of("CONFIG", "REQUEST", "GRANT", "RELEASE", "PREEMPT",
            "PREPARE", "ACK", "HUMAN_AUTHORIZED", "RETURNED");

    @Override
    public Stream<PObserveEvent<PEvent<?>>> apply(Object input) {
        String line = String.valueOf(input);
        try {
            JsonNode n = mapper.readTree(line);
            PEvent<?> event = switch (text(n, "event")) {
                case "ZONE_ENTERED" -> new PEvents.eZoneEntered(place(n));
                case "ZONE_LEFT" -> new PEvents.eZoneLeft(place(n));
                case "BAY_ENTERED" -> new PEvents.eBayEntered(place(n));
                case "BAY_LEFT" -> new PEvents.eBayLeft(place(n));
                case "HUMAN_ENTERED" -> new PEvents.eHumanEntered(number(n, "zone"));
                case "HUMAN_LEFT" -> new PEvents.eHumanLeft(number(n, "zone"));
                case "NORM_COMMITTED" -> new PEvents.eNormCommitted(bool(n, "closed"));
                case "TASK_CREATED" -> new PEvents.eTaskCreated(task(n));
                case "DUE_UPDATED" -> new PEvents.eDueUpdated(task(n));
                case "DELAY" -> new PEvents.eDelay(new PTypes.PTuple_id_cause(number(n, "taskId"), cause(text(n, "cause"))));
                case "EXPIRED" -> new PEvents.eExpired(number(n, "taskId"));
                case "SANCTION" -> new PEvents.eSanction(number(n, "taskId"));
                case "DELIVERED" -> new PEvents.eDelivered(number(n, "taskId"));
                case "EXCUSED" -> new PEvents.eExcused(number(n, "taskId"));
                case "ABANDON" -> new PEvents.eAbandon(number(n, "taskId"));
                case "TICK" -> new PEvents.eTick(number(n, "tick"));
                case "ADAPT_START" -> new PEvents.eAdaptStart(new PTypes.PTuple_id_tick(number(n, "adaptationId"), number(n, "tick")));
                case "ADAPT_END" -> new PEvents.eAdaptEnd(number(n, "adaptationId"));
                case "ADAPT_ABORT" -> new PEvents.eAdaptAbort(number(n, "adaptationId"));
                case "RUN_END" -> new PEvents.eRunEnd(bool(n, "complete"));
                default -> {
                    if (!auxiliary.contains(text(n, "event"))) throw new IllegalArgumentException("Unknown event");
                    yield null;
                }
            };
            if (event == null) return Stream.empty();
            String key = text(n, "warehouse") + "/" + text(n, "run");
            // The collector's sequence is the explicit ordering clock. simTime
            // remains in the source line; deadline monitors use TICK payloads.
            Instant order = Instant.EPOCH.plusNanos(number(n, "seq"));
            return Stream.of(new PObserveEvent<>(key, order, event, line));
        } catch (IOException exc) {
            throw new IllegalArgumentException("Invalid JSON log line", exc);
        }
    }

    private PTypes.PTuple_robot_zone place(JsonNode n) {
        long z = number(n, "zone");
        if (z < 0 || z > 2) throw new IllegalArgumentException("Zone outside 0..2");
        return new PTypes.PTuple_robot_zone(number(n, "robotId"), z);
    }

    private PTypes.PTuple_id_due task(JsonNode n) {
        return new PTypes.PTuple_id_due(number(n, "taskId"), number(n, "dueTick"));
    }

    private int cause(String value) {
        return switch (value) {
            case "CLOSED" -> 0; case "EVACUATED" -> 1; case "DIRECTION" -> 2;
            case "OCCUPIED" -> 3; case "OUTRANKED" -> 4;
            default -> throw new IllegalArgumentException("Unknown cause " + value);
        };
    }

    private static long number(JsonNode n, String field) {
        if (!n.has(field) || !n.get(field).isIntegralNumber() || !n.get(field).canConvertToLong())
            throw new IllegalArgumentException("Expected integer " + field);
        return n.get(field).longValue();
    }

    private static boolean bool(JsonNode n, String field) {
        if (!n.has(field) || !n.get(field).isBoolean()) throw new IllegalArgumentException("Expected boolean " + field);
        return n.get(field).booleanValue();
    }

    private static String text(JsonNode n, String field) {
        if (!n.has(field) || !n.get(field).isTextual() || n.get(field).textValue().isEmpty())
            throw new IllegalArgumentException("Expected nonempty text " + field);
        return n.get(field).textValue();
    }

    /** Validate one complete or truncated session. Returns its declared completeness. */
    public static boolean validateFile(Path path) throws IOException {
        WarehouseParser parser = new WarehouseParser();
        String key = null;
        long seq = 0;
        double previous = -1;
        boolean ended = false, complete = false;
        for (String line : Files.readAllLines(path)) {
            if (line.isBlank()) continue;
            if (ended) throw new IllegalArgumentException("Events after RUN_END");
            JsonNode n = parser.mapper.readTree(line);
            if (number(n, "schema") != 1) throw new IllegalArgumentException("Unsupported schema");
            String current = text(n, "warehouse") + "/" + text(n, "run");
            if (key == null) key = current;
            if (!key.equals(current) || number(n, "seq") != ++seq)
                throw new IllegalArgumentException("One session and contiguous sequence numbers are required");
            if (!n.has("simTime") || !n.get("simTime").isNumber()) throw new IllegalArgumentException("Missing simTime");
            double now = n.get("simTime").doubleValue();
            if (!Double.isFinite(now) || now < 0 || now < previous) throw new IllegalArgumentException("Invalid simulation time");
            previous = now;
            for (String field : new String[]{"robotId", "taskId", "adaptationId"}) {
                if (n.has(field) && number(n, field) <= 0) throw new IllegalArgumentException("Invalid " + field);
            }
            if (n.has("zone") && (number(n, "zone") < 0 || number(n, "zone") > 2)) throw new IllegalArgumentException("Zone outside 0..2");
            if ((seq == 1) != text(n, "event").equals("CONFIG")) throw new IllegalArgumentException("CONFIG must be first and unique");
            parser.apply(line).close(); // validates payloads even for monitors not selected
            if (text(n, "event").equals("RUN_END")) {
                ended = true;
                complete = bool(n, "complete");
            }
        }
        if (seq == 0) throw new IllegalArgumentException("Empty log");
        return ended && complete;
    }
}
