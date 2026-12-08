package dev.traceroot.payments;
import dev.traceroot.common.Downstream;
import java.util.Map;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.client.RestClient;
@RestController
public class PaymentsController {
 private final RestClient provider;
 private final RoutingState routing;
 public PaymentsController(RestClient providerClient, RoutingState routing) { this.provider=providerClient; this.routing=routing; }
 @PostMapping("/payments")
 public Map<String,String> pay() {
  String active = routing.active();
  Downstream.post(provider,"/" + active + "/charge");
  LoggerFactory.getLogger(getClass()).info("payment_authorized provider={}", active);
  return Map.of("status","authorized");
 }
}
