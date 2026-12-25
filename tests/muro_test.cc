// The wall between the two paths (docs/25, author's msgs 107-109): nothing of the preview path (`--sin-precision`) may enter an
// export (`--con-precision`). Two guards:
//  1. the LINKER: the build makes nava_muro, a shared copy of the precise library linked with -Wl,--no-undefined and nothing else;
//     a call from precise code into the preview path leaves an undefined symbol and the build stops (CMakeLists.txt);
//  2. this test, for a clear message: no precise source (src/*.cc, src/*.hh) includes a header of the preview path, and every
//     preview source lives in src/sin_precision/.
#undef NDEBUG   // the guard must also stop a release build (it did not: assert was compiled out)
#include <cassert>
#include <filesystem>
#include <fstream>
#include <print>
#include <sstream>
#include <string>

int main() {
    const std::string src = std::string(NAVA_SRC_DIR) + "/src";
    const char* banned[] = {"nava/sampler.hh", "nava/render.hh", "nava/nava_c.h", "sin_precision/"};
    int files = 0, bad = 0;
    for (auto& e : std::filesystem::directory_iterator(src)) {
        if (!e.is_regular_file()) continue;
        const std::string name = e.path().filename().string();
        std::ifstream f(e.path());
        std::stringstream ss; ss << f.rdbuf();
        const std::string s = ss.str();
        for (const char* b : banned)
            if (s.find(std::string("#include \"") + b) != std::string::npos) {
                std::println("MURO ROTO: src/{} (camino preciso) incluye {} (camino sin precision)", name, b);
                ++bad;
            }
        // the preview evaluation of the synthesis is defined only in sin_precision/synthesis_rapida.cc
        for (const char* fn : {"SynthTone::osc(", "SynthTone::band_steps(", "SynthTone::gain(", "SynthTone::pan(", "SynthTone::fast("})
            if (s.find(fn) != std::string::npos) { std::println("MURO ROTO: src/{} define {} (solo en src/sin_precision/)", name, fn); ++bad; }
        ++files;
    }
    for (const char* p : {"sampler.cc", "render.cc", "nava_c.cc", "synthesis_rapida.cc"})
        if (!std::filesystem::exists(src + "/sin_precision/" + p)) { std::println("falta src/sin_precision/{}", p); ++bad; }
    // the digital instruments (docs/26): instrumentos/<name>/preciso and the instrument's reader are precise; the preview lives only in
    // instrumentos/<name>/sin_precision. No precise file of an instrument includes a preview header.
    int ifiles = 0;
    const std::string ins = std::string(NAVA_SRC_DIR) + "/instrumentos";
    for (auto& e : std::filesystem::recursive_directory_iterator(ins)) {
        if (!e.is_regular_file()) continue;
        const std::string path = e.path().string();
        const std::string ext = e.path().extension().string();
        if (ext != ".cc" && ext != ".hh") continue;
        if (path.find("/sin_precision/") != std::string::npos) continue;
        std::ifstream f(e.path());
        std::stringstream ss; ss << f.rdbuf();
        const std::string s = ss.str();
        for (const char* b : {"sin_precision/", "nava/sampler.hh", "nava/render.hh", "instrumento_rapido.hh"})
            if (s.find(std::string("#include \"") + b) != std::string::npos) {
                std::println("MURO ROTO: {} (camino preciso de un instrumento) incluye {} (camino sin precision)", path, b);
                ++bad;
            }
        ++ifiles;
    }
    for (const char* n : {"organo", "piano", "viola", "sinte"})
        for (const char* d : {"preciso", "sin_precision"})
            if (!std::filesystem::is_directory(ins + "/" + n + "/" + d)) { std::println("falta instrumentos/{}/{}", n, d); ++bad; }
    assert(bad == 0);
    std::println("muro: {} archivos del camino preciso y {} de los instrumentos sin nada del camino sin precision (y el enlazador lo comprueba con nava_muro)",
                 files, ifiles);
    return 0;
}
