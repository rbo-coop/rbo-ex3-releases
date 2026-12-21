/*
 * Native Win32 GUI launcher for RBO EX3 (no console window).
 * Placed at the root of the Windows package as "RBO EX3.exe".
 * Links only: user32, shell32.
 */
#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <wchar.h>

static int file_exists(const wchar_t *path) {
    DWORD a = GetFileAttributesW(path);
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

static int run_proc(const wchar_t *cmdline, const wchar_t *cwd, int hide, HANDLE log_handle, DWORD *out_code) {
    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof(si));
    ZeroMemory(&pi, sizeof(pi));
    si.cb = sizeof(si);
    if (log_handle && log_handle != INVALID_HANDLE_VALUE) {
        si.dwFlags |= STARTF_USESTDHANDLES;
        si.hStdOutput = log_handle;
        si.hStdError = log_handle;
        si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
    }
    si.dwFlags |= STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_SHOWNORMAL;
    wchar_t buf[4096];
    wcsncpy(buf, cmdline, 4095);
    buf[4095] = 0;
    DWORD flags = hide ? CREATE_NO_WINDOW : 0;
    AllowSetForegroundWindow(ASFW_ANY);
    if (!CreateProcessW(NULL, buf, NULL, NULL,
                        (log_handle && log_handle != INVALID_HANDLE_VALUE) ? TRUE : FALSE,
                        flags, NULL, cwd, &si, &pi)) {
        return 0;
    }
    AllowSetForegroundWindow(pi.dwProcessId);
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD rc = 0;
    GetExitCodeProcess(pi.hProcess, &rc);
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    if (out_code) *out_code = rc;
    return 1;
}

static int has_game_files(const wchar_t *root) {
    wchar_t p[MAX_PATH];
    const wchar_t *rels[] = { L"Game\\RBO_Ex3.exe", L"RBO_Ex3.exe", L"outputs\\RBO_Ex3.exe" };
    for (int i = 0; i < 3; i++) {
        _snwprintf(p, MAX_PATH, L"%ls\\%ls", root, rels[i]);
        p[MAX_PATH - 1] = 0;
        if (file_exists(p)) return 1;
    }
    wchar_t env[MAX_PATH];
    if (GetEnvironmentVariableW(L"RBO_GAME_DIR", env, MAX_PATH) > 0) {
        _snwprintf(p, MAX_PATH, L"%ls\\RBO_Ex3.exe", env);
        p[MAX_PATH - 1] = 0;
        if (file_exists(p)) return 1;
    }
    return 0;
}

