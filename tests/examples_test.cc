// The shipped examples must parse, and have the expected length.
#undef NDEBUG
#include <cassert>
#include <fstream>
#include <print>
#include <sstream>
#include "nava/parser.hh"
#include "nava/render.hh"

#ifndef NAVA_SOURCE_DIR
#error NAVA_SOURCE_DIR must be defined
#endif

static nava::Document load(const char* rel) {
    std::ifstream in(std::string(NAVA_SOURCE_DIR) + "/" + rel, std::ios::binary);
    assert(in);
    std::stringstream ss; ss << in.rdbuf();
    auto d = nava::parse(ss.str());
    if (!d) std::println("{}:{}:{} {}", rel, d.error().line, d.error().column, d.error().message);
    assert(d.has_value());
    return *d;
}

int main() {
    auto tono = load("examples/tono.nava");
    assert(tono.tones.size() == 1);
    assert(nava::duration_frames(tono, 48000) == 3 * 48000 + 4800);  // 3 s + 0.1 s release

    auto lac = load("examples/lacrimosa/v1-fiel.nava");
    // 8 bars of 12 eighths at 5/12 s = 40 s; the last note ends inside bar 8 (+ release).
    auto frames = nava::duration_frames(lac, 48000);
    assert(frames > 39 * 48000 && frames <= 40 * 48000 + 48000);
    // whole piece stays below full scale (no warnings), checked in 1 s chunks
    std::vector<double> buf(2 * 48000);
    for (std::uint64_t at = 0; at < frames; at += 48000) {
        auto rep = nava::render(lac, 48000, at, 48000, buf);
        assert(rep.warnings.empty());
    }
    // version 2 (electronic, NAVA 1) uses eradicated blocks (distorsion, ruido; msg 69): it is a frozen RECORD that
    // the program no longer reads. It must be refused with the explicit reason.
    {
        std::ifstream in(std::string(NAVA_SOURCE_DIR) + "/examples/lacrimosa/v2-electronica.nava", std::ios::binary);
        assert(in);
        std::stringstream ss; ss << in.rdbuf();
        auto d = nava::parse(ss.str());
        assert(!d && d.error().message.find("ERRADICAD") != std::string::npos);
    }
    std::println("examples ok ({} tonos, {} cuadros)", lac.tones.size(), frames);
}
