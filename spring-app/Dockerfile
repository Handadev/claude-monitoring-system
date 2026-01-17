# Build stage
FROM amazoncorretto:21-alpine AS builder

WORKDIR /app

# Gradle wrapper와 빌드 파일 복사
COPY gradlew .
COPY gradle gradle
COPY build.gradle .
COPY settings.gradle .

# 의존성 다운로드 (캐시 활용)
RUN ./gradlew dependencies --no-daemon

# 소스 코드 복사 및 빌드
COPY src src
RUN ./gradlew build -x test --no-daemon

# Runtime stage
FROM amazoncorretto:21-alpine

WORKDIR /app

# 로그 디렉토리 생성
RUN mkdir -p /var/log/app

# JAR 파일 복사
COPY --from=builder /app/build/libs/*.jar app.jar

# 헬스체크용 curl 설치
RUN apk add --no-cache curl

# 포트 노출
EXPOSE 8080

# 애플리케이션 실행
ENTRYPOINT ["java", "-jar", "app.jar"]
