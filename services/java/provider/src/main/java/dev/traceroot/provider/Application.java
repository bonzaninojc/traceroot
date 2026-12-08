package dev.traceroot.provider;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
@SpringBootApplication(scanBasePackages="dev.traceroot")
public class Application { public static void main(String[] args) { SpringApplication.run(Application.class, args); } }
