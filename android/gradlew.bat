@rem Gradle launcher для Diaspas (Windows).
@rem Полный стандартный gradlew не копируем - этот делает то же самое:
@rem находит java (JAVA_HOME или PATH) и зовёт GradleWrapperMain.
@if "%DEBUG%"=="" @echo off
setlocal
set DIR=%~dp0

if defined JAVA_HOME (
  set "JAVA_EXE=%JAVA_HOME%\bin\java.exe"
) else (
  set "JAVA_EXE=java.exe"
)

"%JAVA_EXE%" -version >nul 2>&1
if errorlevel 1 (
  echo ERROR: java not found. Set JAVA_HOME to a JDK 17-21 installation. 1>&2
  exit /b 1
)

"%JAVA_EXE%" %DEFAULT_JVM_OPTS% %JAVA_OPTS% %GRADLE_OPTS% ^
  -classpath "%DIR%gradle\wrapper\gradle-wrapper.jar" ^
  org.gradle.wrapper.GradleWrapperMain %*
exit /b %ERRORLEVEL%
