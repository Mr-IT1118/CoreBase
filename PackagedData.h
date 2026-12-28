#pragma once
#include <fstream>
namespace corebase {
inline fs::path PackagedDatabase() {
    static const auto path = [] {
        wchar_t local[32768];
        DWORD n = GetEnvironmentVariableW(L"LOCALAPPDATA", local, 32768);
        if (!n || n >= 32768) throw std::runtime_error("LOCALAPPDATA unavailable");
        auto dir = fs::path(local) / L"CoreBase";
        fs::create_directories(dir);
        int id = 200;
        for (auto name : {L"hardware.db", L"collector.py", L"database.py",
             L"cpu_collector.py", L"crawler_bridge.py", L"amd_catalog.json",
             L"intel_catalog.json", L"nvidia_catalog.json"}) {
            ++id;
            auto target = dir / name;
            bool seed = id == 201;
            if (seed && fs::is_regular_file(target)) continue;
            auto res = FindResourceW(nullptr, MAKEINTRESOURCEW(id), MAKEINTRESOURCEW(10));
            auto data = res ? LoadResource(nullptr, res) : nullptr;
            auto bytes = data ? static_cast<const char*>(LockResource(data)) : nullptr;
            auto size = res ? SizeofResource(nullptr, res) : 0;
            if (!bytes || !size) throw std::runtime_error("Missing packaged data");
            auto tmp = target.wstring() + L"." + std::to_wstring(GetCurrentProcessId()) + L".tmp";
            try {
                std::ofstream out;
                out.exceptions(std::ios::badbit | std::ios::failbit);
                out.open(fs::path(tmp), std::ios::binary);
                out.write(bytes, size);
                out.close();
                if (!MoveFileExW(tmp.c_str(), target.c_str(), seed ? 0 : MOVEFILE_REPLACE_EXISTING)) {
                    DWORD error = GetLastError();
                    DeleteFileW(tmp.c_str());
                    if (!seed || !fs::is_regular_file(target))
                        throw std::system_error(error, std::system_category());
                }
            } catch (...) { DeleteFileW(tmp.c_str()); throw; }
        }
        return dir / L"hardware.db";
    }();
    return path;
}
}
