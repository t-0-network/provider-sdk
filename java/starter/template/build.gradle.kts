plugins {
    java
    application
}

group = "network.t-0"
version = "1.0.0-SNAPSHOT"

// SDK Repository: "jitpack" (default) or "maven-central"
val sdkRepository = "jitpack"

repositories {
    mavenCentral()
    if (sdkRepository == "jitpack") {
        maven { url = uri("https://jitpack.io") }
    }
}

dependencies {
    // T-0 Network SDK
    implementation(
        if (sdkRepository == "jitpack") {
            "com.github.t-0-network:provider-sdk:+"
        } else {
            "network.t-0:provider-sdk-java:+"
        }
    )

    // dotenv for loading .env files
    implementation("io.github.cdimascio:dotenv-java:3.2.0")

    // Logging. jul-to-slf4j matches the SLF4J version logback-classic 1.6.5 uses,
    // so grpc-java's java.util.logging records follow the io.grpc level.
    implementation("ch.qos.logback:logback-classic:1.6.8")
    implementation("org.slf4j:jul-to-slf4j:2.0.20")

    testImplementation("org.junit.jupiter:junit-jupiter:6.1.3")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
}

java {
    sourceCompatibility = JavaVersion.VERSION_21
    targetCompatibility = JavaVersion.VERSION_21
}

application {
    mainClass.set("network.t0.provider.Main")
    applicationName = "provider"
}

tasks.withType<JavaCompile> {
    options.encoding = "UTF-8"
}

tasks.withType<Test> {
    useJUnitPlatform()
}

// Task to run the application
tasks.named<JavaExec>("run") {
    standardInput = System.`in`
}
