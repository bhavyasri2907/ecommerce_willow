# ============================================================================
# willow_be: Spring Boot backend image (Render, or any Docker host)
#   docker build -t willow-be .
#   docker run -p 8080:8080 -e DB_URL=... -e DB_USERNAME=... -e DB_PASSWORD=... willow-be
# All settings come from environment variables (see README "Deploying to Render").
# ============================================================================

# ---- 1. Build: Maven + Java 21 -------------------------------------------------
FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /app

# Download dependencies first, in their own layer, so code-only changes rebuild fast.
COPY pom.xml .
RUN mvn -B -q dependency:go-offline

COPY src ./src
# Tests run in development/CI; the image build only packages the app.
RUN mvn -B -q package -DskipTests \
    && cp target/*.jar app.jar

# ---- 2. Run: Java 21 runtime only ----------------------------------------------
FROM eclipse-temurin:21-jre
WORKDIR /app

# Don't run as root.
RUN useradd --system --create-home willow
USER willow

COPY --from=build /app/app.jar app.jar

# Render sets PORT; the app reads it (server.port=${PORT:8080}).
ENV PORT=8080
EXPOSE 8080

# Sized for small instances (Render free: 512 MB): use at most 75% of the container's memory.
ENV JAVA_OPTS="-XX:MaxRAMPercentage=75 -XX:+UseSerialGC -XX:TieredStopAtLevel=1 -Xss512k"

ENTRYPOINT ["sh", "-c", "exec java $JAVA_OPTS -jar app.jar"]
