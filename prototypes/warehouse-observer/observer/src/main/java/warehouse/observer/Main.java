package warehouse.observer;

import java.nio.file.Path;
import pobserve.runtime.exceptions.PAssertionFailureException;

public class Main {
    public static void main(String[] args) {
        if (args.length < 1 || args.length > 2) {
            System.err.println("Usage: java -jar warehouse-observer-0.1.0.jar log.jsonl [safety|regulation|traffic]");
            System.exit(2);
        }
        try {
            String spec = args.length == 2 ? args[1] : "safety";
            boolean complete = ObserverRunner.run(Path.of(args[0]), spec);
            System.out.println(complete ? "PASS: no violation in the declared complete log" : "INCONCLUSIVE: log is not declared complete");
            if (!complete) System.exit(3);
        } catch (PAssertionFailureException exc) {
            System.err.println("PObserve violation/candidate: " + exc.getMessage());
            System.exit(1);
        } catch (Exception exc) {
            System.err.println("Input/tool error: " + exc);
            System.exit(2);
        }
    }
}
