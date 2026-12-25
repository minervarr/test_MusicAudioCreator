#undef NDEBUG
#include <cassert>
#include <cmath>
#include <numbers>
#include <print>
#include <sstream>
#include "nava/parser.hh"
#include "nava/render.hh"
#include "nava/wav.hh"
using namespace nava;

__extension__ typedef __int128 i128_t;
static Document doc(const char* body) {
    auto d = parse(std::string("NAVA 0\n") + body);
    if (!d) { std::println("parse error {}:{} {}", d.error().line, d.error().column, d.error().message); std::abort(); }
    return *d;
}
static std::vector<double> run(const Document& d, unsigned fs, std::uint64_t first, std::uint64_t n, RenderReport* r = nullptr) {
    std::vector<double> out(2 * n);
    auto rep = render(d, fs, first, n, out);
    if (r) *r = rep;
    return out;
}

int main() {
    // exact tone: volume 0 dB, position 0 -> both channels = sin * cos(pi/4)
    Document d = doc("tono inicio=0 duracion=2000000000 frecuencia=440 volumen=0\n");
    const double g = std::cos(std::numbers::pi / 4);
    for (unsigned fs : {44100u, 192000u}) {
        auto o = run(d, fs, 0, 1000);
        for (int n = 0; n < 1000; ++n) {
            double e = std::sin(2 * std::numbers::pi * 440.0 * n / fs) * g;
            assert(std::fabs(o[2 * n] - e) < 1e-12 && std::fabs(o[2 * n + 1] - e) < 1e-12);
        }
        // far away frames: phase is exact (440*n/fs mod 1 computed with integers)
        for (std::uint64_t sec : {1000000ull, 1000000000ull}) {
            std::uint64_t n0 = sec * fs + 7;
            auto o2 = run(d, fs, n0, 4);
            for (int i = 0; i < 4; ++i) {
                std::uint64_t n = n0 + i;
                double ph = static_cast<double>((i128_t)440 * n % fs) / fs;
                assert(std::fabs(o2[2 * i] - std::sin(2 * std::numbers::pi * ph) * g) < 1e-12);
            }
        }
    }
    // chunking gives identical samples
    auto whole = run(d, 44100, 100, 3000);
    for (size_t chunk : {1u, 7u, 999u}) {
        for (size_t at = 0; at < 3000; at += chunk) {
            size_t c = std::min<size_t>(chunk, 3000 - at);
            auto part = run(d, 44100, 100 + at, c);
            for (size_t i = 0; i < 2 * c; ++i) assert(part[i] == whole[2 * at + i]);
        }
    }
    // past the end: zeros
    Document s = doc("tono inicio=0 duracion=1 frecuencia=440\n");
    assert(duration_frames(s, 1000) == 1000);
    for (double v : run(s, 1000, 5000, 100)) assert(v == 0.0);
    // Nyquist
    RenderReport rep;
    auto ny = run(doc("tono inicio=0 duracion=1 frecuencia=500\n"), 1000, 0, 100, &rep);
    assert(rep.warnings.size() == 1);
    for (double v : ny) assert(v == 0.0);

    // stereo
    auto lr = [&](double p) {
        Document x = doc(("tono inicio=0 duracion=1 frecuencia=100 volumen=0 posicion=" + std::to_string(p) + "\n").c_str());
        auto o = run(x, 4000, 0, 4000);
        double l = 0, r = 0, pw = 0;
        for (int n = 0; n < 4000; ++n) { l = std::max(l, std::fabs(o[2 * n])); r = std::max(r, std::fabs(o[2 * n + 1]));
            pw = std::max(pw, std::fabs(o[2*n]*o[2*n] + o[2*n+1]*o[2*n+1] - std::sin(2*std::numbers::pi*100.0*n/4000)*std::sin(2*std::numbers::pi*100.0*n/4000))); }
        assert(pw < 1e-12);  // L^2+R^2 = sin^2 for every position: constant power
        return std::pair{l, r};
    };
    assert(lr(-1).second < 1e-12 && lr(1).first < 1e-12);
    assert(std::fabs(lr(0).first - lr(0).second) < 1e-9);
    // sum of two tones = sum of each alone
    Document a = doc("tono inicio=0 duracion=1 frecuencia=100 volumen=-12 posicion=-0.5\n");
    Document b = doc("tono inicio=0 duracion=1 frecuencia=150 volumen=-12 posicion=0.5\n");
    Document ab = doc("tono inicio=0 duracion=1 frecuencia=100 volumen=-12 posicion=-0.5\n"
                      "tono inicio=0 duracion=1 frecuencia=150 volumen=-12 posicion=0.5\n");
    auto oa = run(a, 4000, 0, 500), ob = run(b, 4000, 0, 500), oab = run(ab, 4000, 0, 500);
    for (size_t i = 0; i < oab.size(); ++i) assert(std::fabs(oab[i] - (oa[i] + ob[i])) < 1e-15);
    // over full scale: warning, no clipping
    Document loud = doc("tono inicio=0 duracion=1 frecuencia=100 volumen=12 posicion=-1\n");
    auto ol = run(loud, 4000, 0, 4000, &rep);
    assert(rep.warnings.size() == 1);
    double mx = 0; for (double v : ol) mx = std::max(mx, std::fabs(v));
    assert(mx > 1.0);

    // envelope: first and last frames are 0, sustain level reached
    Document env = doc("tono inicio=0 duracion=1 frecuencia=100 volumen=0 posicion=1\n"
                       " envolvente=1/10,1/10,1/2,1/5\n");
    assert(duration_frames(env, 1000) == 1200);
    auto oe = run(env, 1000, 0, 1300);
    assert(oe[0] == 0.0 && oe[1] == 0.0);
    assert(oe[2 * 1199] == 0.0 || std::fabs(oe[2 * 1199 + 1]) < 1e-2);
    for (int n = 1210; n < 1300; ++n) assert(oe[2 * n + 1] == 0.0);
    double sus = 0; for (int n = 500; n < 600; ++n) sus = std::max(sus, std::fabs(oe[2 * n + 1]));
    assert(sus > 0.47 && sus <= 0.5);  // 100 Hz at 1 kHz peaks at sin(72 deg) = 0.951
    // harmonics 1:1,2:1/2 -> same as the two partials summed
    Document h = doc("tono inicio=0 duracion=1 frecuencia=100 volumen=0 armonicos=1:1,2:1/2\n");
    Document h1 = doc("tono inicio=0 duracion=1 frecuencia=100 volumen=0\n");
    Document h2 = doc("tono inicio=0 duracion=1 frecuencia=200 volumen=0\n");
    auto oh = run(h, 4000, 0, 400), o1 = run(h1, 4000, 0, 400), o2 = run(h2, 4000, 0, 400);
    for (size_t i = 0; i < oh.size(); ++i) assert(std::fabs(oh[i] - (o1[i] + 0.5 * o2[i])) < 1e-12);

    // WAV
    std::ostringstream ss;
    std::vector<double> pcm{1.0, -1.0, 0.0, 0.0};
    write_wav24(ss, pcm, 192000);
    std::string w = ss.str();
    assert(w.size() == 44 + 12 && w.substr(0, 4) == "RIFF" && w.substr(8, 4) == "WAVE");
    assert(static_cast<unsigned char>(w[22]) == 2 && static_cast<unsigned char>(w[34]) == 24);
    assert(static_cast<unsigned char>(w[24]) == 0x00 && static_cast<unsigned char>(w[25]) == 0xEE && static_cast<unsigned char>(w[26]) == 0x02);
    assert(static_cast<unsigned char>(w[44]) == 0xFF && static_cast<unsigned char>(w[46]) == 0x7F);
    assert(static_cast<unsigned char>(w[47]) == 0x01 && static_cast<unsigned char>(w[49]) == 0x80);
    std::println("render ok");
}
