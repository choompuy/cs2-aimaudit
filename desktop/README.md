# Windows desktop build

The desktop build starts the local FastAPI service and opens the React client in an embedded Microsoft Edge WebView2 window. It does not open an external browser.

## Build

From a Windows x64 machine with Python 3.13 and Node.js 24.22.1:

```powershell
.\tools\build_desktop.ps1
```

The script builds the Vite client, runs frontend checks, installs the desktop packaging dependencies and produces `dist\CS2-AimAudit.exe` as a PyInstaller one-file executable.

A manual GitHub Actions workflow is available at **Actions → Windows desktop build → Run workflow**.

## Runtime requirement

The executable is portable and does not require Python or Node.js on the target machine. It does require the Microsoft Edge WebView2 Evergreen Runtime. Windows 11 and many Windows 10 installations already have it; if it is missing, the app displays an error instead of silently opening an external browser. Install it from Microsoft's [WebView2 distribution page](https://developer.microsoft.com/microsoft-edge/webview2/).

User data remains outside the executable in the existing AimAudit data directory next to the executable (or the existing fallback data directory when that location is not writable). Updating the executable does not bundle or overwrite user demo files and caches.

The Streamlit entry point and `start.bat` remain available during migration. The desktop executable launches the React client only.
