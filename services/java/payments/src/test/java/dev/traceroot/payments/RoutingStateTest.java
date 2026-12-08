package dev.traceroot.payments;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
class RoutingStateTest {
    @Test void switchesWithPreconditionAndDeduplicatesOperation() {
        var routing = new RoutingState();
        assertEquals("alternate", routing.switchTo("primary", "alternate", "abc").get("provider"));
        assertEquals("alternate", routing.switchTo("primary", "alternate", "abc").get("provider"));
        assertThrows(IllegalStateException.class, () -> routing.switchTo("primary", "alternate", "def"));
        assertEquals("primary", routing.switchTo("alternate", "primary", "ghi").get("provider"));
    }
}
