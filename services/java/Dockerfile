FROM maven:3.9.11-eclipse-temurin-21 AS build
WORKDIR /build
COPY services/java/ .
RUN mvn -B -ntp verify && mvn -B -ntp org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy -Dartifact=io.opentelemetry.javaagent:opentelemetry-javaagent:2.21.0 -DoutputDirectory=/agent
FROM eclipse-temurin:21.0.9_10-jre
ARG SERVICE
WORKDIR /app
COPY --from=build /build/${SERVICE}/target/${SERVICE}-0.1.0.jar /app/app.jar
COPY --from=build /agent/opentelemetry-javaagent-2.21.0.jar /app/otel.jar
ENV JAVA_TOOL_OPTIONS="-XX:MaxRAMPercentage=65 -javaagent:/app/otel.jar"
ENTRYPOINT ["java","-jar","/app/app.jar"]
