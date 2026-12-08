package dev.traceroot.common;
import org.junit.jupiter.api.Test;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.server.ResponseStatusException;
import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.test.web.client.response.MockRestResponseCreators.*;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.*;
class DownstreamTest {
 @Test void success() {
  var builder=RestClient.builder().baseUrl("http://dependency");
  var server=MockRestServiceServer.bindTo(builder).build();
  server.expect(requestTo("http://dependency/payments")).andRespond(withSuccess());
  assertDoesNotThrow(()->Downstream.post(builder.build(),"/payments")); server.verify();
 }
 @Test void mapsUpstreamError() {
  var builder=RestClient.builder().baseUrl("http://dependency");
  var server=MockRestServiceServer.bindTo(builder).build();
  server.expect(anything()).andRespond(withServerError());
  var ex=assertThrows(ResponseStatusException.class,()->Downstream.post(builder.build(),"/payments"));
  assertEquals(502,ex.getStatusCode().value()); server.verify();
 }
 @Test void mapsTransportFailure() {
  var builder=RestClient.builder().baseUrl("http://dependency");
  var server=MockRestServiceServer.bindTo(builder).build();
  server.expect(anything()).andRespond(request->{throw new ResourceAccessException("timeout");});
  var ex=assertThrows(ResponseStatusException.class,()->Downstream.post(builder.build(),"/payments"));
  assertEquals(504,ex.getStatusCode().value()); server.verify();
 }
}
