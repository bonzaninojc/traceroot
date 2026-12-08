package dev.traceroot.provider;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.nio.file.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.web.server.ResponseStatusException;
import static org.junit.jupiter.api.Assertions.*;
class ProviderControllerTest {
 @TempDir Path dir;
 ProviderController controller(String config) throws Exception {
  Path file=dir.resolve("fault.json"); Files.writeString(file,config);
  return new ProviderController(file.toString(),new ObjectMapper());
 }
 @Test void healthy() throws Exception {
  assertEquals("authorized",controller("{}").charge("primary").get("status"));
 }
 @Test void failureDoesNotAffectAlternate() throws Exception {
  var c=controller("{\"error\":true}");
  assertEquals(503,assertThrows(ResponseStatusException.class,()->c.charge("primary")).getStatusCode().value());
  assertEquals("authorized",c.charge("alternate").get("status"));
 }
 @Test void invalidConfigurationFailsClosed() throws Exception {
  var c=controller("{\"delayMs\":-1}");
  assertThrows(ResponseStatusException.class,()->c.charge("primary"));
 }
}
