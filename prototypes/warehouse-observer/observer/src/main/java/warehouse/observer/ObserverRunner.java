package warehouse.observer;

import pobserve.junit.PObserveJUnitSpecConfig;
import pobserve.junit.PObserveLogFileBaseTest;
import warehouse.observer.spec.PMachines;
import java.nio.file.Files;
import java.nio.file.Path;

/** Uses PObserve's published Java monitoring engine, also available through JUnit. */
public class ObserverRunner {
    @PObserveJUnitSpecConfig(parser=WarehouseParser.class, monitors={
            PMachines.WarehouseSafety.Supplier.class,
            PMachines.WarehouseTasks.Supplier.class,
            PMachines.WarehouseProgress.Supplier.class})
    public static class Safety extends PObserveLogFileBaseTest { }

    @PObserveJUnitSpecConfig(parser=WarehouseParser.class,
            monitors={PMachines.RegulationFairness.Supplier.class})
    public static class Regulation extends PObserveLogFileBaseTest { }

    @PObserveJUnitSpecConfig(parser=WarehouseParser.class,
            monitors={PMachines.TrafficFairness.Supplier.class})
    public static class Traffic extends PObserveLogFileBaseTest { }

    public static boolean run(Path path, String spec) throws Exception {
        boolean complete = WarehouseParser.validateFile(path);
        PObserveLogFileBaseTest runner = switch (spec) {
            case "safety" -> new Safety();
            case "regulation" -> new Regulation();
            case "traffic" -> new Traffic();
            default -> throw new IllegalArgumentException("Spec must be safety, regulation or traffic");
        };
        runner.setup();
        try (var input = Files.newInputStream(path)) { runner.runPObserveOnLogFile(input); }
        return complete;
    }
}
