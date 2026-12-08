package dev.traceroot.common;
import java.time.Duration;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.web.client.*;
import org.springframework.web.server.ResponseStatusException;
public final class Downstream {
 private static final Logger log = LoggerFactory.getLogger(Downstream.class);
 private Downstream() {}
 public static RestClient client(String baseUrl, long timeoutMillis) {
  var factory = new JdkClientHttpRequestFactory();
  factory.setReadTimeout(Duration.ofMillis(timeoutMillis));
  return RestClient.builder().baseUrl(baseUrl).requestFactory(factory).build();
 }
 public static void post(RestClient client, String path) {
  try { client.post().uri(path).retrieve().toBodilessEntity(); }
  catch (ResourceAccessException ex) {
   log.warn("dependency_unavailable path={} category=transport_or_timeout", path);
   throw new ResponseStatusException(HttpStatus.GATEWAY_TIMEOUT, "Dependency unavailable");
  } catch (RestClientResponseException ex) {
   log.warn("dependency_error path={} upstream_status={}", path, ex.getStatusCode().value());
   throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "Dependency returned error");
  }
 }
}
