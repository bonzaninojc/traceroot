package dev.traceroot.payments;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Map;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/internal/routing")
public class RoutingController {
    private final RoutingState routing;
    private final String key;
    public RoutingController(RoutingState routing, @Value("${lab.api-key:traceroot-local-lab}") String key) {
        this.routing = routing;
        this.key = key;
    }
    private void authorize(String supplied) {
        if (!MessageDigest.isEqual(key.getBytes(StandardCharsets.UTF_8), supplied.getBytes(StandardCharsets.UTF_8)))
            throw new ResponseStatusException(HttpStatus.FORBIDDEN);
    }
    @GetMapping
    public Map<String, String> status(@RequestHeader("X-Lab-Key") String supplied) {
        authorize(supplied);
        return routing.snapshot();
    }
    public record Switch(String expected, String target, String operationId) {}
    @PutMapping
    public Map<String, String> change(@RequestHeader("X-Lab-Key") String supplied, @RequestBody Switch request) {
        authorize(supplied);
        if (!java.util.Set.of("primary", "alternate").contains(request.target()) ||
            !java.util.Set.of("primary", "alternate").contains(request.expected()) ||
            request.target().equals(request.expected()) || request.operationId() == null ||
            !request.operationId().matches("[a-f0-9]{32}"))
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        try { return routing.switchTo(request.expected(), request.target(), request.operationId()); }
        catch (IllegalStateException ex) { throw new ResponseStatusException(HttpStatus.CONFLICT, ex.getMessage()); }
    }
}
