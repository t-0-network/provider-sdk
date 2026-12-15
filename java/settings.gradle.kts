pluginManagement {
    repositories {
        mavenCentral()
        gradlePluginPortal()
    }
}

rootProject.name = "provider-sdk-java"

include("sdk")
include("starter-template")
project(":starter-template").projectDir = file("starter/template")
