#include <windows.h>
#include <string>

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int) {
    wchar_t file[32768];
    const DWORD length = GetModuleFileNameW(nullptr, file, ARRAYSIZE(file));
    if (length == 0 || length == ARRAYSIZE(file)) return 1;
    std::wstring dir(file, length);
    dir.resize(dir.find_last_of(L"\\/"));
    const auto exe = dir + L"\\runtime\\pythonw.exe";
    std::wstring cmd = L"\"" + exe + L"\" -B \"" + dir + L"\\launcher\\launcher.py\"";
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    PROCESS_INFORMATION process{};
    if (!CreateProcessW(exe.c_str(), cmd.data(), nullptr, nullptr, FALSE, 0, nullptr,
                        dir.c_str(), &si, &process)) {
        MessageBoxW(nullptr, L"Extract the complete ZIP before launching.", L"Sonic Shuffle", MB_ICONERROR);
        return 1;
    }
    CloseHandle(process.hThread);
    DWORD status = 1;
    if (WaitForSingleObject(process.hProcess, INFINITE) == WAIT_OBJECT_0)
        GetExitCodeProcess(process.hProcess, &status);
    CloseHandle(process.hProcess);
    return static_cast<int>(status);
}
