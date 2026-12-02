package warehouse.observer;

import org.junit.jupiter.api.Test;
import pobserve.runtime.exceptions.PAssertionFailureException;
import java.nio.file.Path;
import static org.junit.jupiter.api.Assertions.*;

public class ObserverTest {
    Path sample(String name) { return Path.of("src/test/resources/samples/" + name + ".jsonl"); }

    @Test void baselineSafety() throws Exception { assertTrue(ObserverRunner.run(sample("baseline"), "safety")); }
    @Test void suspensionSafety() throws Exception { assertTrue(ObserverRunner.run(sample("suspend"), "safety")); }
    @Test void excusalPolicySafety() throws Exception { assertTrue(ObserverRunner.run(sample("excuse"), "safety")); }
    @Test void anExcusedDeliveryCanComplete() throws Exception { assertTrue(ObserverRunner.run(sample("excuse-short"), "safety")); }
    @Test void unsafeAuthorization() {
        var e = assertThrows(PAssertionFailureException.class, () -> ObserverRunner.run(sample("unsafe"), "safety"));
        assertTrue(e.getMessage().contains("LockoutBeforeEntry"), e.getMessage());
    }
    @Test void regulationCandidate() {
        var e = assertThrows(PAssertionFailureException.class, () -> ObserverRunner.run(sample("baseline"), "regulation"));
        assertTrue(e.getMessage().contains("F1_REGULATION"), e.getMessage());
    }
    @Test void trafficCandidate() {
        var e = assertThrows(PAssertionFailureException.class, () -> ObserverRunner.run(sample("baseline"), "traffic"));
        assertTrue(e.getMessage().contains("F1_TRAFFIC"), e.getMessage());
    }
    @Test void suspensionRemovesCandidatesInThisSample() throws Exception {
        assertTrue(ObserverRunner.run(sample("suspend"), "regulation"));
        assertTrue(ObserverRunner.run(sample("suspend"), "traffic"));
    }
    @Test void wrongAbort() {
        var e = assertThrows(PAssertionFailureException.class, () -> ObserverRunner.run(sample("wrong-abort"), "safety"));
        assertTrue(e.getMessage().contains("AdaptationCorrelation"), e.getMessage());
    }
    @Test void noExpiry() {
        var e = assertThrows(PAssertionFailureException.class, () -> ObserverRunner.run(sample("no-expiry"), "safety"));
        assertTrue(e.getMessage().contains("SanctionOnlyAfterExpiry"), e.getMessage());
    }
    @Test void truncatedRun() throws Exception { assertFalse(ObserverRunner.run(sample("pending"), "safety")); }
    @Test void missingSanctionWithLaterTicks() {
        var e = assertThrows(PAssertionFailureException.class, () -> ObserverRunner.run(sample("missing-sanction"), "safety"));
        assertTrue(e.getMessage().contains("TaskBoundedResponse"), e.getMessage());
    }
}
