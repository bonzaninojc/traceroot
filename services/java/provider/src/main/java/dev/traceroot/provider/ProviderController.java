package dev.traceroot.provider;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.nio.file.Path;
import java.util.Map;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
@RestController
public class ProviderController {
 private final Path control;
 private final ObjectMapper json;
 public ProviderController(@Value("${lab.control-file:/lab/control/fault.json}") String path, ObjectMapper json) {
  this.control=Path.of(path); this.json=json;
 }
 @PostMapping("/{provider:primary|alternate}/charge")
 public Map<String,String> charge(@PathVariable String provider) throws InterruptedException {
  if (provider.equals("primary")) {
   // Controle privado do laboratório; nunca logar conteúdo ou expor endpoint de leitura.
   try {
    var config=json.readTree(control.toFile());
    long delay=config.path("delayMs").asLong(0);
    if(delay<0 || delay>5000) throw new IOException("Invalid control");
    Thread.sleep(delay);
    if(config.path("error").asBoolean(false)) {
     LoggerFactory.getLogger(getClass()).warn("charge_failed provider=primary");
     throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,"Provider unavailable");
    }
   } catch(IOException ex) {
    throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,"Provider unavailable");
   }
  }
  LoggerFactory.getLogger(getClass()).info("charge_authorized provider={}",provider);
  return Map.of("status","authorized","provider",provider);
 }
}