int WINAPI wWinMain(HINSTANCE hi, HINSTANCE prev, LPWSTR args, int show) {
    (void)hi; (void)prev; (void)args; (void)show;

    HANDLE single_inst = CreateMutexW(NULL, TRUE, L"Local\\RBO_EX3_Launcher_SingleInstance");
    if (single_inst && GetLastError() == ERROR_ALREADY_EXISTS) {
        CloseHandle(single_inst);
        return 0;
    }

    wchar_t exe_path[MAX_PATH], root[MAX_PATH];
    DWORD n = GetModuleFileNameW(NULL, exe_path, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return 1;
    wcscpy(root, exe_path);
    wchar_t *slash = wcsrchr(root, L'\\');
    if (slash) *slash = 0;
    SetCurrentDirectoryW(root);

    wchar_t py[MAX_PATH], dll[MAX_PATH];
    _snwprintf(py, MAX_PATH, L"%ls\\work\\lanenv\\Scripts\\python.exe", root);
    _snwprintf(dll, MAX_PATH, L"%ls\\work\\ex3window.dll", root);

    /* First-time setup if virtualenv or DLL is missing */
    if (!file_exists(py) || !file_exists(dll)) {
        DWORD test_rc = 1;
        int has_py = run_proc(L"cmd.exe /c where py >nul 2>&1 || where python >nul 2>&1", root, 1, NULL, &test_rc) && test_rc == 0;
        if (!has_py) {
            int ans = MessageBoxW(NULL,
                L"Python 3.11+ (64-bit) is required once to run RBO EX3.\n\nOpen the Python download page now?",
                L"RBO EX3 — Setup", MB_YESNO | MB_ICONINFORMATION);
            if (ans == IDYES) {
                ShellExecuteW(NULL, L"open", L"https://www.python.org/downloads/windows/", NULL, NULL, SW_SHOWNORMAL);
            }
            return 1;
        }
        int ans = MessageBoxW(NULL,
            L"First-time setup will install the required Python packages into this folder.\n\nContinue?",
            L"RBO EX3 — Setup", MB_OKCANCEL | MB_ICONINFORMATION);
        if (ans != IDOK) return 0;
        wchar_t setup_cmd[MAX_PATH + 64];
        _snwprintf(setup_cmd, MAX_PATH + 64, L"cmd.exe /c \"\"%ls\\outputs\\Setup RBO EX3 (Windows).bat\"\"", root);
        DWORD s_rc = 1;
        run_proc(setup_cmd, root, 0, NULL, &s_rc);
        if (!file_exists(py) || !file_exists(dll)) return 1;
    }

    /* Check original game files */
    if (!has_game_files(root)) {
        wchar_t game_dir[MAX_PATH];
        _snwprintf(game_dir, MAX_PATH, L"%ls\\Game", root);
        CreateDirectoryW(game_dir, NULL);
        MessageBoxW(NULL,
            L"Copy your original RBO_Ex3.exe and DATA folder into the \"Game\" folder, then open RBO EX3.exe again.",
            L"RBO EX3 — Game Files Needed", MB_OK | MB_ICONINFORMATION);
        ShellExecuteW(NULL, L"open", game_dir, NULL, NULL, SW_SHOWNORMAL);
        return 0;
    }

    /* Auto-update check */
    wchar_t skip[16] = L"";
    GetEnvironmentVariableW(L"RBO_SKIP_UPDATE", skip, 16);
    if (wcscmp(skip, L"1") != 0) {
        wchar_t upd_cmd[MAX_PATH * 3 + 128];
        _snwprintf(upd_cmd, MAX_PATH * 3 + 128,
                   L"\"%ls\" \"%ls\\outputs\\Native Source\\updater.py\" --relaunch \"%ls\"",
                   py, root, exe_path);
        DWORD u_rc = 0;
        if (run_proc(upd_cmd, root, 1, NULL, &u_rc) && u_rc == 43) {
            if (single_inst) CloseHandle(single_inst);
            return 0;
        }
    }

    /* Prepare log file */
    wchar_t work_dir[MAX_PATH], lan_dir[MAX_PATH], log_path[MAX_PATH];
    _snwprintf(work_dir, MAX_PATH, L"%ls\\work", root);
    _snwprintf(lan_dir, MAX_PATH, L"%ls\\work\\lan60", root);
    _snwprintf(log_path, MAX_PATH, L"%ls\\work\\live-session.log", root);
    CreateDirectoryW(work_dir, NULL);
    CreateDirectoryW(lan_dir, NULL);

    SECURITY_ATTRIBUTES sa;
    sa.nLength = sizeof(sa);
    sa.lpSecurityDescriptor = NULL;
    sa.bInheritHandle = TRUE;
    HANDLE log_h = CreateFileW(log_path, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                               &sa, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);

    SetEnvironmentVariableW(L"EX3_LIVE", L"play");
    SetEnvironmentVariableW(L"PYTHONOPTIMIZE", NULL);
    SetEnvironmentVariableW(L"LAN_RETURN_TITLE", NULL);

    int mode = 10;
    wchar_t m_env[16] = L"";
    if (GetEnvironmentVariableW(L"RBO_LAUNCH_MODE", m_env, 16) > 0) {
        mode = _wtoi(m_env);
        if (mode != 11 && mode != 12) mode = 10;
    }

    DWORD rc = 0;
    int no_standby = 0;
    for (;;) {
        wchar_t cmd[MAX_PATH * 2 + 128];
        if (mode == 11) {
            SetEnvironmentVariableW(L"RBO_ONLINE_MODE", L"lan");
            _snwprintf(cmd, MAX_PATH * 2 + 128, L"\"%ls\" -u -m online.host", py);
        } else if (mode == 12) {
            SetEnvironmentVariableW(L"RBO_ONLINE_MODE", L"online");
            _snwprintf(cmd, MAX_PATH * 2 + 128, L"\"%ls\" -u -m online.host --online", py);
        } else {
            SetEnvironmentVariableW(L"RBO_ONLINE_MODE", NULL);
            if (!no_standby) {
                _snwprintf(cmd, MAX_PATH * 2 + 128, L"\"%ls\" -u -m online.host --standby", py);
            } else {
                _snwprintf(cmd, MAX_PATH * 2 + 128, L"\"%ls\" -u \"%ls\\outputs\\Native Source\\ex3host.py\"", py, root);
            }
        }
        if (!run_proc(cmd, root, 1, log_h, &rc)) {
            MessageBoxW(NULL, L"Could not start Python.", L"RBO EX3 — Error", MB_OK | MB_ICONERROR);
            rc = 1;
            break;
        }
        if (rc == 77 && mode == 10 && !no_standby) { no_standby = 1; continue; }
        if (rc == 73) { SetEnvironmentVariableW(L"LAN_RETURN_TITLE", L"1"); continue; }
        if (rc == 74) { mode = 11; SetEnvironmentVariableW(L"LAN_RETURN_TITLE", NULL); continue; }
        if (rc == 75) { mode = 12; SetEnvironmentVariableW(L"LAN_RETURN_TITLE", NULL); continue; }
        if (rc == 76) { mode = 10; SetEnvironmentVariableW(L"LAN_RETURN_TITLE", NULL); continue; }
        break;
    }

    if (log_h != INVALID_HANDLE_VALUE) CloseHandle(log_h);
    if (rc != 0) {
        MessageBoxW(NULL,
            L"RBO EX3 exited with an error.\nSee work\\live-session.log for details.",
            L"RBO EX3", MB_OK | MB_ICONERROR);
    }
    return (int)rc;
}
