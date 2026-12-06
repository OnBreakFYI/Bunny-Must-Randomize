#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <wchar.h>
#include <stdio.h>

/* Windowless bootstrap; the bundled interpreter is private to this package. */
int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR args, int show) {
    wchar_t root[32768], python[32768], script[32768], command[65536];
    DWORD count = GetModuleFileNameW(NULL, root, 32768);
    if (!count || count >= 32768) return 1;
    wchar_t *slash = wcsrchr(root, L'\\');
    if (!slash) return 1;
    *slash = 0;
    if (swprintf(python, 32768, L"%ls\\App\\Python\\pythonw.exe", root) < 0 ||
        swprintf(script, 32768, L"%ls\\App\\start_launcher.pyw", root) < 0 ||
        swprintf(command, 65536, L"\"%ls\" -I -B \"%ls\"", python, script) < 0) return 1;
    SetEnvironmentVariableW(L"PYTHONDONTWRITEBYTECODE", L"1");
    STARTUPINFOW startup = {0}; startup.cb = sizeof(startup);
    PROCESS_INFORMATION process = {0};
    if (GetFileAttributesW(script) == INVALID_FILE_ATTRIBUTES ||
        !CreateProcessW(python, command, NULL, NULL, FALSE, CREATE_NO_WINDOW,
                        NULL, root, &startup, &process)) {
        MessageBoxW(NULL, L"The bundled launcher could not start. Extract the complete ZIP "
                    L"into a writable folder, keeping the App folder beside this EXE.",
                    L"Bunny Must Die Randomizer", MB_OK | MB_ICONERROR);
        return 1;
    }
    CloseHandle(process.hThread); CloseHandle(process.hProcess);
    return 0;
}
