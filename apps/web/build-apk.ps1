# Rebuild the Medone Android app (debug APK) after any frontend change.
#   powershell -ExecutionPolicy Bypass -File apps\web\build-apk.ps1
# Android Studio's bundled Java 25 is too new for Gradle 8.14, so use Java 23 (Corretto).
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:JAVA_HOME = "$env:USERPROFILE\.jdks\corretto-23.0.2"
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
npm run android:build
Push-Location android
.\gradlew.bat assembleDebug
Pop-Location
Copy-Item android\app\build\outputs\apk\debug\app-debug.apk "$env:USERPROFILE\Downloads\Medone-debug.apk" -Force
Write-Host "APK ready: $env:USERPROFILE\Downloads\Medone-debug.apk"
