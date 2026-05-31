pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "Ozerly"
include(":app")
include(":feature:auth")
include(":feature:vault")
include(":feature:capture")
include(":feature:ask")
include(":feature:proactive")
include(":core:ui")
include(":core:network")
include(":core:util")
include(":core:database")
include(":core:upload")
