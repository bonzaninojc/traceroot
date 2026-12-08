package dev.traceroot.payments;

import java.util.Map;
import org.springframework.stereotype.Component;

@Component
public class RoutingState {
    private String active = "primary";
    private String lastOperation = "initial";

    public synchronized String active() { return active; }
    public synchronized Map<String, String> snapshot() {
        return Map.of("provider", active, "lastOperation", lastOperation);
    }
    public synchronized Map<String, String> switchTo(String expected, String target, String operation) {
        if (lastOperation.equals(operation)) return snapshot();
        if (!active.equals(expected)) throw new IllegalStateException("Provider changed; proposal is stale");
        active = target;
        lastOperation = operation;
        return snapshot();
    }
}
