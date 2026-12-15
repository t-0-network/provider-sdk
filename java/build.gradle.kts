plugins {
    java
}

allprojects {
    repositories {
        mavenCentral()
    }
}

subprojects {
    apply(plugin = "java")

    java {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    tasks.withType<JavaCompile> {
        options.encoding = "UTF-8"
    }

    tasks.withType<Test> {
        useJUnitPlatform()
    }
}

// The starter template depends on the published SDK, as a generated project does. Here it is built
// against the SDK in this tree.
project(":starter-template") {
    configurations.all {
        resolutionStrategy.dependencySubstitution {
            substitute(module("com.github.t-0-network:provider-sdk")).using(project(":sdk"))
        }
    }
}
