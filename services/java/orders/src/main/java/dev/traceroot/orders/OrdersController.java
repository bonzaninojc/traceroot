package dev.traceroot.orders;
import dev.traceroot.common.Downstream;
import java.util.Map;
import java.util.UUID;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.client.RestClient;
@RestController
public class OrdersController {
 private final RestClient payments;
 public OrdersController(@Value("${payments.url:http://payments:8080}") String url) { payments=Downstream.client(url, 2500); }
 @PostMapping("/orders") @ResponseStatus(HttpStatus.CREATED)
 public Map<String,String> order() {
  Downstream.post(payments, "/payments");
  String id=UUID.randomUUID().toString();
  LoggerFactory.getLogger(getClass()).info("order_created order_id={}", id);
  return Map.of("orderId",id,"status","confirmed","data","synthetic");
 }
}
